"""A part of backend.py (see BACKEND_PARTS: the parts run in its namespace, in order). Module-level helpers after the
class, part 2: paths of runs, remote questions, update routes, argument lists of the commands (sessions, MCP, kits,
...)."""
from __future__ import annotations

# -- paths of runs and sessions --

# Without the launcher's parser: which of the options read here take a value.
KNOWN_ARITY = {"--workspace": True, "--state-dir": True, "--workspace-ro": False, "--workspace-name": True}
_arity = weakref.WeakKeyDictionary()  # {launcher: {option string: nargs}} (a launcher that went takes its entry along)


def option_arity(launcher):
    """{option string (long and short): nargs} from the launcher's own parser (0 for a flag, None for one
    value, "?" for an optional one), or {} if it cannot be built."""
    try:
        cached = _arity.get(launcher)
    except TypeError:  # (a test double that takes no weak reference)
        cached = None
    if cached is not None:
        return cached
    try:
        found = {option: action.nargs for action in launcher.build_parser()._actions
                 for option in action.option_strings}
    except Exception as _exc:  # noqa: BLE001 - an old launcher or a test double
        applog.swallowed("backend", "option_arity: an old launcher or a test double", _exc)
        found = {}
    try:
        _arity[launcher] = found
    except TypeError:
        pass
    return found


def paths_from_options(launcher, tokens, cwd=None):
    """{"workspaces": [...], "state_dir": path or None} from launcher options (short forms included);
    relative paths are taken relative to CWD, as the launcher took them. Whether an option takes a value
    comes from the launcher's parser (--workspace-ro is a flag: the token after it is an option of its own)."""
    tokens = list(tokens)
    if "--" in tokens:
        tokens = tokens[:tokens.index("--")]
    try:
        tokens = launcher.canonical_options(tokens)
    except Exception as _exc:  # noqa: BLE001 - an old or damaged record: read what can be read
        applog.swallowed("backend", "paths_from_options: an old or damaged record: read what can be read", _exc)
    arity = {**KNOWN_ARITY, **option_arity(launcher)}
    result = {"workspaces": [], "state_dir": None, "mounts": [], "workspace_names": {}}
    base = Path(cwd) if cwd else None

    def path(value):
        value = Path(os.path.expanduser(value))
        return str(value if value.is_absolute() or base is None else base / value)
    index = 0
    while index < len(tokens):
        token = tokens[index]
        name, equals, attached = token.partition("=")
        index += 1
        if not name.startswith("-") or name not in arity:
            continue  # a value of an option not known here, or an unknown option: nothing to take
        nargs = arity[name]
        if nargs == 0:
            continue
        if equals:
            value = attached
        elif index < len(tokens) and not (nargs == "?" and tokens[index].startswith("-")):
            value, index = tokens[index], index + 1
        else:
            continue
        if name == "--state-dir":
            result["state_dir"] = path(value)
        elif name == "--workspace":
            result["workspaces"] += [path(v) for v in value.split(",") if v.strip()]
        elif name == "--workspace-name":  # NAME=DIR: that workspace is /workspaces/NAME in the sandbox
            label, separator, folder = value.partition("=")
            if separator and label and folder:
                result["workspace_names"][os.path.realpath(path(folder))] = label
        elif name == "--mount":
            source, _, mode = value.rpartition(":")
            source = source.rpartition(":")[0]  # SRC:DEST:MODE
            if mode == "rw" and source:
                result["mounts"].append(path(source))
    return result


SANDBOX_HOME = "/root"  # the agent's HOME in the sandbox (Podman and Bubblewrap alike: agent_sandbox.py)


def sandbox_targets(workspaces, names=None):
    """[(host path, path in the sandbox)] of WORKSPACES (in the order given to the launcher), as agent_sandbox's
    workspace_targets mounts them: the first at /work, one named by --workspace-name (NAMES {resolved host path: NAME})
    at /workspaces/NAME, the others at /workspaces/ and their folder's name (-2, -3 ... after the names taken)."""
    names = dict(names or {})
    workspaces = [os.path.realpath(os.path.expanduser(str(w))) for w in workspaces if w]
    if not workspaces:
        return []
    targets, used = [(workspaces[0], "/work")], set(names.values())
    for value in workspaces[1:]:
        named = names.get(value)
        if named is not None:
            targets.append((value, f"/workspaces/{named}"))
            continue
        base = PurePosixPath(value).name or "root"
        name, suffix = base, 2
        while name in used:
            name, suffix = f"{base}-{suffix}", suffix + 1
        used.add(name)
        targets.append((value, f"/workspaces/{name}"))
    return targets


def launcher_agents(launcher):
    try:
        return tuple(launcher.AUTH_TARGETS)
    except AttributeError:
        return AGENTS


def run_paths(launcher, pid, proc=Path("/proc"), info=None):
    """Workspaces, --state-dir and rw --mount sources of a running launcher, from its command line in /proc (only for a
    process of this user; macOS: INFO, procinfo.py); empty when that cannot be read."""
    empty = {"workspaces": [], "state_dir": None, "mounts": [], "workspace_names": {}}
    mac = mac_processes(proc, info)
    try:
        pid = int(pid)
        if mac is not None:
            if mac.owner(pid) != os.getuid() or mac.cmdline(pid) is None or mac.cwd(pid) is None:
                return empty
            argv = [a.decode("utf-8", "surrogateescape") for a in mac.cmdline(pid) if a]
            cwd = mac.cwd(pid)
        else:
            directory = proc / str(pid)
            if directory.stat().st_uid != os.getuid():
                return empty
            argv = [a.decode("utf-8", "surrogateescape") for a in (directory / "cmdline").read_bytes().split(b"\0") if a]
            cwd = os.readlink(directory / "cwd")
    except (OSError, ValueError, TypeError):
        return empty
    for index, token in enumerate(argv):
        if token in launcher_agents(launcher) and index > 0 and argv[index - 1].endswith(("agent_sandbox.py", "-sandbox", "sandbox-ai")):
            return paths_from_options(launcher, argv[index + 1:], cwd)
    return empty


class Instance:
    """One sandbox-ai instance on this account (see SandboxAI.instances). KIND: "run" (a one-off start),
    "session", "mcp" (an MCP server's sandbox) or "unregistered" (a launcher process not in the registry);
    RUN: its name in the run registry while it runs (what `sandbox-ai net`, `devices` and `limits` take)."""

    def __init__(self, kind, key, name, run=None, session=None, mcp=None, project="", agent="", backend="",
                 started="", state="", proxy=None, pid=None, record=None, foreground=False, host="local", ident=None,
                 created=""):
        self.kind, self.key, self.name, self.run, self.session, self.mcp = kind, key, name, run, session, mcp
        # Its id, which stays when it is renamed (a session's directory, a start's id there): what KEY is made of.
        self.ident = ident or name
        self.host = host  # "local" (this account) or the name of a host of `sandbox-ai hosts` (read over SSH)
        self.project, self.agent, self.backend, self.started, self.state = project, agent, backend, started, state
        self.proxy, self.pid, self.record = proxy, pid, record or {}
        self.foreground = foreground  # a kept start without tmux: nothing to attach to
        # When the start was made (not its last run): an id is a session's first name, so a later session of the same
        # name has the same id - this tells them apart (its notes: notes_store.session_folder).
        made = created or (self.record.get("created") if isinstance(self.record, dict) else "")
        self.created = made if isinstance(made, str) else ""
        from . import canary_pause
        canary_pause.note(self)  # (whose pause it is, as last listed: what a "resume it first" asks then)

    def __repr__(self):
        return f"Instance({self.kind!r}, {self.key!r}, state={self.state!r})"


# memory_share's last read of each memory.json: {path: ((inode, device, size, mtime ns), share)}. The watch writes it
# anew (os.replace: a new inode) every 10 s or at a change, the Sessions page asks every 3 s for each start: a file
# whose look is the same is not opened and parsed again (1500 starts: 1500 opens a look, 40 ms of the GUI thread).
# At most MEMORY_SHARES_KEPT paths (then begun anew). Performance round 0.2.92 (app pages).
_memory_shares, MEMORY_SHARES_KEPT = {}, 4096


def memory_share(instance):
    """(percent, used bytes, limit bytes) of a local running sandbox from the memory.json its launcher's memory
    watch writes into the session directory (the sandbox sees it read-only), or None. Numbers only are taken."""
    record = getattr(instance, "record", None) or {}
    directory = record.get("session_dir") if isinstance(record, dict) else None
    if getattr(instance, "host", "local") != "local" or not isinstance(directory, str):
        return None
    path = os.path.join(directory, "memory.json")
    try:
        found = os.stat(path)
    except (OSError, ValueError):
        _memory_shares.pop(path, None)
        return None
    look = (found.st_ino, found.st_dev, found.st_size, found.st_mtime_ns)
    kept = _memory_shares.get(path)
    if kept is not None and kept[0] == look:
        return kept[1]
    share = _memory_share_read(path)
    if len(_memory_shares) >= MEMORY_SHARES_KEPT:
        _memory_shares.clear()
    _memory_shares[path] = (look, share)
    return share


def _memory_share_read(path):
    try:
        with open(path, "rb") as stream:
            data = json.loads(stream.read(4096))
        used, limit = int(data["used_bytes"]), int(data["limit_bytes"])
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    if used < 0 or limit <= 0:
        return None
    return round(100 * used / limit, 1), used, limit


def option_value(argv, name):
    """The value of option NAME in ARGV (--name VALUE or --name=VALUE), the last one given, or None."""
    value = None
    for index, token in enumerate(argv):
        if token == "--":
            break
        if token == name and index + 1 < len(argv):
            value = argv[index + 1]
        elif token.startswith(name + "="):
            value = token.partition("=")[2]
    return value


def process_started(pid, proc=Path("/proc"), info=None):
    """When process PID started, as sandbox-ai writes times (UTC), or None (macOS: INFO, procinfo.py)."""
    mac = mac_processes(proc, info)
    if mac is not None:
        try:
            moment = mac.started_epoch(int(pid))
        except (ValueError, TypeError):
            moment = None
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(moment)) if moment is not None else None
    try:
        ticks = int((proc / str(int(pid)) / "stat").read_text().rpartition(")")[2].split()[19])
        boot = next(int(line.split()[1]) for line in (proc / "stat").read_text().splitlines() if line.startswith("btime "))
        moment = boot + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration, TypeError):
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(moment))


def end_launcher(pid, agents=AGENTS, proc=Path("/proc"), info=None, signals=None):
    """End the sandbox-ai launcher PID of this user that the registry does not (yet) list - a start still starting,
    or one an older sandbox-ai started: `sandbox-ai net stop` has no name for it, so it gets what its own terminal
    would send it, SIGTERM (the launcher ends its sandbox and cleans up as at Ctrl+C: its handler makes the signal a
    normal exit). Only a process that is such a launcher now (launcher_processes) is signalled, through a pidfd
    opened before that check where the system has them: a PID reused meanwhile is never hit. ValueError says why
    not."""
    import signal
    signals = signals or signal
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        raise ValueError("not a process id") from None
    if pid <= 1:
        raise ValueError("not a process id")
    handle = None
    if callable(getattr(os, "pidfd_open", None)) and callable(getattr(signals, "pidfd_send_signal", None)):
        try:
            handle = os.pidfd_open(pid)
        except ProcessLookupError:
            raise ValueError(f"process {pid} has ended") from None
        except OSError:
            handle = None  # (a kernel without pidfds: the check right before the signal)
    try:
        if not any(found == pid for found, *_ in launcher_processes(agents, proc, info)):
            raise ValueError(f"process {pid} is no sandbox-ai launcher of yours (any more)")
        try:
            if handle is not None:
                signals.pidfd_send_signal(handle, signals.SIGTERM)
            else:
                os.kill(pid, signals.SIGTERM)
        except ProcessLookupError:
            raise ValueError(f"process {pid} has ended") from None
        except OSError as exc:
            raise ValueError(f"process {pid} could not be ended: {exc.strerror or exc}") from None
    finally:
        if handle is not None:
            os.close(handle)
    return pid


def launcher_processes(agents=AGENTS, proc=Path("/proc"), info=None):
    """[(pid, agent, launcher options, cwd)] of sandbox-ai launchers of this user (python ... agent_sandbox.py
    AGENT ...), dry runs left out (they start nothing). Read from /proc (macOS: INFO, procinfo.py); processes of
    others are skipped."""
    found = []
    mac = mac_processes(proc, info)
    try:
        entries = [str(pid) for pid in mac.pids()] if mac is not None else \
            [entry for entry in os.listdir(proc) if entry.isdigit()]
    except OSError:
        return found
    uid, root = os.getuid(), os.fspath(proc)
    for entry in entries:
        directory = f"{root}/{entry}"
        try:
            if mac is not None:
                arguments = mac.cmdline(int(entry)) if mac.owner(int(entry)) == uid else None
                if arguments is None:
                    continue
                argv = [a.decode("utf-8", "surrogateescape") for a in arguments if a]
            else:
                if os.stat(directory).st_uid != uid:
                    continue
                # (text paths, and only a launcher's arguments decoded: the app looks at every process of the
                # desktop several times a minute - pathlib and the decoding of each one's arguments were most of it)
                with open(f"{directory}/cmdline", "rb", buffering=0) as stream:
                    raw = stream.readall()
                if b"agent_sandbox.py" not in raw:
                    continue
                argv = [a.decode("utf-8", "surrogateescape") for a in raw.split(b"\0") if a]
        except OSError:
            continue
        for index, token in enumerate(argv[:-1]):
            if token.endswith("agent_sandbox.py") and argv[index + 1] in agents:
                options = argv[index + 2:]
                if "--dry-run" in options[:options.index("--")] if "--" in options else "--dry-run" in options:
                    break
                try:
                    cwd = (mac.cwd(int(entry)) or "") if mac is not None else os.readlink(f"{directory}/cwd")
                except OSError:
                    cwd = ""
                found.append((int(entry), argv[index + 1], options, cwd))
                break
    return sorted(found)


def merge_recent(candidates, limit=RECENT_FOLDERS):
    """[(folder, when)] of CANDIDATES ([(path, seconds or None)]): each folder once (by its real path, with its
    latest time), only those that exist, newest first (those without a time after, in the order given), at most
    LIMIT."""
    best, order = {}, []
    for path, when in candidates:
        if not isinstance(path, str) or not path or "\0" in path:
            continue
        real = os.path.realpath(os.path.expanduser(path))
        if not os.path.isdir(real):
            continue
        if real not in best:
            order.append(real)
            best[real] = when
        elif when and (best[real] or 0) < when:
            best[real] = when
    ranked = sorted(order, key=lambda p: (best[p] is None, -(best[p] or 0), order.index(p)))
    return [(path, best[path]) for path in ranked[:limit]]


def home_short(path):
    """PATH with the HOME at its start shown as ~."""
    home = str(Path.home())
    path = str(path)
    return "~" + path[len(home):] if path == home or path.startswith(home + os.sep) else path


def mcp_option_names(options):
    """The MCP servers OPTIONS (a start's saved options) name: --mcp NAME, --mcp=NAME, -M NAME (starts.mcp_names)."""
    found = []
    options = options if isinstance(options, list) else []
    for index, token in enumerate(options):
        if token in ("--mcp", "-M") and index + 1 < len(options) and isinstance(options[index + 1], str):
            found.append(options[index + 1])
        elif isinstance(token, str) and token.startswith("--mcp="):
            found.append(token.partition("=")[2])
    return [name for name in dict.fromkeys(found) if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", name)]


def run_state(record):
    """"paused" for a run that `sandbox-ai pause` froze (the marker in its run directory, as starts.py reads it),
    else "running" (review 6 A-N1: every run read as running, so Resume was never offered for one)."""
    directory = record.get("directory") if isinstance(record, dict) else None
    if isinstance(directory, str) and directory:
        try:
            if (Path(directory) / "paused").exists():
                return "paused"
        except OSError:
            pass
    return "running"


def paused_by(directory):
    """Whose pause the start in DIRECTORY has, as `sandbox-ai list --json` says it: {"paused_by": "canary",
    "canary": what it met} when a canary paused it (canary.py writes "canary" and its record's summary into the
    paused file) - or had paused it before it was stopped, ended or copied with the canary unanswered: the durable
    mark `canary-mark` beside it holds the same two lines (fixes.canary_lines reads the paused file, else the mark;
    0.2.87) - else {} (the human's own pause, no pause, not readable)."""
    for name in ("paused", "canary-mark"):
        try:
            with open(Path(str(directory)) / name, "rb") as stream:
                lines = stream.read(2048).decode(errors="replace").splitlines()
        except (OSError, TypeError, ValueError):
            continue
        if lines and lines[0].startswith("canary"):
            return {"paused_by": "canary",
                    "canary": "".join(c for c in (lines[1] if len(lines) > 1 else "") if c.isprintable())[:300].strip()}
    return {}


def runs_of_starts(runs, ids):
    """{start's name: its run} - which running sandbox of RUNS ({run: run.json record}) is the run of which kept start
    (IDS: {name: id} of the start directories), as sandbox-ai's own list merges them (starts.entries): by the
    record's "start" (its start id, since 0.1.30), by "session" (the name, or agent-session-NAME), or by the run
    name session-ID of older versions. A start and its run are one row, never a stopped start beside a running
    run."""
    names = {ident: name for name, ident in ids.items()}
    found = {}
    for run, record in runs.items():
        record = record if isinstance(record, dict) else {}
        start = record.get("start") if isinstance(record.get("start"), str) else ""
        name = names.get(start) or (start if start in ids else None) or session_of(record) or (
            names.get(run[len("session-"):]) if str(run).startswith("session-") else None)
        if name:
            found[name] = run
    return found


def json_part(out):
    """The JSON document in OUT, the output of a `sandbox-ai ... --json`: all of it, or - when the command said notes
    on standard output before it (`llm list --json` names an unusable server in a line of its own) - from the first
    line that begins with "[" or "{" on (anything after the document is left out). ValueError: no JSON in it."""
    text = out or ""
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        pass
    decoder, offset = json.JSONDecoder(), 0
    for line in text.splitlines(keepends=True):
        if line.lstrip()[:1] in ("[", "{"):
            try:
                return decoder.raw_decode(text, offset + len(line) - len(line.lstrip()))[0]
            except ValueError:
                pass
        offset += len(line)
    raise ValueError("no JSON in the answer")


def session_of(record):
    """The session NAME of a run record, or None. A session's sandbox registers with its pod name
    (agent-session-NAME, see sessions.launch); `--session` runs carry the name itself."""
    value = record.get("session")
    if not isinstance(value, str) or not value:
        return None
    return value[len("agent-session-"):] if value.startswith("agent-session-") else value


# -- approvals --

class QuestionCache:
    """Questions of the run directories, parsed once per file; a run's folder whose listing did not change since a
    scan (its modification time, older than QUIET seconds then) is not read again: the scan every second of a run
    with a long history of answered questions costs a stat, not hundreds of lookups."""

    QUIET = 2.0  # seconds a folder's modification time must lie back before its listing is reused (coarse clocks)

    # Bytes of a question file read: a tool call's question carries its arguments in full (64 KiB of UTF-8, escaped
    # once more in the file: up to three times that), as sandbox-ai's supervisor reads it (1 MiB).
    def __init__(self, ident=re.compile(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}"), limit=1 << 20):
        self.ident, self.limit, self.parsed, self.results = ident, limit, {}, {}
        self.listings = {}  # {folder: (its stat key, [(kind, question, result, paths)])} of folders that were quiet

    def _json(self, path, store):
        key = str(path)
        if key not in store:
            try:
                with open(path, "rb") as stream:  # in the run's control directory: not the agent's
                    data = stream.read(self.limit + 1)
                value = json.loads(data) if len(data) <= self.limit else None
            except (OSError, ValueError, RecursionError):
                return None  # not cached: it may be in the middle of being written
            store[key] = value if isinstance(value, dict) else None
        return store[key]

    def _result(self, path):
        """(the answer in the .done file PATH, when it was written as sandbox-ai writes times), read again when the file
        changed; (None, None) while it cannot be read (not cached: it may be in the middle of being written). A
        question file never changes after it was written, but its .done does: allow|deny ID and ask-again ID write it
        again (the run's decision changed, approvals.mark_changed), and an answer read once and kept for good showed
        the old decision for as long as the page lived (an allowed row that was denied meanwhile stayed in the
        Allowed tab, and the time it was answered at would have stayed the first one)."""
        key = str(path)
        try:
            info = os.stat(path)
        except OSError:
            return None, None
        stamp = (info.st_mtime_ns, info.st_size)
        kept = self.results.get(key)
        if kept is None or kept[0] != stamp:
            try:
                with open(path, "rb") as stream:  # in the run's control directory: not the agent's
                    data = stream.read(self.limit + 1)
                value = json.loads(data) if len(data) <= self.limit else None
            except (OSError, ValueError, RecursionError):
                self.results.pop(key, None)
                return None, None
            kept = self.results[key] = (stamp, value if isinstance(value, dict) else None)
        return kept[1], self._stamp(info.st_mtime)

    @staticmethod
    def _stamp(seconds):
        """SECONDS since the epoch as sandbox-ai writes times (2026-12-01T10:00:00Z), or None."""
        try:
            return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))
        except (ValueError, OverflowError, OSError):
            return None

    def _given(self, path):
        """({"decision", "scope"} of the .answer file PATH, when it was written): the answer a sandbox has not applied
        yet, read now and not kept (it goes away with its .done)."""
        try:
            info = os.stat(path)
            with open(path, "rb") as stream:
                value = json.loads(stream.read(4096))
        except (OSError, ValueError, RecursionError):
            return {}, None
        value = value if isinstance(value, dict) else {}
        return {k: value[k] for k in ("decision", "scope") if k in value}, self._stamp(info.st_mtime)

    def _entries(self, directory):
        """[(kind, question, result, paths)] of the folder DIRECTORY ("open" or "answered"; RESULT of an answered
        one), and whether all of it could be read (a file in the middle of being written: no); None: no folder. An
        answered question carries "answered": when its answer was given (the .done's or .answer's modification time:
        what the Allowed and Refused tabs sort by - the question's own "time" is when it was asked)."""
        try:
            with os.scandir(directory) as entries:
                names = {entry.name for entry in entries}
        except OSError:
            return None, False
        found, complete = [], True
        for file in sorted(names):
            stem, dot, suffix = file.rpartition(".")
            if suffix != "json" or not self.ident.fullmatch(stem):
                continue
            path = directory / file
            paths = [str(path)]
            question = self._json(path, self.parsed)
            if question is None and str(path) not in self.parsed:
                complete = False
            if question is None or question.get("id") != stem:
                found.append((None, None, None, paths))
                continue
            if f"{stem}.done" in names:
                done = directory / f"{stem}.done"
                result, when = self._result(done)
                if result is None and str(done) not in self.results:
                    complete = False
                found.append(("answered", {**question, **({"answered": when} if when else {})}, result or {}, paths))
            elif f"{stem}.answer" in names:
                # Answered, the sandbox not yet done with it: listed by the answer given (as approvals.questions
                # does) - it showed as refused, whatever was answered.
                given, when = self._given(directory / f"{stem}.answer")
                found.append(("answered", {**question, **({"answered": when} if when else {})},
                              {**given, "reason": "answered, being applied"}, paths))
            elif f"{stem}.state" in names:
                # The supervisor's word on it (0.1.98): "timeout" - nobody answered in time, it stays answerable -
                # or "open" again (a later try waits for it, counting from then). Read anew: it changes.
                state = read_state(directory / f"{stem}.state")
                if state.get("state") == "timeout":
                    found.append(("open", {**question, "state": "timeout", "timed_out": state.get("time")}, None,
                                  paths))
                elif state.get("state") == "open" and isinstance(state.get("time"), str):
                    # (its "time" stays when it was asked first - the list is in that order; the countdown runs
                    # from "waiting_since", as approvals.questions has it)
                    found.append(("open", {**question, "state": "open", "waiting_since": state["time"]}, None,
                                  paths))
                else:
                    found.append(("open", question, None, paths))
            else:
                found.append(("open", question, None, paths))
        return found, complete

    def scan(self, runs):
        pending, answered, live, listings = [], [], set(), {}
        now = time.time()
        for name, record in (runs.items() if isinstance(runs, dict) else runs):  # (or [(name, record)]: asking_runs)
            directory = Path(record.get("directory", "")) / "approvals"
            try:
                stat = os.stat(directory)
            except OSError:
                continue
            key = (stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_size)
            kept = self.listings.get(str(directory))
            if kept is not None and kept[0] == key:
                entries = kept[1]
            else:
                entries, complete = self._entries(directory)
                if entries is None:
                    continue
                if not complete or now - stat.st_mtime < self.QUIET:
                    key = None  # read again next time
            if key is not None:
                listings[str(directory)] = (key, entries)
            for kind, question, result, paths in entries:
                live.update(paths)
                if kind == "answered":
                    answered.append((name, record, {**question, "result": result}))
                elif kind == "open":  # (a workbench's question for a package mirror: the mirrors offered)
                    pending.append((name, record, local_mirrors(question, record)))
        self.listings = listings
        for store in (self.parsed, self.results):  # forget the files of ended runs
            for key in [k for k in store if k.rsplit(".", 1)[0] + ".json" not in live]:
                del store[key]
        return pending, answered


def read_state(path):
    """{"state": "open"|"timeout", "time", ...} of a question's .state file (the supervisor's), or {}."""
    try:
        with open(path, "rb") as stream:
            value = json.loads(stream.read(4096))
    except (OSError, ValueError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}


QUESTION_STATES = ("open", "timeout", "allowed", "refused")  # sandbox-ai's approvals.STATES
ENTRY_ACTIONS = ("allow", "deny", "deny-once", "block", "ask-again")  # approvals.entry_actions


def question_state(question):
    """open, timeout, allowed or refused: what QUESTION says of itself (sandbox-ai 0.1.98 on: "state"), or what its
    answer says ("result"; an older sandbox's refusal of one nobody answered counts as timed out)."""
    if question.get("state") in QUESTION_STATES:
        return question["state"]
    result = question.get("result")
    if not isinstance(result, dict):
        return "open"
    if result.get("decision") == "allow":
        return "allowed"
    return "timeout" if str(result.get("reason") or "").startswith(("no answer", "not answered yet")) else "refused"


def answer_order(question):
    """What the answered tabs of the Approvals page (Allowed, Refused, Timed out, All) are sorted by, the newest first
    (reverse): when the answer was given ("answered"), for one nobody answered when it timed out, else when it was asked;
    then when it was asked, then its id as numbers (the clock, the process, a counter: of one second the question asked
    last is the newer). The same as sandbox-ai's own (approvals.answer_order: `approvals list` of another host comes
    in it already). Not the question's "time" alone - that is when it was asked, and one answered late sat among
    those asked later - and never the order the runs and hosts were read in."""
    ident = tuple(int(part) for part in str(question.get("id")).split("-") if part.isdigit())
    return (str(question.get("answered") or question.get("timed_out") or question.get("time") or ""),
            str(question.get("time") or ""), ident)


def asked_order(question):
    """What the open questions are listed by, the oldest first: when they were asked first, then their ids as numbers
    (the clock, the process, a counter - "10" after "9"; sandbox-ai's approvals.asked_order)."""
    return (str(question.get("time") or ""),
            tuple(int(part) for part in str(question.get("id")).split("-") if part.isdigit()))


def answerable(question):
    """QUESTION still waits for its answer (open, or timed out and still open) - answered as a question."""
    return question_state(question) in ("open", "timeout") and not isinstance(question.get("result"), dict) and \
        question.get("answerable") is not False


NAME_PROOFS = ("certificate", "resolver")  # how a question's offered NAME is proven (approvals.NAME_PROOFS)


def name_offer(question):
    """(name, proof) of the NAME a connection question offers beside its address (allow it: every address that proves
    to be it), or None."""
    offer = question.get("name_offer") if isinstance(question, dict) and question.get("kind") == "connect" else None
    if not isinstance(offer, dict) or not isinstance(offer.get("name"), str) or offer.get("proof") not in NAME_PROOFS:
        return None
    return offer["name"], offer["proof"]


# The package mirrors of a workbench (sandbox-ai's bench.MIRRORS: a test keeps them alike), offered for the run in one
# answer on a question about one of them in a run with a workbench (approvals allow ID --mirrors).
BENCH_MIRRORS = {"Debian": ("deb.debian.org",), "PyPI": ("pypi.org", "files.pythonhosted.org"),
                 "npm": ("registry.npmjs.org",), "crates.io": ("crates.io", "index.crates.io", "static.crates.io")}


def local_mirrors(question, record):
    """QUESTION (a connection question of this machine's run RECORD) with the package mirrors it offers, as sandbox-ai's
    approvals list --json says them ("mirrors"): in a run with a workbench, about one of them; else QUESTION."""
    if not isinstance(question, dict) or question.get("kind") != "connect" or not isinstance(record, dict) or \
            not any(isinstance(item, dict) and (item.get("bench") is True or item.get("builtin") == "bench")
                    for item in record.get("services") or []):
        return question
    hosts = [host for group in BENCH_MIRRORS.values() for host in group]
    offer = question.get("name_offer")
    names = [question.get("host"), question.get("name"), offer.get("name") if isinstance(offer, dict) else None]
    if not any(isinstance(name, str) and name.lower().rstrip(".") in hosts for name in names):
        return question
    return {**question, "mirrors": {"hosts": hosts, "sets": "; ".join(
        f"{label}: {', '.join(group)}" for label, group in BENCH_MIRRORS.items())}}


def mirrors_offer(question):
    """The package mirrors a connection QUESTION of a workbench (--service bench) offers for the run, {"hosts",
    "sets"}, or None: approvals allow ID --mirrors allows them all until the sandbox stops."""
    offer = question.get("mirrors") if isinstance(question, dict) else None
    return offer if isinstance(offer, dict) and offer.get("hosts") else None


def every_address_offer(question):
    """Whether the connection QUESTION offers its NAME at every address too (sandbox-ai's name_offer "every_address":
    the name keeps asking at new addresses, a CDN's): approvals allow ID --every-address, for the run."""
    offer = question.get("name_offer") if isinstance(question, dict) else None
    return name_offer(question) is not None and offer.get("proof") == "certificate" and \
        offer.get("every_address") is True


# What a question's host is (sandbox-ai's runtime.KIND_NAMES: a test keeps them alike): the English name of each category,
# the key of its translation is "kind|NAME".
HOST_KIND_NAMES = {"telemetry": "telemetry", "analytics": "analytics", "crash-reporting": "crash reporting", "ads": "ads",
                   "tracker": "tracker", "model-provider": "model provider", "package-registry": "package registry",
                   "code-host": "code host", "cdn": "CDN", "os-update": "OS update", "auth": "sign-in",
                   "web-search": "web search API"}


def host_kind_label(question, translate=lambda name: name):
    """"telemetry (Sentry)" - what the host of a question is, as sandbox-ai wrote it into the question ("host_kind": a
    label beside the host, which no answer reads), the category's name through TRANSLATE; "" where it says none or
    something else. Another host's question (RemoteQuestion): its own {"category", "service"} the same."""
    found = question.get("host_kind") if isinstance(question, dict) else None
    if not isinstance(found, dict) or found.get("category") not in HOST_KIND_NAMES:
        return ""
    service = found.get("service")
    service = printable(service)[:40] if isinstance(service, str) and service else ""
    name = translate(HOST_KIND_NAMES[found["category"]])
    return f"{name} ({service})" if service else name


HOST_NAME = re.compile(r"(?=.{1,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z0-9-]{1,63}")


def claimed_name(question):
    """The host name a connection question names (the agent's claim: its TLS server name or Host; sandbox-ai's
    approvals.claimed_name - another host's as it listed it, "claimed"), or None for a bare address."""
    if not isinstance(question, dict) or question.get("kind") != "connect":
        return None
    value = question.get("claimed") if isinstance(question, RemoteQuestion) else question.get("host")
    value = value.lower().rstrip(".") if isinstance(value, str) else None
    return value if value and HOST_NAME.fullmatch(value) and not re.fullmatch(r"[0-9.]+", value) else None


def again_of(question):
    """{"name", "count", "addresses", "here", "address_only", "released", "legacy"} of a connection question about a
    name its run asked about before (sandbox-ai's "again": the name was asked about, allowed or released already -
    COUNT: this question's number for it; ADDRESSES: the destinations asked for it; HERE: this question's number at its
    own destination, 2 and more: the same address again; ADDRESS_ONLY: a name does not open its port; RELEASED: the name
    is released, but this address did not prove to be it; LEGACY: an older sandbox-ai's, which counted the questions
    only), or None."""
    again = question.get("again") if isinstance(question, dict) and question.get("kind") == "connect" else None
    if not isinstance(again, dict) or not isinstance(again.get("name"), str) or not HOST_NAME.fullmatch(again["name"]):
        return None

    def number(key):
        value = again.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) and 0 < value < 10 ** 6 else None
    port = question.get("port")
    address_only = again.get("address_only") is True or (isinstance(port, int) and port != 443) or \
        question.get("protocol") in ("udp", "quic")
    return {"name": again["name"], "count": number("count") or 1, "addresses": number("addresses") or 1,
            "here": number("here") or 1, "address_only": address_only, "released": bool(again.get("released")),
            "legacy": number("here") is None}


def name_first(question):
    """The main answer to the connection QUESTION is its NAME (Allow the name for this run): it offers the name, and its
    run asked about that name before at a port a name opens - its 2nd question for the name or a later one (sandbox-ai's
    approvals.name_first; the notification and the page say the same)."""
    again = again_of(question)
    return bool(again and name_offer(question) and not again["address_only"] and not again["released"] and
                max(again["count"], again["addresses"], again["here"]) >= 2)


def dns_hint_of(question):
    """{"names": [...], "more": N} of a connection question for an address the run's own DNS answered for lately (the
    names its agent looked up: a hint, no proof; sandbox-ai's "dns_hint", at most 3 names), the names escaped, or None."""
    hint = question.get("dns_hint") if isinstance(question, dict) and question.get("kind") == "connect" else None
    names = hint.get("names") if isinstance(hint, dict) else None
    more = hint.get("more", 0) if isinstance(hint, dict) else 0
    if not isinstance(names, list) or not 0 < len(names) <= 3 or not all(isinstance(n, str) and n for n in names) or \
            not isinstance(more, int) or isinstance(more, bool) or not 0 <= more < 10 ** 6:
        return None
    return {"names": [printable(name)[:253] for name in names], "more": more}


# The kinds of question one answer can cover for the whole run (sandbox-ai's approvals.DECIDE_CATEGORIES: a test keeps
# them alike).
KIND_CATEGORIES = ("young-packages", "new-packages", "pushes")


OLDER_LOOKUP = re.compile(r"look up (?:the name )?(\S+)(?: \[[^\]]{1,100}\])? \(")
OLDER_NAME = re.compile(r"use the name (\S+)(?: \[[^\]]{1,100}\])? at (\[?[0-9A-Fa-f:.]{2,45}\]?:[0-9]{1,5}) \(")


def older_fields(kind, text):
    """{"name"} of a lookup, {"name", "destination"} of a name used at an opened address, read from the head of an
    older host's English sentence TEXT (approvals list --json of 0.2.85: "look up NAME (...)", "use the name NAME at
    ADDRESS:PORT (...)"), checked as a host name and an address; {} for anything else."""
    found = (OLDER_LOOKUP if kind == "dns" else OLDER_NAME if kind == "name" else None)
    found = found.match(text) if found is not None and isinstance(text, str) else None
    if not found or not HOST_NAME.fullmatch(found[1]):
        return {}
    return {"name": found[1], **({"destination": found[2]} if kind == "name" else {})}


class RemoteQuestion(dict):
    """An open question of a sandbox on another HOST, as `sandbox-ai approvals list --json` there lists it: the
    question's text comes from that host's sandbox-ai ("question", escaped there), the time left from its own clock
    ("seconds_left" when it was read, READ_AT: time.time() then here; null: no deadline, as for a page to open). Only
    these fields are kept, checked. "max_scope" null with "allow_refused" (why): no allow is offered; a page that host
    will not let be opened elsewhere has no "url" but "url_refused" (why) and "url_host" (where it leads);
    "url_truncated": the URL is not whole."""

    FIELDS = {"id": 40, "run": 128, "sandbox": 400, "kind": 20, "time": 40, "answered": 40, "question": 2000,
              "always": 400, "url": 65536, "max_scope": 10, "allow_refused": 400, "url_refused": 400,
              "url_host": 255}  # ("answered": when it was answered; the tabs sort by it)

    def __init__(self, host, item, read_at=None):
        super().__init__()
        self.host, self.read_at = host, time.time() if read_at is None else read_at
        for key, limit in self.FIELDS.items():
            if isinstance(item.get(key), str):
                self[key] = printable(item[key])[:limit]
        for key in ("timeout", "seconds_left"):
            value = item.get(key)
            self[key] = int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and \
                0 <= value <= 86400 else None
        if "max_scope" in item and item["max_scope"] is None:
            # That host allows no answer but a deny (its policy, the run's mode): said why, never offered here.
            self["max_scope"] = None
            self.setdefault("allow_refused", "its host allows only a deny")
        elif self.get("max_scope") not in SCOPES:
            self["max_scope"] = "always"  # an older sandbox-ai there: it refuses what its policy does not allow
        if item.get("url_truncated") is True:
            self["url_truncated"] = True
        # The kind it is of (young-packages, new-packages, pushes) and the buttons that answer the whole kind
        # (approvals list --json "category", "kind_choices"): kept only checked; none for anything else.
        if item.get("category") in KIND_CATEGORIES:
            self["category"] = item["category"]
            if isinstance(item.get("kind_choices"), list):
                # (the third: allow for the push's host without asking, kept in the project - "host", "keep")
                self["kind_choices"] = [
                    {"decision": choice["decision"], "enabled": choice.get("enabled") is not False,
                     "why": printable(choice["why"])[:400] if isinstance(choice.get("why"), str) else "",
                     **({"host": choice["host"], "keep": True} if choice.get("keep") is True and item["category"] ==
                        "pushes" and isinstance(choice.get("host"), str) and HOST_NAME.fullmatch(choice["host"])
                        else {})}
                    for choice in item["kind_choices"][:3]
                    if isinstance(choice, dict) and choice.get("decision") in ("allow", "deny")]
        # What its host is (approvals list --json "host_kind": a label beside the host, nothing decides on it): kept checked.
        found = item.get("host_kind")
        if isinstance(found, dict) and found.get("category") in HOST_KIND_NAMES and isinstance(found.get("service"), str) \
                and isinstance(found.get("label"), str):
            self["host_kind"] = {"category": found["category"], "service": printable(found["service"])[:40],
                                 "label": printable(found["label"])[:100]}
        # A connection's NAME offered beside its address (sandbox-ai's approvals.name_offer): kept only checked.
        offer = item.get("name_offer")
        if self.get("kind") == "connect" and isinstance(offer, dict) and isinstance(offer.get("name"), str) and \
                re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z0-9-]{1,63}",
                             offer["name"]) and offer.get("proof") in NAME_PROOFS:
            self["name_offer"] = {"name": offer["name"], "proof": offer["proof"],
                                  **({"every_address": True} if offer.get("every_address") is True else {})}
        # The package mirrors a workbench's question offers for the run (approvals list --json "mirrors": allow
        # ID --mirrors): kept only checked.
        mirrors = item.get("mirrors")
        if self.get("kind") == "connect" and isinstance(mirrors, dict) and isinstance(mirrors.get("hosts"), list):
            hosts = [host for host in mirrors["hosts"][:20] if isinstance(host, str) and HOST_NAME.fullmatch(host)]
            sets = printable(mirrors["sets"])[:400] if isinstance(mirrors.get("sets"), str) else ", ".join(hosts)
            if hosts:
                self["mirrors"] = {"hosts": hosts, "sets": sets}
        # The name it claims and the domains a release from it may name (approvals list --json "claimed",
        # "domains"), and whether its run asked about that name before ("again"): kept only checked.
        if self.get("kind") == "connect" and isinstance(item.get("destination"), str) and \
                re.fullmatch(r"\[?[0-9A-Fa-f:.]{2,45}\]?:[0-9]{1,5}", item["destination"]) and \
                isinstance(item.get("port"), int) and not isinstance(item.get("port"), bool):
            self["destination"], self["port"] = item["destination"], item["port"]  # (Add a release… fills it in)
        if self.get("kind") == "connect" and isinstance(item.get("claimed"), str) and \
                HOST_NAME.fullmatch(item["claimed"]):
            self["claimed"] = item["claimed"]
            self["domains"] = [{"domain": level["domain"], "shared": level.get("shared") if isinstance(
                level.get("shared"), str) and HOST_NAME.fullmatch(level["shared"]) else None}
                for level in (item.get("domains") if isinstance(item.get("domains"), list) else [])[:8]
                if isinstance(level, dict) and isinstance(level.get("domain"), str)
                and HOST_NAME.fullmatch(level["domain"]) and item["claimed"].endswith(level["domain"])]
        again = item.get("again")
        if self.get("kind") == "connect" and isinstance(again, dict) and isinstance(again.get("name"), str) and \
                HOST_NAME.fullmatch(again["name"]):
            self["again"] = {"name": again["name"], **{k: again[k] for k in ("count", "addresses", "here") if isinstance(
                again.get(k), int) and not isinstance(again.get(k), bool)}, **(
                {"released": "yes"} if again.get("released") else {}), **(
                {"address_only": True} if again.get("address_only") is True else {})}
        # What Allow always of a connection keeps (approvals list --json "remembers": the address, the name and how
        # it is proven), said in the app's language - never read from that host's English sentence (r3 L6).
        remembers = item.get("remembers")
        if self.get("kind") == "connect" and isinstance(remembers, dict) and isinstance(remembers.get("tcp"), str):
            self["remembers"] = {"tcp": printable(remembers["tcp"])[:60], **(
                {"host": remembers["host"], "verified": remembers["verified"]}
                if isinstance(remembers.get("host"), str) and HOST_NAME.fullmatch(remembers["host"])
                and remembers.get("verified") in ("on connection", "certificate", "pinned") else {})}
        # What this app says the question with, in its own language (approvals list --json: a connection's protocol
        # and the name released for HTTPS only, a lookup's name, a name used at an address you opened), checked.
        if self.get("kind") == "connect":
            if isinstance(item.get("protocol"), str) and re.fullmatch(r"[a-z0-9-]{1,10}", item["protocol"]):
                self["protocol"] = item["protocol"]
            if isinstance(item.get("https_only"), str) and HOST_NAME.fullmatch(item["https_only"]):
                self["https_only"] = item["https_only"]
        if self.get("kind") in ("dns", "name") and isinstance(item.get("name"), str) and item["name"]:
            self["name"] = printable(item["name"])[:253]
        if self.get("kind") == "name" and isinstance(item.get("destination"), str) and \
                re.fullmatch(r"\[?[0-9A-Fa-f:.]{2,45}\]?:[0-9]{1,5}", item["destination"]):
            self["destination"] = item["destination"]
        if self.get("kind") in ("dns", "name") and "name" not in self:
            # A host of 0.2.85 sends a lookup's and a name's fields not yet: their head is read from its English
            # sentence, which names them first - only a plain host name and address, else it is said as it came.
            self.update(older_fields(self.get("kind"), self.get("question")))
        # How long ago it was asked, by its host's clock (approvals list --json "age"; counted on from READ_AT).
        if isinstance(item.get("age"), int) and not isinstance(item.get("age"), bool) and 0 <= item["age"] < 10 ** 9:
            self["age"] = item["age"]
        if self.get("kind") == "connect" and dns_hint_of({"kind": "connect", "dns_hint": item.get("dns_hint")}):
            self["dns_hint"] = item["dns_hint"]  # (checked again where it is shown: dns_hint_of)
        # Its state (sandbox-ai 0.1.98 on: list --state all), what the run decided and what may be done about it.
        if item.get("state") in QUESTION_STATES:
            self["state"] = item["state"]
        if isinstance(item.get("timed_out"), str):
            self["timed_out"] = printable(item["timed_out"])[:40]
        if item.get("answerable") is False:
            self["answerable"] = False
        # The run ended (sandbox-ai's approvals-ended, 30 days: "ended": true): what it was answered stays to be read;
        # nothing of it can be changed, whatever "actions" say.
        if item.get("ended") is True:
            self["ended"] = True
            self["answerable"] = False
            self["actions"] = []
            if isinstance(item.get("ended_at"), str):
                self["ended_at"] = printable(item["ended_at"])[:40]
        if item.get("asked_again") is True:
            self["asked_again"] = True
        if isinstance(item.get("actions"), list) and not self.get("ended"):
            self["actions"] = [a for a in item["actions"] if a in ENTRY_ACTIONS]
        result = item.get("result")
        if isinstance(result, dict):
            self["result"] = {k: printable(str(result[k]))[:300] for k in ("decision", "scope", "reason", "changed")
                              if isinstance(result.get(k), str)}
            if result.get("released") is True:  # (closed by a release meanwhile: no human answered it)
                self["result"]["released"] = True
            if isinstance(result.get("name"), str) and HOST_NAME.fullmatch(result["name"]):
                self["result"]["name"] = result["name"]  # (the name allowed, not only the address: Allow the name)
            if result.get("kept") == "always":  # (the project keeps it: Allow always, Block always - r3 L2)
                self["result"]["kept"] = "always"
        # A tool call's arguments in full (approvals.question_details there): lines kept, escaped here too, bounded.
        if isinstance(item.get("details"), str) and item["details"]:
            self["details"] = bounded_details(item["details"])
            self["details_whole"] = item.get("details_whole") is True
        # A login's callback to the sandbox's loopback (sandbox-ai's oauth_relay.fields): this machine's catcher
        # relays it when the page opens here (host_answer_relaying). Kept only in its checked shape.
        callback = item.get("callback")
        if self.get("kind") == "browser" and self.get("url") and isinstance(callback, dict) and \
                isinstance(callback.get("port"), int) and not isinstance(callback.get("port"), bool) and \
                1 <= callback["port"] <= 65535 and isinstance(callback.get("url"), str) and \
                isinstance(callback.get("path"), str):
            self["callback"] = {"url": printable(callback["url"])[:1100], "port": callback["port"],
                                "path": printable(callback["path"])[:1000]}
        if self.get("kind") != "browser":
            for key in ("url", "url_refused", "url_host", "url_truncated"):
                self.pop(key, None)

    def timing(self, now=None):
        """(age in seconds or None, seconds left or None) as question_timing gives them, counted on from
        seconds_left (the other host's clock never matters)."""
        now = time.time() if now is None else now
        elapsed = max(0, now - self.read_at)
        left, timeout = self.get("seconds_left"), self.get("timeout")
        if isinstance(self.get("age"), int):  # (its host says how old it is: the other host's clock never matters)
            age = int(self["age"] + elapsed)
        elif left is not None and timeout is not None:
            age = max(0, int(timeout - left + elapsed))
        else:  # (an answered one of an older sandbox-ai there: no time left to count from, its time then)
            asked = parse_time(self.get("time"))
            age = None if asked is None else max(0, int(now - asked))
        if self.get("kind") == "browser" or left is None:
            return age, None
        return age, max(0, int(left - elapsed))


DETAILS_LIMIT = (64 << 10) + 512  # characters of a question's details shown (sandbox-ai's approvals.DETAILS_LIMIT)
# Questions whose details carry a call's arguments in full (approvals.DETAILS_KINDS; a write across a session bridge:
# its diff).
DETAILS_KINDS = ("mcp", "tool", "bridge", "mcp-tools")


def bounded_details(text, limit=DETAILS_LIMIT):
    """TEXT of a question's details for the screen: its lines kept, every other control character escaped
    (printable_text), at most LIMIT characters, with a line that says how many more there were."""
    text = str(text)
    more = len(text) - limit
    return printable_text(text[:limit]) + (f"\n… {more} more characters not shown" if more > 0 else "")


def arguments_whole(question):
    """QUESTION's line shows its tool call's arguments whole (as sandbox-ai's approvals.arguments_whole): no details,
    or a short form of at most the 300 characters the line shows that is the same JSON as the details."""
    full = question.get("arguments_full")
    if question.get("kind") not in DETAILS_KINDS or not isinstance(full, str):
        return True
    short = question.get("arguments")
    if not isinstance(short, str) or len(printable(short)) > 300:
        return False
    try:
        return json.loads(short) == json.loads(full)
    except (ValueError, RecursionError):
        return False


def question_details(question):
    """(details, whole) of QUESTION: a tool call's arguments in full, as the call will send them (pretty-printed JSON,
    credentials redacted: sandbox-ai's runtime.full_arguments), and whether its line shows them whole too; ("", True)
    for a question without them (another kind, an older sandbox-ai). Another host's come as its sandbox-ai said them
    (RemoteQuestion: "details", escaped there and here); this machine's from the question file, escaped here."""
    if isinstance(question, RemoteQuestion):
        return question.get("details", ""), question.get("details_whole", True)
    full = question.get("arguments_full") if question.get("kind") in DETAILS_KINDS else None
    return (bounded_details(full), arguments_whole(question)) if isinstance(full, str) and full else ("", True)


def remote_questions(host, items, ident=re.compile(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}"), read_at=None):
    """[RemoteQuestion] of HOST from the JSON list ITEMS; items without a question id or run name of sandbox-ai
    are left out (both go back to that host as arguments: never one that reads as an option)."""
    found = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not ident.fullmatch(item["id"]) \
                or not valid_run(item.get("run")):
            continue
        found.append(RemoteQuestion(host, item, read_at))
    return found


def parse_time(text):
    """Seconds since the epoch of a UTC time as sandbox-ai writes it (2026-11-03T10:00:00Z), or None."""
    return _parse_time(text) if isinstance(text, str) else _parse_time(str(text)) if text is not None else None


@functools.lru_cache(maxsize=4096)
def _parse_time(text):
    """parse_time of a string, kept: the Sandboxes tree turns the same start times into its rows at every look (UTC,
    so the same text is always the same moment; strptime cost ~15 us each)."""
    try:
        return calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M:%SZ"))
    except (ValueError, TypeError):
        return None


def question_timing(question, now=None, default=60):
    """(age in seconds or None, seconds left before sandbox-ai refuses it, or None when nobody waits
    for an answer: questions to open a URL stay until they are answered)."""
    now = time.time() if now is None else now
    asked = parse_time(question.get("time"))
    age = None if asked is None else max(0, int(now - asked))
    if question.get("kind") == "browser":
        return age, None
    timeout = question.get("timeout", default)
    if not isinstance(timeout, (int, float)) or timeout <= 0:
        timeout = default
    # (asked again by a later try: its countdown runs from then, its age from when it was asked first)
    since = parse_time(question.get("waiting_since")) if question.get("waiting_since") else asked
    waited = None if since is None else max(0, int(now - since))
    return age, (None if waited is None else max(0, int(timeout - waited)))


def question_url(question):
    """The URL of a question to open a browser, for display (escaped), or None."""
    return printable(question.get("url", "")) if question.get("kind") == "browser" else None


# -- update check --

UPDATE_MODES = ("off", "notify", "download", "auto")  # sandbox/updates.py MODES
UPDATE_BUSY = 3  # updates.BUSY_STATUS: --apply or --rollback refused while something runs


def update_busy_reasons(status, err):
    """What runs, as `sandbox-ai update --apply` or `--rollback` named it when it refused (STATUS 3), else []."""
    if status != UPDATE_BUSY:
        return []
    found = re.search(r"in use: (.*?) \(stop them first", err or "", re.S)
    return [part.strip() for part in found[1].split("; ") if part.strip()][:50] if found else []


def parse_update_check(status, out):
    """(installed, available) versions from `sandbox-ai update --check`, or None if it did not work
    (no network, not an installation made by install.sh)."""
    if status != 0:
        return None
    installed = re.search(r"^installed:\s*v?([0-9][0-9A-Za-z.\-+]*)", out, re.M)
    available = re.search(r"^available:\s*v?([0-9][0-9A-Za-z.\-+]*)", out, re.M)
    if not installed or not available:
        return None
    return installed[1], available[1]


def update_check_signature(out):
    """What `sandbox-ai update --check` said of the newest release's signature (its line "signature: ..."): "good"
    (by a trusted key), "bad", "none" (no SHA256SUMS.sig), "unchecked" (no key is trusted), or None (no such line)."""
    found = re.search(r"^signature:\s*(.*)$", out or "", re.M)
    if not found:
        return None
    said = found[1]
    return "good" if said.startswith("good") else "bad" if said.startswith("BAD") else \
        "none" if said.startswith("none") else "unchecked"


def update_check_error(status, out, err):
    """Why `sandbox-ai update --check` found nothing (offline, GitHub's rate limit, ...): its last line, without the
    "sandbox-ai update: " or "install.sh: " in front; None when it worked."""
    if status == 0 and parse_update_check(status, out) is not None:
        return None
    lines = [line.strip() for line in (err or "").splitlines() if line.strip()] or \
        [line.strip() for line in (out or "").splitlines() if line.strip() and
         not re.match(r"(installed|available):", line.strip())]
    why = lines[-1] if lines else ""
    why = re.sub(r"^(sandbox-ai update|install\.sh):\s*(error:\s*)?", "", why)
    return why or f"exit status {status}"


UPDATE_PACKAGES = ("pyz", "appimage", "macos-app")  # sandbox/main.py's PACKAGES: updated by a new download
SYSTEM_HOMES = ("/home/", "/root/", "/Users/", "/var/home/")  # sandbox/main.py's HOMES: never a system installation


def installed_tree(directory):
    """The tree whose sandbox/ folder is DIRECTORY, with install.sh's `current` link followed: the app finds an
    installation through DATA/current (kept, so that an update is picked up at the next start), and what kind of
    installation it is - DATA/versions/X below a prefix's lib/sandbox-ai, or in a home - shows only behind the
    link."""
    tree = Path(directory).parent
    if tree.name == "current" and tree.is_symlink():
        with contextlib.suppress(OSError, RuntimeError):
            real = tree.resolve()
            if real.parent.name == "versions" and real.parent.parent == tree.parent:
                return real
    return tree


_PACKAGE_UPDATERS = {}  # {sandbox/ folder: its package_update.py, or None (a sandbox-ai before it)}


def package_updater(directory):
    """sandbox-ai's package_update.py of the copy whose sandbox/ folder is DIRECTORY (the copies that replace
    themselves: the .pyz, the AppImage, the macOS app, a pip installation), loaded once; None for a sandbox-ai that has
    none yet."""
    key = str(directory)
    if key not in _PACKAGE_UPDATERS:
        module, path = None, Path(directory) / "package_update.py"
        if path.is_file():
            try:
                spec = importlib.util.spec_from_file_location("sandbox_ai_app_package_update", path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
            except Exception as exc:  # noqa: BLE001 - unreadable: as a copy without it
                applog.swallowed("backend", "package_updater: package_update.py could not be loaded", exc)
                module = None
        _PACKAGE_UPDATERS[key] = module
    return _PACKAGE_UPDATERS[key]


def self_update_target(directory, kind, environ=None, access=None):
    """(PATH, None) when `sandbox-ai update` replaces the package KIND ("pyz", "appimage", "macos-app") or the pip
    installation ("pip") whose sandbox/ folder is DIRECTORY - PATH: the file or folder it replaces -, else (None, WHY):
    why not, with the command that updates it (sandbox-ai's package_update.target; an older sandbox-ai: no reason)."""
    updater = package_updater(directory)
    if updater is None:
        return None, None
    info = {"kind": "pip" if kind == "pip" else "package", "package": None if kind == "pip" else kind,
            "tree": str(Path(directory).parent), "data": None, "prefix": None}
    try:
        return updater.target(info, environ, **({"access": access} if access else {}))
    except Exception as exc:  # noqa: BLE001 - never an error of the status line
        applog.swallowed("backend", "self_update_target", exc)
        return None, None


def update_route(directory, euid=None, writable=None, environ=None, access=None):
    """How `sandbox-ai update` updates the copy of sandbox-ai whose sandbox/ folder is DIRECTORY, decided as sandbox/main.py
    decides it (its `update` and installation_mode()): (ROUTE, PATH) with ROUTE
    - "user": install.sh's installation that this user may update (their own, or a system one they can write);
    - "root": a system installation (PREFIX/lib/sandbox-ai, installed by root for every user) whose files this user
      cannot write: only root updates it (sudo sandbox-ai update); PATH is its folder;
    - "self": the AppImage, the macOS app, the .pyz or a pip installation that replaces itself with its file of the
      release (PATH: the file or folder it replaces): sandbox-ai update, as "user";
    - "package": the AppImage, the macOS app or the .pyz (PATH: the kind) that cannot (not writable, unpacked, a
      sandbox-ai before that): update_blocker says the command that updates it;
    - "checkout": a git checkout (git pull); "other": a pip installation that cannot replace itself.
    Only files are looked at (no process): quick enough for the GUI thread."""
    tree = installed_tree(directory)
    euid = os.geteuid() if euid is None else euid
    writable = writable or (lambda path: os.access(path, os.W_OK))
    try:
        kind = (tree / "PACKAGING").read_text().strip()
    except (OSError, UnicodeDecodeError):
        kind = None
    if kind in UPDATE_PACKAGES:
        path, _ = self_update_target(directory, kind, environ, access)
        return ("self", str(path)) if path is not None else ("package", kind)
    if (tree / ".git").exists():
        return "checkout", str(tree)
    if not (tree / "install.sh").is_file():
        path, _ = self_update_target(directory, "pip", environ, access)
        return ("self", str(path)) if path is not None else ("other", str(tree))
    data = tree.parent.parent
    if tree.parent.name == "versions" and data.name == "sandbox-ai" and data.parent.name == "lib" \
            and not str(data).startswith(SYSTEM_HOMES) and euid != 0 and not writable(data):
        return "root", str(data)
    return "user", str(data if tree.parent.name == "versions" else tree)


def update_blocker(directory, environ=None, access=None):
    """Why the package or the pip installation whose sandbox/ folder is DIRECTORY does not replace itself, with the
    command that updates it instead (sandbox-ai's own words), or None (it does, or it is another kind of copy)."""
    tree = Path(directory).parent
    try:
        kind = (tree / "PACKAGING").read_text().strip()
    except (OSError, UnicodeDecodeError):
        kind = None
    if kind not in UPDATE_PACKAGES:
        if (tree / ".git").exists() or (tree / "install.sh").is_file():
            return None
        kind = "pip"
    path, why = self_update_target(directory, kind, environ, access)
    return why if path is None else None


class NoSudo(ValueError):
    """A system installation to update, and no sudo on PATH: the message says how to run it as root."""


def self_update_command(sai, route, which=None, rollback=False, where=None):
    """argv of the update of this machine's sandbox-ai for ROUTE (update_route), to run in a terminal where the human
    sees it: `sandbox-ai update` with the app's Python; for "root" `sudo sandbox-ai update` - this installation's own
    `sandbox-ai` command (root's files, run with root's python3; never the app's Python, which this user may write)
    after sudo from PATH, which asks for the password in that terminal (the app never sees it); without sudo `su root
    -c ...` (root's password, asked there). NoSudo without either (its text: what to run as root instead). ROLLBACK:
    `update --rollback` instead. A git checkout (WHERE: its folder): `git -C WHERE pull --ff-only`; a pip installation
    that does not replace itself: `pip install -U sandbox-ai-app` with the app's Python. ValueError for a route that
    no command updates (a package: its release page)."""
    words = ["update", *(["--rollback"] if rollback else [])]
    if route in ("user", "self"):  # ("self": a package or a pip installation that replaces itself)
        return sai.command(*words)
    if route == "checkout" and where and not rollback:
        return ["git", "-C", str(where), "pull", "--ff-only"]
    if route == "other" and not rollback:
        return [sys.executable, "-m", "pip", "install", "-U", "sandbox-ai-app"]
    if route != "root":
        raise ValueError(f"sandbox-ai update does not update this copy ({route})")
    launcher = Path(sai.directory).parent / "sandbox-ai"
    command = [str(launcher)] if launcher.is_file() and os.access(launcher, os.X_OK) else sai.command()
    which = which or shutil.which
    sudo = which("sudo")
    if sudo:
        return [sudo, "--", *command, *words]
    su = which("su")
    if su:
        return [su, "root", "-c", shlex.join([*command, *words])]
    raise NoSudo(shlex.join([*command, *words]))


def version_key(version):
    """Comparable key of 0.1.21, v0.1.21, 0.1.21rc1 (a pre-release sorts before its release)."""
    match = re.fullmatch(r"v?([0-9]+(?:\.[0-9]+)*)(?:[-.]?(a|alpha|b|beta|rc|dev)\.?([0-9]*))?(?:\+.*)?", str(version))
    if not match:
        raise ValueError(f"not a version: {version!r}")
    numbers = tuple(int(n) for n in match[1].split("."))
    numbers += (0,) * (4 - len(numbers))
    stage = {"dev": 0, "a": 1, "alpha": 1, "b": 2, "beta": 2, "rc": 3}.get(match[2], 4)
    return numbers + (stage, int(match[3] or 0))


def newer(available, installed):
    try:
        return version_key(available) > version_key(installed)
    except (TypeError, ValueError):
        return False


# -- images --

def image_rows(document):
    """Table rows of `sandbox-ai images --json`: (agent, present, agent version, created, size, image)."""
    rows = []
    for image in document if isinstance(document, list) else []:
        if not isinstance(image, dict):
            continue
        size = image.get("size") or 0
        rows.append((str(image.get("agent", "")), bool(image.get("present")), str(image.get("agent_version") or ""),
                     str(image.get("created") or "").replace("T", " "),
                     f"{l10n.decimal(size / 1e9, 2)} GB" if isinstance(size, (int, float)) and size else "",
                     str(image.get("image", ""))))
    return rows


def package_rows(document):
    return [(str(p.get("kind", "")), str(p.get("name", "")), str(p.get("version", "")))
            for p in (document if isinstance(document, list) else []) if isinstance(p, dict)]


# -- statistics --

def split_credential(entry):
    """("Authorization", "api.example.org") of a telemetry entry "Authorization -> api.example.org" (a
    header name has no spaces, a host may be anything the agent sent: split at the first arrow)."""
    name, arrow, host = str(entry).partition(" -> ")
    return (printable(name), printable(host)) if arrow else (printable(entry), "")


# == the start/host agent's section (module level): the words of commands, checked as the web interface checks them ==

MCP_NAME = r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}"  # webui.MCP_NAME: a server's name for --mcp
MCP_ENTRY = r"(?:[a-z0-9][a-z0-9-]{0,31}:)?[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"  # webui.MCP_ENTRY: duckduckgo, hub:binwalk
MCP_CATALOG_LINE = re.compile(r"(?P<prefix>[^:\s]+):(?P<name>\S+)  \[(?P<network>[^\]]*)\]  (?P<title>.*?)"
                              r"(?P<unpublished>  \(not published yet\))?  (?P<signature>signed|SIGNATURE BAD|unsigned)")
VPN_PROFILE = r"[a-z0-9][a-z0-9_-]{0,31}"  # webui.VPN_NAME
VARIABLE = r"[A-Za-z_][A-Za-z0-9_]{0,63}"  # a variable of your environment (mcp add --env)
SIZE = r"[0-9]{1,12}(?:\.[0-9]{1,6})?[kmgtKMGT]?"  # webui.SIZE_VALUE: 512m, 2g
VERSION = r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,6}"  # X.Y.Z (update --version)
PROJECT_RULES = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"  # privacy-check --project: a rule file's name
DEMO_ACTIONS = ("start", "status", "stop")


def help_options(text):
    """The long options of an argparse --help TEXT: the option strings at the start of its option lines (aliases
    included), not the ones its help texts mention."""
    found = set()
    for line in str(text).splitlines():
        if not re.match(r"\s{1,6}-", line):  # an option line; a help text's continuation is indented further
            continue
        head = line.strip().split("  ")[0]  # "-ps, --preset NAME": up to the gap before the help text
        found |= set(re.findall(r"(?<![\w-])--[a-z0-9][a-z0-9-]*", head))
        # A choice's values ("--ask {on,off,allow}") as OPTION=VALUE: a value newer versions brought is found out
        # (--ask allow came with sandbox-ai 0.1.80; choice_unknown).
        for name, values in re.findall(r"(?<![\w-])(--[a-z0-9][a-z0-9-]*) \{([^{}\s]*)\}", head):
            found |= {f"{name}={value}" for value in values.split(",") if value}
    if "--service" in found and re.search(r"(?<![\w-])cap=CAP", str(text)):
        found.add(SERVICE_CAP_MARK)  # (its help names cap=: the keys of 0.2.89 - cap files filter cmd entrypoint, pcap)
    return found


# The --service keys sandbox-ai 0.2.89 brought (and its template pcap): a host whose --help names no cap= refuses
# them at the start ("expected KEY=VALUE with KEY one of ...") - found out before, its update offered (unknown_options).
SERVICE_CAP_MARK = "--service=cap"
SERVICE_NEW_KEYS = re.compile(r"(?:^[a-z0-9-]+:|,)(?:cap|files|filter|cmd|entrypoint)=")
SERVICE_NEW_TEMPLATES = ("pcap", "bench")  # (its built-in templates of 0.2.89: the capture, the workbench)


def service_too_new(value, known):
    """True when the --service VALUE uses what the launcher with the options KNOWN (help_options) is too old for."""
    if "--service" not in known or SERVICE_CAP_MARK in known:
        return False
    value = str(value or "")
    return bool(SERVICE_NEW_KEYS.search(value)) or value.partition(":")[0] in SERVICE_NEW_TEMPLATES


def service_new_words(value):
    """"--service NAME (cap= files=)": what of the --service VALUE a launcher too old for it lacks."""
    name, _, keys = str(value or "").partition(":")
    used = [key for key in ("cap", "files", "filter", "cmd", "entrypoint")
            if re.search(rf"(?:^|,){key}=", keys)]
    return f"--service {name}" + (f" ({' '.join(f'{key}=' for key in used)})" if used else "")


def choice_unknown(option, value, known):
    """True when VALUE of the choice OPTION is one a host's launcher (its options KNOWN, help_options) lists no
    "OPTION=VALUE" for while it lists other values of it: a value it is too old for (--ask allow before 0.1.80)."""
    if option is None or option.kind != "choice" or value in (None, "") or str(value) == str(option.default):
        return False
    listed = {name for name in known if name.startswith(f"{option.long}=")}
    return bool(listed) and f"{option.long}={value}" not in listed


class NoAgent(ValueError):
    """A start (or a command) whose agent is an empty word: never sent - sandbox-ai would only say "unknown command
    ''" (user report 2026-11-29: "irgendwie wird manchmal der agent durch etwas ersetzt was es nicht gibt ''"). Its
    text says so in words; the Board and the Start page offer the agents to choose from."""


def no_agent_text():
    from .i18n import tr  # (no Qt)
    return tr("This start names no agent (its agent is empty: a project file, a saved board or a start record without "
              "one): choose the agent first, for example claude or codex.")


def no_empty_command(args):
    """NoAgent when ARGS (the words after sandbox-ai) begin with an empty word: an agent that was never chosen."""
    if args and not str(args[0]).strip():
        raise NoAgent(no_agent_text())


# Options with which a start starts no session: a probe checks the isolation without an agent, a dry run starts
# nothing. The launcher refuses --session with --probe; the app's Start is a session by default ("as session").
NO_SESSION = ("--probe", "-pb", "--dry-run", "-n")


def session_of_start(argv, session):
    """SESSION, the name the app's Start would give the start of the launcher options ARGV, or None when that start
    starts no session (NO_SESSION; user report 2026-11-29: '--session manages its own state; drop
    --state-dir/--probe' at every Start of a board with --probe)."""
    options = list(argv)
    if "--" in options:
        options = options[:options.index("--")]
    if session and any(str(token).split("=", 1)[0] in NO_SESSION for token in options):
        return None
    return session


def argv_for_host(options, values, known=None):
    """Launcher arguments of VALUES (argv_from_values) without the options a host's launcher does not know (KNOWN:
    host_launch_options; None: not known, all of them)."""
    return argv_from_values([o for o in options if known is None or o.long in known], values)


def dropped_options(options, values, known=None):
    """The options of VALUES that are set (they give command-line tokens) but that a host's launcher does not know
    (KNOWN; None: not known, none): what argv_for_host would leave out. A start refuses them by name instead - a
    restrictive one (--workspace-ro, --no-provider-defaults) left out would start a weaker sandbox without a word."""
    if known is None:
        return []
    return [o.long for o in options if o.long not in known and o.long in values and o.tokens(values[o.long])] + \
        [f"{o.long} {values[o.long]}" for o in options if o.long in known and o.long in values
         and choice_unknown(o, values[o.long], known)]


# The launcher's own options of one start (hidden from its --help): what it sets itself for a session, a helper, a
# team member or the app's terminal handling - each start gets its own. Taken from a recorded start onto the Board they
# were sent to a host again, and a host of the same version was told it "does not know" them (they are not in its
# --help; user report 2026-12-21). Never the human's: not kept on the Board, not sent with its start, never in a preset.
# The launcher's own list (sandbox-ai's hidden_options.py) replaces this one in place once its parser is read
# (take_hidden); this is what holds before, and a test keeps it the same (class review R1-3).
INTERNAL_OPTIONS = {"--tmux-socket-dir": True, "--pod-name": True, "--start-id": True, "--mcp-socket-dir": True,
                    "--mcp-approvals-dir": True, "--helper-of": True, "--vpn-lent-by": True, "--team-member": True,
                    "--workspaces-as-given": False, "--last-config": False, "--no-first-prompt": False,
                    "--dns-lists-allow": True}  # {option: takes a value}


def without_internal(argv):
    """ARGV (launcher options, then "--" and the agent's own arguments) without INTERNAL_OPTIONS and their values:
    the agent's arguments after "--" stay as they are."""
    result, tokens, index = [], [str(token) for token in argv], 0
    while index < len(tokens):
        token = tokens[index]
        if token == "--":
            return result + tokens[index:]
        name, equals, _ = token.partition("=")
        index += 1
        if name in INTERNAL_OPTIONS:
            if INTERNAL_OPTIONS[name] and not equals and index < len(tokens) and tokens[index] != "--":
                index += 1  # its value
            continue
        result.append(token)
    return result


# Options of the human's the launcher hides from its --help (a host's KNOWN is read from that): known to every host
# the app starts on (--workspace-name: sandbox-ai 0.1.92) - never named as unknown there.
HIDDEN_KNOWN = ["--workspace-name", "--workspace-read-only"]  # (a list: take_hidden replaces it in place)


def take_hidden(launcher, actions):
    """INTERNAL_OPTIONS and HIDDEN_KNOWN, in place, as the launcher LAUNCHER says them: its hidden_options (sandbox-ai
    0.2.87), else read from its parser ACTIONS - every option hidden from --help that is not one of the human's."""
    human = getattr(launcher, "HUMAN_HIDDEN", None)
    human = list(human) if isinstance(human, (tuple, list)) else list(HIDDEN_KNOWN)
    own = getattr(launcher, "INTERNAL_OPTIONS", None)
    if not isinstance(own, dict):
        own = {action.option_strings[-1]: action.nargs != 0 for action in actions
               if action.option_strings and action.help == argparse.SUPPRESS
               and not set(action.option_strings) & set(human)}
    if own != INTERNAL_OPTIONS:
        INTERNAL_OPTIONS.clear()
        INTERNAL_OPTIONS.update(own)
    HIDDEN_KNOWN[:] = human


def unknown_options(options, argv, known):
    """The options of ARGV (up to a "--") a host's launcher does not know (KNOWN), once each, in order; the values of
    this launcher's OPTIONS are skipped."""
    known = set(known) | set(HIDDEN_KNOWN)
    by_name = {option.long: option for option in options}
    found, index, tokens = [], 0, list(argv)
    while index < len(tokens):
        token = str(tokens[index])
        if token == "--":
            break
        name, equals, value = token.partition("=")
        index += 1
        if not name.startswith("--"):
            continue
        if name not in known and name not in found:
            found.append(name)
        option = by_name.get(name)
        if option is not None and option.kind != "flag" and not equals:
            value = str(tokens[index]) if index < len(tokens) else ""
            index += 1  # its value
        if name in known and choice_unknown(option, value, known) and f"{name} {value}" not in found:
            found.append(f"{name} {value}")  # a value it is too old for (--ask allow)
        if name == "--service" and service_too_new(value, known):
            said = service_new_words(value)  # (its name and the new keys only: never a variable's value)
            if said not in found:
                found.append(said)
    return found


def path_value(value, what):
    """An absolute path of one line on whichever host it is for (never read as an option); ValueError otherwise."""
    value = str(value or "").strip()
    if not valid_directory(value) or any(part in (".", "..") for part in value.split("/")):
        raise ValueError(f"{what}: an absolute path (without . or ..)")
    return value


AGAIN_WORD = re.compile(r"--again|--no-again|--take-kept|--no-take-kept|"
                        r"--again-only=[a-z-]{1,12}:[A-Za-z0-9.:\[\]/*_ -]{1,300}")


def again_args(words):
    """WORDS (stop_keep.again_words: --again, --again-only=ID ..., --no-again, and --take-kept or --no-take-kept for
    what you kept 'always') as the list a restart takes before its NAME - what the app's questions said. ValueError for
    any other word."""
    words = [str(word) for word in words or []]
    if any(not AGAIN_WORD.fullmatch(word) for word in words) or len(words) > 200:
        raise ValueError("only --again, --again-only=ID, --no-again, --take-kept and --no-take-kept answer the "
                         "questions of a restart")
    return words


def resume_args(name, restart=False, workspaces=(), mounts=(), mcp=(), options=(), dropped=(), again=()):
    """The words after `sandbox-ai` of `resume [--workspace=DIR]... [--mount=SOURCE:DESTINATION:MODE]...
    [--mcp=NAME]... [--drop-option=OPTION]... [--restart] NAME [OPTIONS]` (each kept for the start's later starts),
    checked: DIRs and the mounts' paths absolute (on the start's host), MOUNTS [(source, destination, "ro"|"rw")]
    without ':' in them, MCP servers by name; OPTIONS (launcher options, after NAME: sandbox-ai checks them as a new
    start) begin with an option, DROPPED are option names (with =VALUE); AGAIN: what the question about the last run's
    releases answered (again_args). ValueError says what is wrong."""
    if not valid_run(name):
        raise ValueError("not a start's name")
    args = ["resume"]
    for directory in workspaces:
        directory = str(directory or "").strip()
        args.append(f"--workspace={directory if valid_remote(directory) else path_value(directory, 'a workspace')}")
    for source, destination, mode in mounts:
        # (a folder of another machine, sshfs://[USER@]HOST[:PORT]/PATH, as sandbox-ai resume --mount takes it)
        source = str(source or "").strip()
        remote = valid_remote(source)
        source = source if remote else path_value(source, "a mount's source")
        destination = path_value(destination, "a mount's destination")
        if mode not in ("ro", "rw") or ":" in (destination if remote else source + destination):
            raise ValueError("a mount is a folder and where the sandbox sees it, read-only or writable (no ':' in "
                             "the paths)")
        args.append(f"--mount={source}:{destination}:{mode}")
    for server in mcp:
        if not re.fullmatch(MCP_NAME, str(server)):
            raise ValueError("an MCP server's name is 1-32 letters, digits, '_' or '-'")
        args.append(f"--mcp={server}")
    for value in dropped:
        if not re.fullmatch(r"-{0,2}[a-z][a-z0-9-]{0,40}(=[^\n\x00]{1,500})?", str(value)):
            raise ValueError("an option to take out is its name, with =VALUE for one of its values")
        args.append(f"--drop-option={value}")
    options = [str(word) for word in options]
    if options and not options[0].startswith("--"):
        raise ValueError("the other options begin with an option (--gui, --cpus 4 …)")
    if any("\n" in word or "\x00" in word or len(word) > 1000 for word in options) or len(options) > 64:
        raise ValueError("these options cannot be passed on")
    if len(args) > 1 + 48:
        raise ValueError("too many workspaces, mounts and servers at once")
    return args + again_args(again) + (["--restart"] if restart else []) + [name] + options


SESSION_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}")  # the launcher's SESSION_NAME (--session, --as)
REMOTE_HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")  # a host of sandbox-ai hosts (host_choice.HOST)
TRANSFER_MAPS = 64  # --map options one copy takes at most


BUNDLE_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")  # a board's name (sandbox-ai board: board_bundle.NAME)
BUNDLE_KINDS = ("mcp", "llm", "kit", "variant", "preset", "image", "board")


def board_export_args(out, session=None, board=False, host="local", images=False):
    """The words after `sandbox-ai` of `board export (--session NAME | --board -) OUT [--images] [--host HOST] --json`,
    checked: OUT an absolute path of this machine (the bundle is written here, also of a host's session), SESSION a
    session's name, BOARD the board document given on standard input. ValueError says what is wrong."""
    if not isinstance(out, str) or not os.path.isabs(out) or any(c in out for c in "\n\r\0"):
        raise ValueError("choose where the bundle is written (a file of this machine)")
    if bool(session) == bool(board):
        raise ValueError("a session or a board")
    if session and (not isinstance(session, str) or not SESSION_NAME.fullmatch(session)):
        raise ValueError("not a session's name")
    if host != "local" and (not isinstance(host, str) or not REMOTE_HOST.fullmatch(host)):
        raise ValueError("not a host of sandbox-ai hosts")
    return ["board", "export", f"--session={session}" if session else "--board=-", "--json",
            *(["--images"] if images else []), *([f"--host={host}"] if host != "local" else []), "--", out]


def board_import_args(path, host="local", as_name=None, maps=(), values=(), renames=(), replaces=(), images=False,
                      check=True, unsigned=False):
    """The words after `sandbox-ai` of `board import PATH --json (--check | --yes) [--as NAME] [--map=OLD=NEW]...
    [--value=NAME=VALUE]... [--rename=KIND:OLD=NEW]... [--replace=KIND:NAME]... [--images] [--host HOST]`, checked:
    PATH a bundle of this machine (also when it is imported on a host). ValueError says what is wrong."""
    if not isinstance(path, str) or not os.path.isabs(path) or any(c in path for c in "\n\r\0"):
        raise ValueError("choose the bundle (a file of this machine)")
    if host != "local" and (not isinstance(host, str) or not REMOTE_HOST.fullmatch(host)):
        raise ValueError("not a host of sandbox-ai hosts")
    if as_name not in (None, "") and (not isinstance(as_name, str) or not BUNDLE_NAME.fullmatch(as_name)):
        raise ValueError("a board's name is 1-40 lower-case letters, digits, '_' and '-'")
    words = ["board", "import", "--json", "--check" if check else "--yes"]
    words += [f"--as={as_name}"] if as_name else []
    for old, new in maps:
        if not all(isinstance(v, str) and v and not any(c in v for c in "\n\r\0") for v in (old, new)) or \
                not os.path.isabs(os.path.expanduser(new)):
            raise ValueError("a folder is given as an absolute path")
        words.append(f"--map={old}={new}")
    for name, value in values:
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", name) or \
                not isinstance(value, str) or any(c in value for c in "\n\r\0"):
            raise ValueError("a value is one line")
        words.append(f"--value={name}={value}")
    for kind, old, new in renames:
        if kind not in BUNDLE_KINDS or not all(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,63}",
                                                                                  v) for v in (old, new)):
            raise ValueError("not a name a part can have")
        words.append(f"--rename={kind}:{old}={new}")
    for kind, name in replaces:
        if kind not in BUNDLE_KINDS or not isinstance(name, str) or not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,63}", name):
            raise ValueError("not a name a part can have")
        words.append(f"--replace={kind}:{name}")
    words += ["--images"] if images else []
    words += ["--unsigned"] if unsigned else []
    words += [f"--host={host}"] if host != "local" else []
    return words + ["--", path]


def session_transfer_args(command, name, host, new_name=None, maps=(), check=False, replace=False, state=None,
                          progress=False, source=None, delete_source=False, finish=False, **extra):
    """The words after `sandbox-ai` of `session copy|move NAME HOST [--as NEW] [--map=LOCAL=REMOTE]... [--check]
    [--replace]` (FINISH: `--finish` - what an earlier one imported there started, nothing sent), checked: COMMAND
    copy or move, NAME and NEW session names, HOST one of sandbox-ai hosts (never this
    machine), MAPS [(local, remote)] absolute paths (a local one without '='); a pair that does not move anything is
    left out. REPLACE: a session of that name there is deleted first. PROGRESS: `--progress json` (the phases and
    counts as lines of standard error: session_progress_supported). ValueError says what is wrong."""
    if command not in ("copy", "move"):
        raise ValueError(f"not copy or move: {printable(command)}")
    if delete_source and (command != "move" or check or state is False):
        # (DELETE_SOURCE: a move with its state deletes the session where it was once it runs there, its HOME too -
        # never a copy, a check, or a move of only its configuration: its HOME would be nowhere)
        raise ValueError("only a move with its state deletes the session it leaves behind")
    if not isinstance(name, str) or not SESSION_NAME.fullmatch(name):
        raise ValueError("not a session's name")
    if source not in (None, "", "local"):
        # A session of the host SOURCE (`session copy SOURCE:NAME HOST`, relayed by this machine): to another host or
        # to this machine ("local"), always with its state.
        if not isinstance(source, str) or not REMOTE_HOST.fullmatch(source):
            raise ValueError("not a host of sandbox-ai hosts")
        if not isinstance(host, str) or host == source or not (host == "local" or REMOTE_HOST.fullmatch(host)):
            raise ValueError("choose where it goes: this machine or another host than its own")
        if state is False:
            raise ValueError("a session of another host goes with its state (not only its configuration)")
        args = ["session", command, f"{source}:{name}", host]
    elif not isinstance(host, str) or host == "local" or not REMOTE_HOST.fullmatch(host):
        raise ValueError("choose a host of sandbox-ai hosts (not this machine)")
    else:
        args = ["session", command, name, host]
    if new_name not in (None, "", name):
        if not isinstance(new_name, str) or not SESSION_NAME.fullmatch(new_name):
            raise ValueError("a session's name is 1-40 letters, digits, '_', '.' or '-', beginning with a letter or "
                             "digit")
        args += ["--as", new_name]
    moved = 0
    for local, remote in maps:
        local, remote = path_value(local, "a folder here"), path_value(remote, "its folder there")
        if "=" in local:
            raise ValueError(f"a folder here with '=' in it cannot be mapped: {printable(local)}")
        local, remote = local.rstrip("/") or "/", remote.rstrip("/") or "/"
        if local != remote:
            moved += 1
            args.append(f"--map={local}={remote}")
    if moved > TRANSFER_MAPS:
        raise ValueError("too many folders at once")
    if finish:  # (nothing is sent again: no check, no state, no replacement)
        return args + ["--finish"] + (["--delete-source"] if delete_source else [])
    return (args + (["--check"] if check else []) + (["--replace"] if replace else []) + state_words(state, **extra)
            + (["--delete-source"] if delete_source else []) + (["--progress", "json"] if progress else []))


def state_words(state=None, with_workspace=False, include_secrets=False, grant=False, include_caches=False):
    """The words of what a copy, move or duplicate takes along (sandbox-ai 0.1.193 on): STATE False only its
    configuration (--config-only), True its state - with WITH_WORKSPACE its workspace's files, INCLUDE_SECRETS its
    logins and keys, GRANT its network approvals granted again there (both asked first by the dialog: --yes). STATE
    None: none of them (a sandbox-ai before 0.1.193 knows none)."""
    if state is None:
        return []
    if state is False:
        return ["--config-only"]
    return ((["--with-workspace"] if with_workspace else []) + (["--include-secrets"] if include_secrets else [])
            + (["--include-caches"] if include_caches else [])
            + (["--grant-approvals"] if grant else []) + (["--yes"] if include_secrets or grant else []))


CHECKED_ARCHIVE = re.compile(r"[0-9a-f]{64}")


def checked_archive(result):
    """What a check of an archive (`session import --check --json`: RESULT) says the archive is - its manifest's
    SHA-256, the CHECKED of the import that follows - or None (a sandbox-ai before 0.2.81 says none: imported as
    before, never with a word it does not know)."""
    digest = result.get("manifest_sha256") if isinstance(result, dict) else None
    return digest if isinstance(digest, str) and CHECKED_ARCHIVE.fullmatch(digest) else None


def session_import_args(path, new_name=None, maps=(), check=False, replace=False, grant=False, no_workspace=False,
                        yes=False, checked=None):
    """The words after `sandbox-ai` of `session import PATH --json [--as NEW] [--map=OLD=HERE]... [--check]
    [--replace] [--grant-approvals] [--no-workspace] [--yes] [--checked=SHA256]`, checked: PATH an absolute file of
    this machine, NEW a session name, MAPS [(folder of the machine it came from, where it lies here)] absolute paths,
    CHECKED the manifest_sha256 of the check whose answer the human saw (review 0.2.81 c: the archive is read a second
    time for the import, and --yes was said for the first reading: one rewritten in between is refused). ValueError."""
    path = path_value(path, "the archive")
    if checked is not None and not (isinstance(checked, str) and CHECKED_ARCHIVE.fullmatch(checked)):
        raise ValueError("what an archive's check said it is: 64 hexadecimal digits")
    args = ["session", "import", "--json"]
    if new_name not in (None, ""):
        if not isinstance(new_name, str) or not SESSION_NAME.fullmatch(new_name):
            raise ValueError("a session's name is 1-40 letters, digits, '_', '.' or '-', beginning with a letter or "
                             "digit")
        args += ["--as", new_name]
    maps = list(maps)
    if len(maps) > TRANSFER_MAPS:
        raise ValueError("too many folders at once")
    for there, here in maps:
        there, here = path_value(there, "a folder there"), path_value(here, "its folder here")
        if "=" in there:
            raise ValueError(f"a folder with '=' in it cannot be mapped: {printable(there)}")
        there, here = there.rstrip("/") or "/", here.rstrip("/") or "/"
        if there != here:
            args.append(f"--map={there}={here}")
    args += ((["--check"] if check else []) + (["--replace"] if replace else [])
             + (["--grant-approvals"] if grant else []) + (["--no-workspace"] if no_workspace else [])
             + (["--yes"] if yes else []) + ([f"--checked={checked}"] if checked else []))
    return args + ["--", path]


LIVE_HELPERS = AGENTS  # mcp attach --helper AGENT (and the launcher's --helper): every agent can be a helper
HELPER_SERVER = re.compile(rf"helper-({'|'.join(AGENTS)})-[0-9a-f]{{8}}")  # agent_sandbox.helper_name


def helper_of(server):
    """The agent of a helper's server name (helper-AGENT-HASH), or None for any other server."""
    match = HELPER_SERVER.fullmatch(str(server or ""))
    return match[1] if match else None


PLUGIN_ID = re.compile(rf"{KIT_NAME}@{KIT_NAME}")  # NAME@MARKETPLACE (kits.PLUGIN_NAME twice)
LIVE_ENTRY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.@+-]{0,127}")  # kits_live.ENTRY_NAME, or a kit's name
LIVE_KINDS = ("kit", "skill", "command", "agent_file", "plugin")  # what kits_live_args gives a running start


def kits_live_args(start, kind, value, keep=False, restart=False, allow_findings=False):
    """The words after `sandbox-ai` that give the running START a KIND (LIVE_KINDS) now: `kits attach START KIT`,
    `kits attach START --skill=DIR` (--command=FILE, --agent-file=FILE: an absolute path on that host) or `plugins
    attach START NAME@MARKETPLACE`, with --keep (also its later starts) and --restart (its agent started again inside
    the sandbox), --allow-findings (also with what the hidden-text checker finds), always --json. ValueError says what
    is wrong."""
    if not valid_run(start):
        raise ValueError("not a start's name")
    flags = [*(["--keep"] if keep else []), *(["--restart"] if restart else []),
             *(["--allow-findings"] if allow_findings else []), "--json"]
    value = str(value or "").strip()
    if kind == "plugin":
        if not PLUGIN_ID.fullmatch(value):
            raise ValueError("a plugin is NAME@MARKETPLACE")
        return ["plugins", "attach", start, value, *flags]
    if kind == "kit":
        if not re.fullmatch(KIT_NAME, value):
            raise ValueError("a kit's name is 1-64 letters, digits, '_', '.' or '-'")
        return ["kits", "attach", start, value, *flags]
    if kind not in LIVE_KINDS:
        raise ValueError(f"one of {', '.join(LIVE_KINDS)}")
    if not (value.startswith("/") and value.isprintable() and len(value) < 4096
            and not any(part in (".", "..") for part in value.split("/"))):
        raise ValueError("an absolute path on that host")
    return ["kits", "attach", start, f"--{kind.replace('_', '-')}={value}", *flags]


DETACH_SCOPES = ("this-run", "whole-kit")  # kits detach of one part of a kit kept for the later starts: the human's answer


def kits_detach_args(start, value, restart=False, scope=None):
    """`kits detach START NAME --json` (a skill, subagent, command or a kit attached), or `plugins detach START
    NAME@MARKETPLACE --json`; with --restart its agent started again inside the sandbox. SCOPE (DETACH_SCOPES): the
    answer to the question one part of a kit kept for the later starts asks - only this run (--this-run), or the whole
    kit out of the later starts too (--whole-kit)."""
    if not valid_run(start):
        raise ValueError("not a start's name")
    value = str(value or "").strip()
    if scope is not None and scope not in DETACH_SCOPES:
        raise ValueError(f"one of {', '.join(DETACH_SCOPES)}")
    flags = [*(["--restart"] if restart else []), "--json"]
    if PLUGIN_ID.fullmatch(value):
        return ["plugins", "detach", start, value, *flags]  # (a plugin has no kit to ask about)
    if not LIVE_ENTRY.fullmatch(value):
        raise ValueError("the name of what was given (a skill, subagent, command or kit)")
    return ["kits", "detach", start, value, *([f"--{scope}"] if scope else []), *flags]


def restart_agent_args(start, accept=False):
    """`kits restart-agent START --json`: its agent started again inside the running sandbox; ACCEPT: although its
    agent's start files changed in the workspace (--accept-workspace-changes, the human's word); a str: the digest of
    the files the refusal named (WorkspaceChanged.digest), only those (--accepted-changes: security review 092 r3)."""
    if not valid_run(start):
        raise ValueError("not a start's name")
    if isinstance(accept, str):
        if not re.fullmatch(r"[0-9a-f]{64}", accept):
            raise ValueError("not the digest of a refusal's changes")
        return ["kits", "restart-agent", start, "--accepted-changes", accept, "--json"]
    return ["kits", "restart-agent", start, *(["--accept-workspace-changes"] if accept else []), "--json"]


def mcp_work_mount(value):
    """The TARGET=HOST[:MODE] of --mount for the server's /work as the chooser gives it - "" (the server's own), a word of
    MCP_WORK_WORDS ("workspace:ro", "empty") or an absolute folder ("/srv/x:rw"); ValueError says what is wrong."""
    text = str(value or "").strip()
    if not text:
        return ""
    head, _, mode = text.rpartition(":")
    word, mode = (head, mode) if mode in ("ro", "rw") else (text, "ro")
    word = mcp_folder_value(word)
    if word in MCP_SESSION_WORDS + (MCP_DEFAULT_FOLDER,) and text != word:
        raise ValueError(f"{word} takes no :ro or :rw")
    return mcp_mount_word("/work", word, mode)


def mcp_live_args(start, server=None, helper=None, detach=False, live=True, mount=""):
    """The words after `sandbox-ai` of `mcp attach NAME START --live --json` (HELPER: `--helper AGENT START`), or
    with DETACH `mcp detach ... --live --json`: a server into (out of) a running start now. Without LIVE (a detach
    only): out of a stopped or paused start's options, for its later starts. ValueError says what is wrong."""
    if not valid_run(start):
        raise ValueError("not a start's name")
    if helper:
        if helper not in LIVE_HELPERS or server:
            raise ValueError(f"a helper is one of {', '.join(LIVE_HELPERS)} (and no server's name with it)")
        named = ["--helper", helper]
    elif re.fullmatch(MCP_NAME, str(server or "")):
        named = [server]
    else:
        raise ValueError("an MCP server's name is 1-32 letters, digits, '_' or '-'")
    if not live and not detach:
        raise ValueError("an attach without --live is mcp_attach")
    folder = mcp_work_mount(mount) if mount and not detach and not helper else ""
    return ["mcp", "detach" if detach else "attach", *named, start, *(["--live"] if live else []),
            *(["--mount", folder] if folder else []), "--json"]


HOST_WORD = r"(?:local|[a-z0-9][a-z0-9_-]{0,31})"  # hosts.NAME, or this machine
MCP_COPY_FLAGS = (("secrets_later", "--secrets-later"), ("pull_image", "--pull-image"), ("copy_image", "--copy-image"),
                  ("no_vpn", "--no-vpn"), ("current_pin", "--current-pin"), ("unsigned", "--unsigned"))


def mcp_copy_args(source, target, names, as_name=None, paths=None, drop_paths=(), replace=False, attach=None,
                  dry_run=True, **flags):
    """The words after `sandbox-ai` of `mcp copy NAME... --from SOURCE --to TARGET --json` (run on this machine,
    which reaches both hosts) with the choices that resolve what its check said: AS_NAME (one server), PATHS ({the
    source's folder: one of TARGET}), DROP_PATHS, REPLACE (asked first by the caller: --replace --yes), ATTACH (a
    running start of TARGET), and FLAGS (MCP_COPY_FLAGS' keys: true or false); DRY_RUN: the check. ValueError says
    what is wrong."""
    for host in (source, target):
        if not re.fullmatch(HOST_WORD, str(host or "")):
            raise ValueError("not a host's name")
    if source == target and not as_name:
        raise ValueError("from and to are the same host: give it another name there")
    names = list(dict.fromkeys(names or ()))
    if not names or not all(re.fullmatch(MCP_NAME, str(name)) for name in names):
        raise ValueError("an MCP server's name is 1-32 letters, digits, '_' or '-'")
    unknown = set(flags) - {key for key, _ in MCP_COPY_FLAGS}
    if unknown:
        raise ValueError(f"unknown choices: {', '.join(sorted(unknown))}")
    if flags.get("pull_image") and flags.get("copy_image"):
        raise ValueError("pull the image there or send it: one of them")
    args = ["mcp", "copy", *names, "--from", source, "--to", target, "--json"]
    if as_name:
        if len(names) != 1 or not re.fullmatch(MCP_NAME, str(as_name)):
            raise ValueError("another name is for one server: 1-32 letters, digits, '_' or '-'")
        args.append(f"--as={as_name}")
    for old, new in (paths or {}).items():
        args.append(f"--path={path_value(old, 'a folder of the other host')}={path_value(new, 'a folder there')}")
    for old in drop_paths or ():
        args.append(f"--drop-path={path_value(old, 'a folder of the other host')}")
    args += [flag for key, flag in MCP_COPY_FLAGS if flags.get(key)]
    if attach:
        if not valid_run(attach):
            raise ValueError("not a start's name")
        args.append(f"--attach={attach}")
    if replace:
        args += ["--replace", "--yes"]
    if dry_run:
        args.append("--dry-run")
    return args


KEEP_AT_STOP = ("ask", "save", "off")  # keep_at_stop's values, the default first (agent_sandbox.KEEP_AT_STOP)
KEEP_KINDS = ("host", "wildcard", "address", "network", "dns", "host-port", "device", "workspace", "mount", "mcp",
              "helper", "companion", "kit", "plugin", "toolchain", "limit", "mode")  # keep.KINDS
KEEP_ID = re.compile(r"(?:" + "|".join(re.escape(k) for k in KEEP_KINDS) + r"):[^\x00-\x1f\x7f]{1,590}")


def checked_keep_list(text):
    """The answer of `sandbox-ai keep NAME --json` (TEXT) as the app shows it: every field of its shape, every text
    printable and bounded (another host's answer is data). ValueError when it is not that answer."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        raise ValueError("not what sandbox-ai keep says") from None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise ValueError("not what sandbox-ai keep says")

    def line(value, limit=600):
        return printable(str(value))[:limit] if isinstance(value, str) else None
    items = []
    for item in data["items"][:500]:
        if not isinstance(item, dict) or item.get("kind") not in KEEP_KINDS or not isinstance(item.get("id"), str) \
                or not KEEP_ID.fullmatch(item["id"]):
            continue
        items.append({"id": item["id"], "kind": item["kind"], "value": line(item.get("value")) or "",
                      "source": line(item.get("source"), 40) or "", "scope": item.get("scope")
                      if item.get("scope") in ("once", "run", "always") else None,
                      "option": [line(o, 600) for o in item.get("option") or [] if isinstance(o, str)][:2],
                      "ticked": item.get("ticked") is True and item.get("offered") is True,
                      "offered": item.get("offered") is True, "why": line(item.get("why")),
                      "session": item.get("session") is True})
    return {"start": line(data.get("start"), 200) or "", "project": line(data.get("project"), 4096),
            "new_file": data.get("new_file") is True, "can_save": data.get("can_save") is True,
            "why": line(data.get("why")), "mode": line(data.get("mode"), 20),
            "setting": data.get("setting") if data.get("setting") in KEEP_AT_STOP else "ask",
            "items": items, "notes": [line(n) for n in data.get("notes") or [] if isinstance(n, str)][:50]}


def checked_kept_list(text):
    """The answer of `sandbox-ai keep NAME --kept-always --json` (TEXT) as the app shows it: its items with every text
    printable and bounded (another host's answer is data). ValueError when it is not that answer."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        raise ValueError("not what sandbox-ai keep says") from None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise ValueError("not what sandbox-ai keep says")

    def line(value, limit=600):
        return printable(str(value))[:limit] if isinstance(value, str) else None
    items = []
    for item in data["items"][:500]:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or \
                not re.fullmatch(r"[a-z-]{2,12}:[^\x00-\x1f\x7f]{1,590}", item["id"]):
            continue
        items.append({"id": item["id"], "kind": line(item.get("kind"), 40) or "", "value": line(item.get("value")) or "",
                      "source": line(item.get("source"), 40) or "",
                      "option": [line(o, 600) for o in item.get("option") or [] if isinstance(o, str)][:2],
                      "applied": item.get("applied") is True, "offered": item.get("offered") is True,
                      "why": line(item.get("why"))})
    return {"start": line(data.get("start"), 200) or "", "project": line(data.get("project"), 4096),
            "file": line(data.get("file"), 40), "items": items}


def stop_args(name, wait=None):
    """`stop NAME [--wait SECONDS]` (how long sandbox-ai waits for the start to end; its default is 30 s)."""
    if not valid_run(name):
        raise ValueError("not a start's name")
    if wait is None:
        return ["stop", name]
    if isinstance(wait, bool) or not isinstance(wait, int) or not 1 <= wait <= 600:
        raise ValueError("wait is 1-600 seconds")
    return ["stop", name, f"--wait={wait}"]


def catalog_options(catalogs):
    """--catalog=SOURCE of each catalog: an https:// URL or an absolute path on that host."""
    found = []
    for value in catalogs or ():
        value = str(value).strip()
        if value.startswith("https://") and value.isprintable() and " " not in value and len(value) <= 2048:
            found.append(f"--catalog={value}")
        else:
            found.append(f"--catalog={path_value(value, 'a catalog')}")
    return found


# An MCP server's network (sandbox-ai mcp add|set --network) and how the app names it: what its session's agent may
# reach with a question for the rest (egress-all), the whole internet without your local network (internet: a warning,
# your choice), only the hosts its catalog entry declares, the internet and your network (asked first: mcp-lan), nothing.
MCP_NETWORKS = ("full", "session", "internet", "allowlist", "lan", "targets", "none")  # as mcp add/set --network takes them (targets:
# sandbox-ai 0.2.25 on - an older host refuses it, saying so)
# Shown in the agents' words (sandbox-ai 2026-11-24: offline, egress-all, allowlist, lan); a host or catalog that
# says them so is read as the same (mcp_network), and what the app sends stays the older word every host knows.
MCP_NETWORK_WORDS = {"none": "offline", "full": "egress-all", "internet": "internet", "allowlist": "allowlist",
                     "lan": "lan", "targets": "targets", "session": "session"}
MCP_TLS_CHECKS = ("on", "off", "default")  # mcp add|set --tls-check (default: your mcp_tls_check)
MCP_EGRESS_DEFAULTS = ("session", "internet")  # sandbox-ai's mcp_egress_default, the default first


def mcp_network(value):
    """VALUE (an MCP server's network, in either words) as MCP_NETWORKS has it: offline: none, egress-all: full."""
    aliases = {word: stored for stored, word in MCP_NETWORK_WORDS.items()}
    return aliases.get(value, value) if isinstance(value, str) else value


def mcp_network_of(definition):
    """The network of the MCP server DEFINITION as the app's choice names it: "session" for an egress-all server that
    keeps to its session whatever your default says (scope session), else mcp_network of its network."""
    network = mcp_network(definition.get("network", "none")) if isinstance(definition, dict) else "none"
    return "session" if network == "full" and isinstance(definition, dict) and definition.get("scope") == "session" \
        else network


def mcp_tls_check_word(definition):
    """"on", "off" or "default" for the --tls-check of the MCP server DEFINITION (tls_check true, false, absent)."""
    value = definition.get("tls_check") if isinstance(definition, dict) else None
    return "on" if value is True else "off" if value is False else "default"


def mcp_network_word(value):
    """VALUE (an MCP server's network, in either words) in the agents' words."""
    return MCP_NETWORK_WORDS.get(mcp_network(value), value) if isinstance(value, str) else value


MCP_ALLOW_KINDS = ("tcp", "host", "network")  # what `mcp allow` releases: --allow-tcp, --allow-host, --allow-private
MCP_HOST_PORT = r"(?=.{1,253}:)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}" \
    r"[A-Za-z0-9])?)+:[0-9]{1,5}"  # (vpn_runtime.EGRESS_HOST: a DNS name with a dot, a port)


MCP_REMOTE_URL = r"https://[A-Za-z0-9.-]{1,253}(?::[0-9]{1,5})?(?:/[\x21-\x7e]{0,400})?"
MCP_SCOPE = r"[\x21\x23-\x5b\x5d-\x7e]+(?: [\x21\x23-\x5b\x5d-\x7e]+){0,99}"


def mcp_remote_args(name, url="", no_login=False, sse=False, client_id="", scope=""):
    """The words of `sandbox-ai mcp add` for a remote MCP server NAME at URL (empty: a preset of that host), each
    value's form checked (that host's sandbox-ai checks the rest: a public name, a plain path); ValueError says
    what is wrong."""
    name, url, client_id, scope = str(name or "").strip(), str(url or "").strip(), str(client_id or "").strip(), \
        " ".join(str(scope or "").split())
    if not re.fullmatch(MCP_NAME, name):
        raise ValueError("a name: 1-32 letters, digits, '_' or '-', starting with a letter or digit")
    if url and not re.fullmatch(MCP_REMOTE_URL, url):
        raise ValueError("its URL: https://HOST/PATH")
    if (client_id or scope) and not url:
        raise ValueError("a client id and scopes go with a URL (a preset has its own)")
    if client_id and not re.fullmatch(r"[\x21-\x7e]{1,500}", client_id):
        raise ValueError("the client id: visible characters only")
    if scope and not re.fullmatch(MCP_SCOPE, scope):
        raise ValueError("the scopes: OAuth scopes separated by blanks")
    return ["mcp", "add", *([f"--url={url}"] if url else []), *(["--sse"] if sse else []),
            *(["--no-login"] if no_login else []), *([f"--oauth-client-id={client_id}"] if client_id else []),
            *([f"--oauth-scope={scope}"] if scope else []), name]


def mcp_allow_option(kind, value):
    """The option of `mcp allow` for KIND (MCP_ALLOW_KINDS) and VALUE, its form checked (sandbox-ai checks the
    rest: a metadata service as you name it, with a warning; never every address). ValueError says what is wrong."""
    text = str(value or "").strip()
    if kind == "tcp":
        match = re.fullmatch(r"\[([0-9A-Fa-f:.]+)\]:([0-9]{1,5})|([0-9.]+):([0-9]{1,5})", text)
        try:
            ipaddress.ip_address(match[1] or match[3]) if match else None
        except ValueError:
            match = None
        if not match or not 0 < int(match[2] or match[4]) < 65536:
            raise ValueError("an address and port: 192.168.1.33:27042 ([fd00::7]:8080 for IPv6)")
        return f"--allow-tcp={text}"
    if kind == "host":
        if not re.fullmatch(MCP_HOST_PORT, text) or not 0 < int(text.rpartition(":")[2]) < 65536:
            raise ValueError("a name with a dot and a port: gitea.example.org:443")
        return f"--allow-host={text}"
    if kind == "network":
        try:
            network = ipaddress.ip_network(text, strict=False)
        except ValueError:
            raise ValueError("a network: 192.168.1.0/24 (one address: 192.168.1.33/32)") from None
        if network.prefixlen == 0:
            raise ValueError("every address is never released")
        return f"--allow-private={text}"
    raise ValueError("release an address and port, a name and port, or a network")


# The clouds' metadata services (sandbox-ai's EGRESS_METADATA, runtime.FOLLOW_METADATA): opened only as the human names
# them - an address and port, a network that holds one -, said with a warning (the user, 2026-12-28: agent and MCP).
METADATA_ADDRESSES = ("169.254.169.254", "169.254.170.2", "169.254.170.23", "100.100.100.200", "fd00:ec2::254",
                      "fd00:ec2::23")


def metadata_held(value):
    """The metadata services (METADATA_ADDRESSES) the network or address VALUE holds, in any notation (an IPv4-mapped
    one as its IPv4 network): [address]; [] for none or what is no network."""
    try:
        net = ipaddress.ip_network(str(value or "").strip(), strict=False)
    except ValueError:
        return []
    if net.version == 6 and net.subnet_of(ipaddress.ip_network("::ffff:0:0/96")):
        net = ipaddress.ip_network((int(net.network_address) & 0xFFFFFFFF, net.prefixlen - 96))
    return [address for address in METADATA_ADDRESSES
            if ipaddress.ip_address(address).version == net.version and ipaddress.ip_address(address) in net]


def metadata_target(value):
    """Whether VALUE (ADDRESS:PORT, [IPV6]:PORT) names a metadata service, in any notation."""
    match = re.fullmatch(r"\[([0-9A-Fa-f:.]+)\]:[0-9]{1,5}|([0-9.]+):[0-9]{1,5}", str(value or "").strip())
    if not match:
        return False
    try:
        return bool(metadata_held(str(ipaddress.ip_address(match[1] or match[2]))))
    except ValueError:
        return False


MCP_DEFAULT_FOLDER = "default"  # --mount TARGET=default: the folder's default (sandbox-ai's mcp.DEFAULT_HOST)
# The words for the server's /work (sandbox-ai's mcp_exchange.WORDS): exchange (the default: an empty folder of the
# session, the server's /work, the agent's /mcp/SERVER), empty (the same, only the server sees it), workspace (the start's
# project). The first two are always writable and take no mode.
MCP_WORK_WORDS = ("exchange", "empty", "workspace")
MCP_SESSION_WORDS = ("exchange", "empty")


def mcp_folder_value(value):
    """The HOST of an MCP server's --mount: an absolute path (path_value), MCP_DEFAULT_FOLDER - its default, the
    exchange folder for /work, else a folder of the server's own, made by sandbox-ai where it is added - or one of
    MCP_WORK_WORDS (for /work)."""
    text = str(value or "").strip()
    return text if text == MCP_DEFAULT_FOLDER or text in MCP_WORK_WORDS else \
        path_value(value, "a mount's host directory")


def mcp_mount_word(target, source, mode):
    """TARGET=SOURCE[:MODE] of a --mount: no mode for the folders that are always writable (exchange, empty, and the
    default of /work, which is the exchange folder), else with it. ValueError for a word at another target than /work."""
    if source in MCP_WORK_WORDS and target != "/work":
        raise ValueError(f"{source} is a folder of the session for /work only")
    if source in MCP_SESSION_WORDS or source == MCP_DEFAULT_FOLDER and target == "/work":
        return f"{target}={source}"
    return f"{target}={source}:{mode}"


def mcp_entry_unpublished(entry):
    """True when the catalog ENTRY (this machine's, or a host's in the shape remote_catalog_entry gives) has no
    published image - the catalog lists it for review, or its license forbids one (CodeQL: build-only) - so it is
    built from its source on the host (`mcp add --build`) and `mcp add` alone would refuse it."""
    return isinstance(entry, dict) and not entry.get("digest") and not entry.get("_listed") \
        and entry.get("kind") in (None, "oci")


def mcp_add_args(entry, name_as=None, mounts=(), env=(), network=None, memory=None, pids=None, catalogs=(),
                 no_pull=False, engine=None, unsigned=False, vpn=None, cpus=None, tmp=None, allow_given=False,
                 tls_check=None):
    """(the words after `sandbox-ai` of `mcp add ... ENTRY`, the host directories mounted writable) with --as,
    --mount TARGET=HOST:MODE, --env, --network, --memory, --cpus, --pids, --catalog, --no-pull, --backend,
    --unsigned, --vpn and --tls-check (on, off), every value checked as the web interface checks it. ValueError says
    what is wrong."""
    if not re.fullmatch(MCP_ENTRY, str(entry or "")):
        raise ValueError("not a catalog entry (duckduckgo, hub:binwalk)")
    args, writable = ["mcp", "add"], []
    if name_as:
        if not re.fullmatch(MCP_NAME, str(name_as)):
            raise ValueError("a name for --mcp is 1-32 letters, digits, '_' or '-'")
        args.append(f"--as={name_as}")
    for target, source, mode in mounts:
        target, source = path_value(target, "a mount's target"), mcp_folder_value(source)
        if mode not in ("ro", "rw") or "=" in target + source or ":" in target + source:
            raise ValueError("a mount is TARGET=HOST with ro or rw (no '=' or ':' in the paths)")
        args.append("--mount=" + mcp_mount_word(target, source, mode))
        # (its default: the exchange folder, its own folder; a word: the session's or the project - nothing of yours)
        if mode == "rw" and source != MCP_DEFAULT_FOLDER and source not in MCP_WORK_WORDS:
            writable.append(source)
    for variable in env:
        args.append(f"--env={env_spec(variable)}")  # NAME, NAME=VALUE or NAME@SECRET
    if network:
        network = mcp_network(network)
        if network not in MCP_NETWORKS:
            raise ValueError("the network is offline, egress-all, session, internet, allowlist, lan or targets")
        args.append(f"--network={network}")
    if tls_check and tls_check != "default":
        if tls_check not in MCP_TLS_CHECKS:
            raise ValueError("the TLS name check is on, off or default")
        args.append(f"--tls-check={tls_check}")
    if memory:
        if not re.fullmatch(SIZE, str(memory)):
            raise ValueError("memory is a size: 512m, 2g")
        args.append(f"--memory={memory}")
    if cpus is not None:
        if not re.fullmatch(CPUS, str(cpus)):
            raise ValueError("CPUs: a number, like 2 or 1.5")
        args.append(f"--cpus={cpus}")
    if pids is not None:
        if isinstance(pids, bool) or not isinstance(pids, int) or not 1 <= pids <= 1000000:
            raise ValueError("processes: a whole number")
        args.append(f"--pids={pids}")
    if tmp:
        if not re.fullmatch(SIZE, str(tmp)):
            raise ValueError("/tmp is a size: 64m, 1g")
        args.append(f"--tmp={tmp}")
    args += catalog_options(catalogs)
    if no_pull:
        args.append("--no-pull")
    if engine:
        if engine not in ("podman", "bwrap", "both"):
            raise ValueError("the backend is podman, bwrap or both")
        args.append(f"--backend={engine}")
    if vpn:
        if not re.fullmatch(VPN_PROFILE, str(vpn)):
            raise ValueError("a VPN profile's name is 1-32 lower-case letters, digits, '_' or '-'")
        args.append(f"--vpn={vpn}")
    if unsigned:
        args.append("--unsigned")
    if allow_given:  # (the target named by a variable given: released with it - sandbox-ai 0.2.25 on)
        args.append("--allow-given")
    return args + [entry], writable


CPUS = r"[0-9]{1,4}(?:\.[0-9]{1,2})?"  # a CPU limit (mcp.checked_cpus checks its range)


ENV_VALUE_LIMIT = 1024  # mcp.ENV_VALUE_LIMIT: a plain value of an MCP server's variable


def env_spec(value):
    """VALUE as one --env of `mcp add`/`mcp set` (or the VAR part of --mcp-env NAME:VAR...): NAME, NAME=VALUE (a value
    of one line, no control character, at most ENV_VALUE_LIMIT characters; mcp.py refuses what looks like a secret) or
    NAME@SECRET. ValueError says what is wrong."""
    text = str(value if value is not None else "")
    name, equals, rest = text.partition("=")
    if equals:
        if not re.fullmatch(VARIABLE, name):
            raise ValueError("a variable is letters, digits and _, not starting with a digit")
        if len(rest) > ENV_VALUE_LIMIT or any(ord(c) < 32 or ord(c) == 127 for c in rest):
            raise ValueError(f"{name}: a value is one line of at most {ENV_VALUE_LIMIT} characters")
        return text
    name, at, secret = text.partition("@")
    if not re.fullmatch(VARIABLE, name) or (at and not re.fullmatch(VARIABLE, secret)):
        raise ValueError("a variable is letters, digits and _, not starting with a digit (NAME, NAME=VALUE or "
                         "NAME@SECRET)")
    return text


def mcp_set_args(name, stop=False, **changes):
    """The words after `sandbox-ai` of `mcp set NAME` with CHANGES: memory, cpus, pids (a value, or "default": back to
    the default), network (MCP_NETWORKS), mounts ([(target, host folder, "ro"|"rw")]: all of them; [] none), env
    ([NAME, NAME=VALUE or NAME@SECRET]: all of them; [] none - env_spec), vpn (a profile, or None: none); STOP: --stop.
    Every value checked for its form here (the
    command checks the rest as `mcp add` does). ValueError says what is wrong."""
    if not re.fullmatch(MCP_NAME, str(name or "")):
        raise ValueError("a name for --mcp is 1-32 letters, digits, '_' or '-'")
    if set(changes) - {"memory", "cpus", "pids", "tmp", "network", "mounts", "env", "vpn", "recommended",
                       "allow_given", "tls_check"}:
        raise ValueError("only memory, cpus, pids, tmp, network, tls_check, mounts, env and vpn can be set")
    args = ["mcp", "set", str(name)]
    if changes.get("allow_given"):
        args.append("--allow-given")
    if changes.get("recommended"):
        args.append("--recommended")
    for key, pattern in (("memory", SIZE), ("cpus", CPUS), ("pids", r"[0-9]{1,7}"), ("tmp", SIZE)):
        if key in changes:
            value = str(changes[key])
            if value != "default" and not re.fullmatch(pattern, value):
                raise ValueError(f"{key}: not a value of its kind ({value[:40]})")
            args.append(f"--{key}={value}")
    if "network" in changes:
        network = mcp_network(changes["network"])
        if network not in MCP_NETWORKS:
            raise ValueError("the network is offline, egress-all, session, internet, allowlist, lan or targets")
        args.append(f"--network={network}")
    if "tls_check" in changes:
        if changes["tls_check"] not in MCP_TLS_CHECKS:
            raise ValueError("the TLS name check is on, off or default")
        args.append(f"--tls-check={changes['tls_check']}")
    if "mounts" in changes:
        if not changes["mounts"]:
            args.append("--no-mounts")
        for target, source, mode in changes["mounts"]:
            target, source = path_value(target, "a mount's target"), mcp_folder_value(source)
            if mode not in ("ro", "rw") or "=" in target + source or ":" in target + source:
                raise ValueError("a mount is TARGET=HOST with ro or rw (no '=' or ':' in the paths)")
            args.append("--mount=" + mcp_mount_word(target, source, mode))
    if "env" in changes:
        if not changes["env"]:
            args.append("--no-env")
        for variable in changes["env"]:
            args.append(f"--env={env_spec(variable)}")
    if "vpn" in changes:
        if changes["vpn"]:
            if not re.fullmatch(VPN_PROFILE, str(changes["vpn"])):
                raise ValueError("a VPN profile's name is 1-32 lower-case letters, digits, '_' or '-'")
            args.append(f"--vpn={changes['vpn']}")
        else:
            args.append("--no-vpn")
    if stop:
        args.append("--stop")
    return args


# What `sandbox-ai mcp add` says when it refuses an entry only because its catalog is not signed by a trusted key
# (mcp.check_signature; webui.MCP_UNSIGNED_HINT the same): `mcp add` has no --json, so its words are the signal. A
# signature that does not verify is a different refusal, never offered to be taken anyway.
MCP_UNSIGNED_HINT = "--unsigned adds it anyway"
MCP_UNSIGNED_SOURCE = re.compile(r"\((?P<catalog>(?:https://|/)\S+?)\.sig cannot be read\)")


def is_burp(definition):
    """Whether DEFINITION is the catalog's Burp (sandbox-ai's burp.py: "burp" with its mode)."""
    return isinstance(definition, dict) and isinstance(definition.get("burp"), dict) and \
        definition["burp"].get("mode") in ("host", "container")


def burp_text(definition):
    """What the MCP page and the board show of a Burp server: its edition and mode, where it is reached (host mode)
    or which jar runs (container mode) - "Burp Suite Professional, host mode (127.0.0.1:9876)"."""
    from .i18n import tr  # (no Qt)
    record = definition["burp"]
    edition = {"community": "Community", "professional": "Professional"}.get(record.get("edition"))
    title = tr("Burp Suite {edition}", edition=edition) if edition else tr("Burp Suite (edition not known yet)")
    if record.get("mode") == "container":
        jar = record.get("jar") if isinstance(record.get("jar"), dict) else {}
        return tr("{title}, container mode ({jar})", title=title, jar=printable(str(jar.get("name") or "?"))[:120])
    where = str(definition.get("endpoint") or "http://127.0.0.1:9876/mcp").split("//", 1)[-1].split("/", 1)[0]
    return tr("{title}, host mode ({where})", title=title, where=printable(where)[:80])


def is_remote_server(definition):
    """Whether DEFINITION is a remote MCP server hosted on the internet (sandbox-ai's mcp_remote.py: "remote")."""
    return isinstance(definition, dict) and isinstance(definition.get("remote"), dict) and \
        isinstance(definition["remote"].get("url"), str)


def remote_text(definition):
    """What the MCP page and the board show of a remote server: where it is hosted and whether it takes a login -
    "remote https://api.elevenlabs.io/v1/mcp, OAuth login"."""
    from .i18n import tr  # (no Qt)
    remote = definition["remote"]
    url = printable(str(remote["url"]))[:200]
    login = remote.get("login", "oauth")
    return tr("remote {url}, OAuth login", url=url) if login == "oauth" else \
        tr("remote {url}, API key", url=url) if login == "key" else tr("remote {url}", url=url)


def is_endpoint_server(definition):
    """Whether DEFINITION is an endpoint entry's server on a machine of yours (sandbox-ai's endpoints.py: x64dbg in
    your Windows VM, "endpoint_entry")."""
    return isinstance(definition, dict) and isinstance(definition.get("endpoint_entry"), dict) and \
        isinstance(definition.get("endpoint"), str)


ENDPOINT_TITLES = {"mcp:x64dbg": N_("x64dbg (Windows debugger, in a VM of yours)")}


def endpoint_text(definition):
    """What the MCP page and the board show of a server on a machine of yours: what it is and where it is reached -
    "x64dbg (Windows debugger, in a VM of yours) at 192.168.56.101:9094"."""
    from .i18n import tr  # (no Qt)
    title = ENDPOINT_TITLES.get(str(definition.get("source") or ""))
    what = tr(title) if title else printable(str(definition.get("description") or definition.get("source") or "?"))[:120]
    where = str(definition["endpoint"]).split("//", 1)[-1].split("/", 1)[0]
    return tr("{what} at {where}", what=what, where=printable(where)[:80])


def origin_text(origin):
    """What the MCP list shows of where a server comes from (mcp list --json's "catalog" and "signed"): the catalog,
    and whether its signature was verified."""
    from .i18n import N_, tr  # (no Qt) the words sandbox-ai uses for a server not from a catalog, translated
    catalog = origin.get("catalog") if isinstance(origin.get("catalog"), str) else ""
    if catalog in (N_("built-in"), N_("own (mcp.json)"), N_("team"), N_("unknown (added before 0.1.78)")):
        catalog = tr(catalog)
    signed = origin.get("signed")
    if isinstance(origin.get("built"), dict):  # (mcp add --build: never signed, said so wherever it is shown)
        return printable(catalog + ", " + tr("built here, not signed"))[:300]
    return printable(catalog + (", " + tr("signed") if signed is True else ", " + tr("unsigned") if signed is False
                                else ""))[:300]


def mcp_unsigned_refusal(text):
    """None, or {"catalog": the catalog's URL or path, else ""} when TEXT (what a failed `sandbox-ai mcp add` said)
    is the refusal of an entry whose catalog no trusted key signed, which `mcp add --unsigned` takes."""
    text = str(text or "")
    if MCP_UNSIGNED_HINT not in text or "not signed by a trusted key" not in text:
        return None
    match = MCP_UNSIGNED_SOURCE.search(text)
    return {"catalog": printable(match["catalog"])[:2048] if match else ""}


def newer_shown(newer):
    """What the app shows of mcp.newer_pin's NEWER (a host's answer too): {"image": [old, new] or None, "rootfs": [...]
    or None, "signed": bool}, each digest printable and bounded; None for nothing newer (or not of that shape)."""
    if not isinstance(newer, dict):
        return None
    shown = {}
    for key in ("image", "rootfs"):
        pair = newer.get(key)
        if isinstance(pair, list) and len(pair) == 2:
            shown[key] = [printable(str(value))[:200] for value in pair]
    return {**shown, "signed": newer.get("signed") is True} if shown else None


def older_shown(older):
    """What the app shows of mcp.older_instances (a host's "older" too): [{"instance", "runs", "defined"}], each
    printable and bounded; [] for none (or not of that shape)."""
    if not isinstance(older, list):
        return []
    return [{key: printable(str(item.get(key) or ""))[:200] for key in ("instance", "runs", "defined")}
            for item in older[:32] if isinstance(item, dict) and isinstance(item.get("instance"), str)]


MCP_NEEDS = ("a device", "Tor")  # mcp.py LIMITED_SERVERS: what a server needs by design


def needs_shown(needs):
    """What the app shows of mcp.server_needs (a host's "needs" too): one of MCP_NEEDS, None for anything else."""
    return needs if needs in MCP_NEEDS else None


OUTDATED_MODES = ("off", "notify", "ask", "auto")  # outdated.py MODES
OUTDATED_KEYS = {"mcp": "mcp_update_mode", "toolchain": "toolchain_update_mode"}  # outdated.py KEYS
OUTDATED_KINDS = ("mcp", "mcp-instance", "toolchain", "image", "burp")
# outdated --update builds each image listed: minutes each, a dozen of them, and a long build is no failure (Cancel
# stops it): a day, as the command's own --hosts gives each host
OUTDATED_UPDATE_SECONDS = 24 * 3600


def only_words(only):
    """[--only=KINDS] of `sandbox-ai outdated` (ONLY: mcp, toolchain, image)."""
    return [f"--only={','.join(only)}"] if only else []


def outdated_data(data):
    """What `sandbox-ai outdated --json` printed, checked and bounded: {"items": [{"kind", "category", "name", "what",
    "command", "key", "signed", "auto" (True or why not), "code", "params" (what the code's sentence is filled with)}],
    "count", "read", "modes", "window", "security_mode", "told": [items told now], "asked", "taken", "waiting", "done":
    {"images": [{"name", "status" updated|failed|left, "detail"}], "running": [{"name", "kind", "restartable"}]} (what
    --update did with the images, and the starts still on the image from before)}. ValueError for another shape."""
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise ValueError("not the answer of sandbox-ai outdated --json")

    def items(values):
        found = []
        for item in values if isinstance(values, list) else []:
            if not isinstance(item, dict) or item.get("kind") not in OUTDATED_KINDS:
                continue
            found.append({"kind": item["kind"], "category": item.get("category") if item.get("category") in
                          ("mcp", "toolchain", "image") else "image",
                          "name": printable(str(item.get("name") or ""))[:80],
                          "what": printable_text(str(item.get("what") or ""))[:300],
                          "command": printable(str(item.get("command") or ""))[:200],
                          "key": printable(str(item.get("key") or ""))[:300], "signed": item.get("signed") is True,
                          "auto": True if item.get("auto") is True else printable_text(str(item.get("auto") or ""))[:300],
                          "code": printable(str(item.get("code") or ""))[:40], "params": words(item.get("params"))})
        return found[:500]

    def words(params):  # what a code's sentence is filled with: short printable words, or lists of them
        return {printable(str(key))[:40]: [printable_text(str(v))[:300] for v in value[:20]] if isinstance(value, list)
                else printable_text(str(value))[:300]
                for key, value in list((params if isinstance(params, dict) else {}).items())[:12]}
    done = data.get("done") if isinstance(data.get("done"), dict) else {}

    def rows(key):
        return [row for row in done.get(key) or [] if isinstance(row, dict) and isinstance(row.get("name"), str)]
    modes = data.get("modes") if isinstance(data.get("modes"), dict) else {}
    return {"items": items(data["items"]), "count": len(items(data["items"])),
            "read": data["read"] if isinstance(data.get("read"), (int, float)) and not isinstance(data["read"], bool)
            else None,
            "modes": {key: modes.get(key) if modes.get(key) in OUTDATED_MODES else "notify" for key in OUTDATED_KEYS},
            "window": printable(str(data.get("window") or ""))[:20],
            "security_mode": printable(str(data.get("security_mode") or ""))[:20],
            "told": items(data.get("told")), "asked": data.get("asked") is True,
            "taken": [printable(str(name))[:120] for name in data.get("taken") or [] if isinstance(name, str)][:50],
            "done": {"images": [{"name": printable(row["name"])[:80], "status": row["status"],
                                 "detail": printable_text(str(row.get("detail") or ""))[:300]}
                                for row in rows("images") if row.get("status") in ("updated", "failed", "left")][:100],
                     "running": [{"name": printable(row["name"])[:120], "kind": printable(str(row.get("kind") or ""))[:20],
                                  "restartable": row.get("restartable") is True} for row in rows("running")][:200]},
            "waiting": [printable_text(str(why))[:300] for why in data.get("waiting") or []][:50],
            # the update that runs there now (outdated --update elsewhere: another window, a terminal, the web page)
            "running": {"line": printable_text(str(running.get("line") or ""))[:300],
                        "started": running["started"] if isinstance(running.get("started"), (int, float))
                        and not isinstance(running["started"], bool) else None}
            if isinstance(running := data.get("running"), dict) else None}


UPDATE_ALL_STEPS = ("self", "catalogs", "images", "restart", "hosts")  # update_all.py's steps
UPDATE_ALL_STATES = ("updated", "failed", "left", "current")


def update_all_data(data):
    """What `sandbox-ai update --all --json` printed, checked and bounded: {"plan": {"self": {"do", "done", "what",
    "installed", "available"}, "catalogs": {"items": [{"kind", "name", "what"}], "problems"}, "images": {"build":
    [{"label", "why", "used_by", "args"}], "left": [{"label", "why"}], "note", "after_self"}, "restart": {"mode",
    "names"}, "hosts": [{"name", "note", "plan"}]}, "results": [{"step", "name", "status", "detail"}], "restart":
    {"pending": [{"name", "host", "kind"}]}, "ok"} ("results" and "ok" only after a run). ValueError for another
    shape."""
    if not isinstance(data, dict) or not isinstance(data.get("plan"), dict):
        raise ValueError("not the answer of sandbox-ai update --all --json")

    def word(value, limit=80):
        return printable(str(value or ""))[:limit]

    def words(value, limit=300):
        return printable_text(str(value or ""))[:limit]

    def rows(values, limit=200):
        return [value for value in (values if isinstance(values, list) else []) if isinstance(value, dict)][:limit]

    def plan_of(plan, depth=0):
        own = plan.get("self") if isinstance(plan.get("self"), dict) else {}
        catalogs = plan.get("catalogs") if isinstance(plan.get("catalogs"), dict) else {}
        images = plan.get("images") if isinstance(plan.get("images"), dict) else {}
        restart = plan.get("restart") if isinstance(plan.get("restart"), dict) else {}
        names = [*[word(name) for name in restart.get("running") or [] if isinstance(name, str)],
                 *[word(entry.get("name")) for entry in rows(restart.get("old"))],
                 *[word(entry.get("name")) for entry in rows(catalogs.get("instances"))]]
        return {"self": {"do": own.get("do") is True, "done": own.get("done") is True, "what": words(own.get("what")),
                         "installed": word(own.get("installed"), 40), "available": word(own.get("available"), 40)},
                "catalogs": {"items": [{"kind": word(item.get("kind"), 20), "name": word(item.get("name")),
                                        "what": words(item.get("what"))} for item in rows(catalogs.get("items"))],
                             "problems": [words(problem) for problem in catalogs.get("problems") or []
                                          if isinstance(problem, str)][:20]},
                "images": {"build": [{"label": word(item.get("label")), "why": words(item.get("why")),
                                      "used_by": [word(name) for name in item.get("used_by") or []
                                                  if isinstance(name, str)][:50],
                                      "args": [word(arg) for arg in item.get("args") or [] if isinstance(arg, str)][:12]}
                                     for item in rows(images.get("build"))],
                           "left": [{"label": word(item.get("label")), "why": words(item.get("why"))}
                                    for item in rows(images.get("left"))],
                           "note": words(images.get("note")) or None, "after_self": images.get("after_self") is True},
                "restart": {"mode": restart.get("mode") if restart.get("mode") in ("ask", "yes", "no") else "ask",
                            "names": list(dict.fromkeys(names))[:200]},
                "hosts": [{"name": word(host.get("name")), "note": words(host.get("note")) or None,
                           "plan": plan_of(host["plan"], depth + 1) if isinstance(host.get("plan"), dict) and not depth
                           else None} for host in rows(plan.get("hosts"), 50)]}
    found = {"plan": plan_of(data["plan"])}
    if "results" in data:
        found["results"] = [{"step": result["step"], "name": word(result.get("name"), 120),
                             "status": result["status"], "detail": words(result.get("detail"), 600)}
                            for result in rows(data.get("results"), 500)
                            if result.get("step") in UPDATE_ALL_STEPS and result.get("status") in UPDATE_ALL_STATES]
        pending = (data.get("restart") or {}).get("pending") if isinstance(data.get("restart"), dict) else []
        found["restart"] = {"pending": [{"name": word(entry.get("name")), "kind": word(entry.get("kind"), 20),
                                         "host": word(entry["host"]) if isinstance(entry.get("host"), str) else None}
                                        for entry in rows(pending) if isinstance(entry.get("name"), str)
                                        and entry.get("restartable") is not False]}
        found["ok"] = not any(result["status"] == "failed" for result in found["results"])
    return found


def short_digest(value):
    """The first 12 of an image's digest (REF@sha256:HEX) or of a rootfs's SHA-256."""
    value = str(value)
    return value.rpartition("@sha256:")[2][:12] if "@sha256:" in value else value[:12]


def mcp_start_args(name, engine=None, vpn=None, for_start=None, restart=False, again=()):
    """The words after `sandbox-ai` of `mcp start [--backend B] [--vpn PROFILE] [--for START --json [--restart
    [AGAIN]]] NAME`, checked (AGAIN: again_args). ValueError says what is wrong."""
    if not re.fullmatch(MCP_NAME, str(name or "")):
        raise ValueError("not an MCP server's name")
    args = ["mcp", "start"]
    if engine:
        if engine not in ("podman", "bwrap"):
            raise ValueError("the backend is podman or bwrap")
        args.append(f"--backend={engine}")
    if vpn:
        if not re.fullmatch(VPN_PROFILE, str(vpn)):
            raise ValueError("a VPN profile's name is 1-32 lower-case letters, digits, '_' or '-'")
        args.append(f"--vpn={vpn}")
    if for_start:
        if not valid_run(for_start):
            raise ValueError("not a start's name")
        args += [f"--for={for_start}", "--json"] + (["--restart", *again_args(again)] if restart else [])
    elif restart:
        raise ValueError("a restart goes with a start (--for)")
    else:  # (its refusal as JSON, with the fixes the page offers - dead-end round R01; an older host: START_JSON_OLDER)
        args.append("--json")
    return args + [name]


# What a sandbox-ai before 0.2.91 says to `mcp start NAME --json` (it took --json only with --for): the start is run
# again without it there.
START_JSON_OLDER = "--json go with --for START"


def privacy_check_args(paths, rules_dir=None, project=None, every=False):
    """The words after `sandbox-ai` of `privacy-check --json [--rules-dir=DIR] [--project=NAME] [--all] -- PATH...`
    (paths absolute, on the host that checks them). ValueError says what is wrong."""
    paths = [path_value(path, "a repository") for path in paths or () if str(path).strip()]
    if not paths:
        raise ValueError("the repositories to check: absolute paths")
    if len(paths) > 32:
        raise ValueError("at most 32 repositories at once")
    args = ["privacy-check", "--json"]
    if rules_dir:
        args.append(f"--rules-dir={path_value(rules_dir, 'the rules directory')}")
    if project:
        if not re.fullmatch(PROJECT_RULES, str(project)):
            raise ValueError("the project is the name of a rule file (letters, digits, '_', '.', '-')")
        args.append(f"--project={project}")
    if every:
        args.append("--all")
    return [*args, "--", *paths]


def update_args(version=None, check=False):
    """`update [--check] [--version X.Y.Z]`: this machine's own signed update (install.sh's)."""
    if version and not re.fullmatch(VERSION, str(version)):
        raise ValueError("a version is X.Y.Z")
    return ["update", *(["--check"] if check else []), *([f"--version={version}"] if version else [])]


def demo_device_args(action, port=None):
    """`demo-device start [--port PORT]|status|stop`."""
    if action not in DEMO_ACTIONS:
        raise ValueError("start, status or stop")
    if port is not None and action == "start":
        if isinstance(port, bool) or not isinstance(port, int) or not 1024 <= port <= 65535:
            raise ValueError("the port is 1024-65535")
        return ["demo-device", "start", f"--port={port}"]
    return ["demo-device", action]

# == end of the start/host agent's section (module level) ==
