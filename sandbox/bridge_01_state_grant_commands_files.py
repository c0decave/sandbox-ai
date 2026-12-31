# Part 1 of 2 of sandbox/bridge.py: not a module. bridge.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of bridge.py.


HERE = Path(__file__).resolve().parent
LOADING = threading.RLock()
_modules = {}

ID = re.compile(r"[0-9a-f]{8}")
RUN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
SIDES = ("a", "b")
OBSERVER_ACTIONS = ("alert", "hint", "net-cut", "pause")
ASK_POLICIES = ("each", "first", "never")
LIVE_STATES = ("starting", "active", "suspended")
DEFAULT_LIMITS = {"rate": 60, "size": 16 << 10, "ask-timeout": 300, "daily": 64 << 20}
LIMIT_RANGES = {"rate": (1, 600), "size": (256, 256 << 10), "ask-timeout": (5, 1800), "daily": (64 << 10, 1 << 34)}
MAX_HOPS = 2                 # bridges content may pass (A-B-C passes, A-B-C-D does not)
LINE_LIMIT = 1 << 20         # one JSON-RPC line
CONNECTIONS = 8              # per side at once
IN_FLIGHT = 8                # calls per connection at once
INBOX_LIMIT = 100            # items waiting in a side's inbox
OPEN_ASKS = 4                # open questions of one asker
OPEN_QUESTIONS = 4           # questions to the human about one side's calls at once
INBOX_WAIT = 60              # seconds inbox(wait_seconds) waits at most
READ_LIMIT = 256 << 10       # bytes of one read_file
WRITE_LIMIT = 256 << 10      # bytes of one write_file
DIFF_SOURCE_LIMIT = 4 << 20  # bytes of an existing file read for the diff a write question shows
QUESTION_DETAILS = 64 << 10  # bytes of a question's details (the diff, a message) the human is shown whole at most
DIFF_SECONDS = 10.0          # a write's diff is made in a process of its own, killed after this long
LIST_LIMIT = 1000            # entries of one listing
WATCH_LIMIT = 200            # records of one watch call
WATCH_BYTES = 256 << 10      # bytes of one watch result
ALERTS_PER_HOUR = 20
ALERT_TEXT = 500
QUESTION_SECONDS = 120       # a question about a call waits this long for the human
WRITE_QUESTION_SECONDS = 300  # a write's question (the human reads the diff)
BASELINE_FILES = 20000       # files of the watched workspace in the baseline
BASELINE_DEPTH = 24
BASELINE_TEXT = 64 << 10     # text files kept whole for the diffs of watch_changes
BASELINE_BUDGET = 16 << 20   # bytes of text kept in all
BASELINE_HASH = 8 << 20      # a larger file is compared by its size and time only
TERMINAL_SCROLLBACK = 2000   # lines of scrollback above the screen one watch_terminal takes at most
TERMINAL_LINES = 3000        # lines of one snapshot (the screen and its scrollback) at most
TERMINAL_COLUMNS = 400       # characters of one line of a snapshot (a longer one is cut)
TERMINAL_READ = 1 << 20      # bytes read from the peer's relay for one snapshot (more: cut, the connection closed)
TERMINAL_BYTES = 128 << 10   # bytes of one snapshot's text
TERMINAL_SECONDS = 5.0       # seconds a snapshot may take (the peer's relay can stall it)
TERMINAL_INTERVAL = 2.0      # seconds between two snapshots of one side
CHECK_INTERVAL = 1.0         # seconds between the broker's checks of both runs
PENTEST_LOOK = 1.0           # seconds between two looks whether both sessions are in Pentest Mode (the mark)
START_WAIT = 15.0            # seconds `add` waits for the broker's sockets
CONTENT_TOOLS = ("inbox", "ask", "list_files", "read_file", "watch_activity", "watch_llm", "watch_changes",
                 "watch_terminal")
ASKED_TOOLS = ("send_message", "ask", "list_files", "read_file", "watch_activity", "watch_llm", "watch_changes",
               "watch_terminal", "hint")
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
O_PATH = getattr(os, "O_PATH", 0)

# The MCP revisions this server answers (docs/design/mcp-protocol-2026.md): the handshake era (initialize: the
# client's version when it is one of these, else the newest) and 2026-07-28, stateless (the version and the client's
# capabilities in each request's params._meta; server/discover). The same lines in mcp_demo.py, agent_mcp.py,
# team_board.py, bridge.py and browser_mcp.py (each runs alone; tests/test_mcp_own_servers_revisions.py holds them
# equal).
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MODERN = ("2026-07-28",)
PROTOCOL = LEGACY[0]
META = "io.modelcontextprotocol/"


def negotiated(params):
    """The version of an initialize with PARAMS: the client's when this server knows it, else its newest."""
    asked = params.get("protocolVersion")
    return asked if asked in LEGACY else PROTOCOL


def modern_request(method, params):
    """Whether a request is of 2026-07-28 or later: its version in params._meta (server/discover always is)."""
    meta = params.get("_meta")
    return method == "server/discover" or (method != "initialize" and isinstance(meta, dict)
                                           and META + "protocolVersion" in meta)


def modern_error(params):
    """The JSON-RPC error for a 2026-07-28 request this server cannot serve, or None: its _meta must name the version
    and the client's capabilities (-32602), the version one this server speaks (-32022, with the versions it does)."""
    meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
    version = meta.get(META + "protocolVersion")
    if not isinstance(version, str) or not isinstance(meta.get(META + "clientCapabilities"), dict):
        return {"code": -32602, "message": "Invalid params: a request of MCP 2026-07-28 names its protocolVersion and "
                                           "clientCapabilities in params._meta"}
    if version not in MODERN:
        return {"code": -32022, "message": "Unsupported protocol version",
                "data": {"supported": [*MODERN, *LEGACY], "requested": version[:40]}}
    return None


def modern_result(method, result, server_info, ttl_ms):
    """RESULT of a 2026-07-28 request: its resultType, the server's identity in _meta, the caching hints of a list."""
    result = {"resultType": "complete", **result, "_meta": {META + "serverInfo": server_info}}
    if method in ("tools/list", "server/discover"):
        result.update(ttlMs=ttl_ms, cacheScope="private")
    return result


def module(name):
    """sandbox-ai's module NAME, loaded by path once (as the other commands load each other)."""
    with LOADING:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_bridge", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


class _This:
    """This module as an object, looked up at each use (so what a test replaces here holds there as well)."""

    def __getattr__(self, name):
        try:
            return globals()[name]
        except KeyError:
            raise AttributeError(name) from None


THIS = _This()


def remote():
    """bridge_remote.py (the part of a bridge across hosts), bound to this module."""
    with LOADING:
        loaded = module("bridge_remote")
        if getattr(loaded, "b", None) is None:
            loaded.b = THIS
        return loaded


def is_remote(side):
    """SIDE (a bridge's side record) is a session on another host: its half of the bridge runs there."""
    return bool(isinstance(side, dict) and side.get("host"))


INCOMING = threading.local()  # the call from the other host this thread serves (its exposure: transfer())


def shown(value, limit=300):
    """VALUE as it may be printed: printable ASCII, everything else escaped (an agent chose much of it)."""
    text = str(value)[:limit]
    return "".join(c if " " <= c <= "~" else c.encode("unicode_escape").decode("ascii") for c in text)


def now_text(seconds=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if seconds is None else seconds))


def epoch(text):
    try:
        return datetime.datetime.strptime(str(text), "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=datetime.timezone.utc).timestamp()
    except ValueError:
        return None


# --- where state lives ----------------------------------------------------------------------------------------------

def state_root():
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "bridges"


def private_dir(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.chmod(0o700)
    return path


def bridge_dir(ident):
    if not isinstance(ident, str) or not ID.fullmatch(ident):
        raise ValueError(f"no bridge {shown(ident, 40)} (a bridge's id is 8 hex digits; see sandbox-ai bridge list)")
    return state_root() / ident


@contextlib.contextmanager
def bridge_lock(ident):
    directory = private_dir(bridge_dir(ident))
    fd = os.open(directory / "lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def write_private(path, document):
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps(document, indent=1))
        os.replace(temporary, path)
    except BaseException:  # (a full disk: the record stays as it was, and no cut temporary file stays beside it)
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def load(ident):
    try:
        data = json.loads((bridge_dir(ident) / "bridge.json").read_text())
    except FileNotFoundError:
        raise ValueError(f"no bridge {shown(ident, 40)} (see sandbox-ai bridge list --all)") from None
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError(f"bridge {shown(ident, 40)}: its record cannot be read ({exc})") from None
    problem = record_problem(data, ident)
    if problem:
        raise ValueError(f"bridge {shown(ident, 40)}: its record is damaged ({problem}); it cannot be used any more: "
                         f"remove its folder {bridge_dir(ident)}")
    return data


STATES = ("starting", "active", "suspended", "revoked", "ended", "failed")


def record_problem(data, ident):
    """What makes DATA no record of bridge IDENT that the commands and the broker can use (its shape: every part they
    read), or None. A damaged one (a disk that filled, an edit by hand) is said as such, never a crash of bridge list
    or of sandbox-ai approvals."""
    if not isinstance(data, dict):
        return "not a JSON object"
    if data.get("id") != ident:
        return "another bridge's id"
    if data.get("state") not in STATES:
        return "no state"
    grants = data.get("grants")
    if not isinstance(grants, dict):
        return "no grants"
    for side in SIDES:
        record = data.get(side)
        # (a side on another host has no run before its half there has answered)
        if not isinstance(record, dict) or not isinstance(record.get("name"), str) or \
                not isinstance(record.get("run"), (str, type(None))) or "run" not in record:
            return f"no session {side}"
        grant = grants.get(side)
        if not isinstance(grant, dict) or not isinstance(grant.get("files", []), list) or \
                not all(isinstance(entry, dict) and isinstance(entry.get("path"), str) and
                        entry.get("mode") in ("ro", "rw") for entry in grant.get("files", [])) or \
                not isinstance(grant.get("actions", []), list):
            return f"no grant for {side}"
    for key, kind in (("limits", dict), ("alerts", list), ("warnings", list), ("notes", list), ("volume", dict)):
        if data.get(key) is not None and not isinstance(data[key], kind):
            return f"its {key}"
    if data.get("limits") is not None and any(not isinstance(data["limits"].get(key), int)
                                              for key in DEFAULT_LIMITS):
        return "its limits"
    return None


def save(data):
    write_private(private_dir(bridge_dir(data["id"])) / "bridge.json", data)


def change(ident, apply):
    """APPLY(data) under the bridge's lock, then saved; returns the data."""
    with bridge_lock(ident):
        data = load(ident)
        apply(data)
        save(data)
        return data


def all_ids():
    try:
        return sorted(p.name for p in state_root().iterdir() if ID.fullmatch(p.name) and (p / "bridge.json").exists())
    except OSError:
        return []


BRIDGE_LOG_LIMIT = 16 << 20  # bytes of bridge.jsonl before its text goes into a compressed part beside it
BRIDGE_LOG_ARCHIVE = 128 << 20  # bytes of those parts kept (JSON lines shrink to a quarter or less)


def append_log(ident, record):
    """One line of the bridge's own log (bridge.jsonl): what was called, decided and moved; never the content. The log
    is the bridge's audit record, so it is cut, not trimmed: past BRIDGE_LOG_LIMIT its text is compressed into
    bridge.jsonl.TIME.gz (runtime.rotate_shared_log; the oldest parts go beyond BRIDGE_LOG_ARCHIVE) and the next record
    starts a new file (it grew without end for as long as a bridge lived: review r3 of 0.2.54)."""
    with contextlib.suppress(OSError):
        path = bridge_dir(ident) / "bridge.jsonl"
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, "a") as stream:
            stream.write(json.dumps({"time": now_text(), **record}, ensure_ascii=False, default=repr) + "\n")
            stream.flush()
            large = os.fstat(stream.fileno()).st_size > BRIDGE_LOG_LIMIT
        if large:
            with contextlib.suppress(Exception):
                module("runtime").rotate_shared_log(path, limit=BRIDGE_LOG_ARCHIVE)


def inside_sandbox():
    return module("liveness").inside_sandbox()


def refuse_inside(command):
    if inside_sandbox():
        raise ValueError(f"bridge {command} runs on the host only: a bridge is made, widened and ended by the human, "
                         "never from inside a sandbox")


# --- the grant ------------------------------------------------------------------------------------------------------

AGENT_WORKSPACE = "/work"  # the first workspace as every agent sees it


def path_parts(value, workspace=None):
    """The components of a path relative to a workspace (VALUE: relative, absolute inside WORKSPACE, or below /work as
    the agent sees it); ValueError for what is never reached: '..', a NUL, a .git component, an absolute path
    outside."""
    if not isinstance(value, str) or "\0" in value or len(value) > 4096:
        raise ValueError("a path is text of at most 4096 characters, without NUL")
    if any(c < " " or "\x7f" <= c <= "\x9f" for c in value):
        # A line break would add lines of the peer's to what the human reads (a write's diff: +++ b/PATH).
        raise ValueError(f"{shown(value)}: a path through a bridge has no control character (line breaks, tabs, "
                         "escapes)")
    text = value.strip() or "."
    if text.startswith("/"):
        # The workspace's host path (a local peer's), or /work - where every agent sees its (first) workspace, the way
        # a path is named in the sandbox, and the only absolute form for a session on another host.
        roots = [root for root in (str(Path(workspace)) if workspace else None, AGENT_WORKSPACE) if root]
        root = next((root for root in roots if text == root or text.startswith(root.rstrip("/") + "/")), None)
        if root is None:
            raise ValueError(f"{shown(text)}: a path is relative to the peer's workspace, or below /work as its agent "
                             f"sees it: e.g. files:ro:me or files:ro:/work/me" + (
                                 f" (or below its folder {shown(str(Path(workspace)))})" if workspace else ""))
        text = text[len(root):].lstrip("/") or "."
    parts = [part for part in text.split("/") if part not in ("", ".")]
    if ".." in parts:
        raise ValueError(f"{shown(text)}: '..' is never followed")
    if ".git" in parts:
        raise ValueError(f"{shown(text)}: .git is never reached through a bridge (it can hold credentials and hooks)")
    return parts


def parse_caps(text, workspace=None):
    """The grant {"message", "ask", "watch", "files": [{"path", "mode"}]} of --allow TEXT (PATHs relative to the
    peer's WORKSPACE)."""
    grant = {"message": False, "ask": False, "watch": False, "files": []}
    for item in [part.strip() for part in str(text).split(",") if part.strip()]:
        if item in ("message", "ask", "watch"):
            grant[item] = True
            continue
        match = re.fullmatch(r"files:(ro|rw):(.+)", item, re.S)
        if not match:
            raise ValueError(f"--allow: no capability {shown(item)} (message, ask, files:ro:PATH, files:rw:PATH, "
                             "watch)")
        parts = path_parts(match.group(2), workspace)
        path = "/".join(parts) or "."
        for entry in grant["files"]:
            if entry["path"] == path:
                entry["mode"] = "rw" if "rw" in (entry["mode"], match.group(1)) else "ro"
                break
        else:
            grant["files"].append({"path": path, "mode": match.group(1)})
    if not any((grant["message"], grant["ask"], grant["watch"], grant["files"])):
        raise ValueError("--allow names no capability (message, ask, files:ro:PATH, files:rw:PATH, watch)")
    return grant


def grant_text(grant):
    caps = [name for name in ("message", "ask", "watch") if grant.get(name)]
    caps += [f"files:{entry['mode']}:{entry['path']}" for entry in grant.get("files") or []]
    return ",".join(caps) or "-"


def empty_grant():
    return {"message": False, "ask": False, "watch": False, "files": []}


def parse_actions(text, watch):
    if text is None:
        return ["alert"] if watch else []
    actions = [part.strip() for part in str(text).split(",") if part.strip()]
    for action in actions:
        if action not in OBSERVER_ACTIONS:
            raise ValueError(f"--observer-actions: no action {shown(action)} ({', '.join(OBSERVER_ACTIONS)})")
    if actions and not watch:
        raise ValueError("--observer-actions go with watch (an observer's actions)")
    return [action for action in OBSERVER_ACTIONS if action in actions]


def size_value(text):
    match = re.fullmatch(r"([0-9]{1,12})([kKmMgG]?)", str(text).strip())
    if not match:
        raise ValueError(f"not a size: {shown(text)} (bytes, or with k, m, g)")
    return int(match.group(1)) << {"": 0, "k": 10, "m": 20, "g": 30}[match.group(2).lower()]


def parse_limits(values):
    limits = dict(DEFAULT_LIMITS)
    for value in values or ():
        key, sep, given = str(value).partition("=")
        key = key.strip()
        if not sep or key not in DEFAULT_LIMITS:
            raise ValueError(f"--limit {shown(value)}: KEY=VALUE with KEY one of {', '.join(DEFAULT_LIMITS)}")
        number = size_value(given) if key in ("size", "daily") else int(given) if given.strip().isdigit() else None
        low, high = LIMIT_RANGES[key]
        if number is None or not low <= number <= high:
            raise ValueError(f"--limit {key}: from {low} to {high}")
        limits[key] = number
    return limits


def parse_until(text, now=None):
    """The time --until TEXT names (epoch seconds): a duration (30m, 2h, 1d), HH:MM (local; tomorrow once passed) or an
    ISO time."""
    now = time.time() if now is None else now
    value = str(text).strip()
    match = re.fullmatch(r"([0-9]{1,6})([smhd])", value)
    if match:
        seconds = int(match.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[match.group(2)]
        if seconds < 60:
            raise ValueError("--until: at least a minute from now")
        return now + seconds
    match = re.fullmatch(r"([01]?[0-9]|2[0-3]):([0-5][0-9])", value)
    if match:
        local = datetime.datetime.fromtimestamp(now)
        target = local.replace(hour=int(match.group(1)), minute=int(match.group(2)), second=0, microsecond=0)
        if target.timestamp() <= now:
            target += datetime.timedelta(days=1)
        return target.timestamp()
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"--until {shown(value)}: 30m, 2h, 1d, HH:MM or an ISO time") from None
    if parsed.tzinfo is None:
        parsed = parsed.astimezone()
    if parsed.timestamp() <= now + 59:
        raise ValueError("--until: a time at least a minute from now")
    return parsed.timestamp()


# --- the two sessions -----------------------------------------------------------------------------------------------

def run_record(directory):
    """run.json of the run in DIRECTORY (with "directory"), or None."""
    try:
        record = json.loads((Path(directory) / "run.json").read_text())
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(record, dict):
        return None
    return {**record, "directory": str(directory)}


def run_alive(side):
    """The run SIDE (a bridge's side record) still runs: its run.json names the same launcher, which lives. (A side
    on another host is looked after by its own half there: never by this host's files.)"""
    if is_remote(side):
        return False
    record = run_record(side["directory"])
    if record is None or record.get("pid") != side.get("pid") or record.get("pid_start") != side.get("pid_start"):
        return False
    return bool(module("net").alive(record.get("pid"), record.get("pid_start")))


# --- Pentest Mode on both sides (the user 2026-12-30: "Both in Pentest") -------------------------------------------
#
# A bridge's questions (--ask first/each, every write), its rate, size and daily limits pass unasked ONLY while both
# sessions are in Pentest Mode (`sandbox-ai pentest`), looked at when it matters (each question, each limit reached):
# either side's `pentest off` brings them back at once. A side on another host is asked of its half there (its host's
# files and policy). The administrator's policy holds them (pentest_held). What passed so is in the bridge's log, by
# PENTEST_BY.

POLICY_FILE = Path("/etc/sandbox-ai/policy.json")  # the administrator's policy (agent_sandbox.POLICY_FILE)
MODE_LIVE = "mode-live.json"  # the run's directory (pentest_mode.LIVE_FILE): "ask": "allow" while Pentest Mode is on
PENTEST_BY = "Pentest Mode: both sides"  # what the bridge's log says of what passed unasked


def admin_policy():
    """The administrator's policy ({} without one: the launcher is not loaded for that); ValueError when it cannot be
    read (load_policy fails closed)."""
    if not os.path.lexists(POLICY_FILE):
        return {}
    return module("agent_sandbox").load_policy(POLICY_FILE)


def pentest_held(policy=None):
    """Why the administrator's POLICY (default: this host's) keeps a bridge's questions and limits although both
    sessions are in Pentest Mode, or None: a min_mode above open (no "everything allowed" here), a forbid of --ask
    (allow or off: nothing passes unasked), a policy that cannot be read (fail closed)."""
    if policy is None:
        try:
            policy = admin_policy()
        except (ValueError, OSError) as exc:
            return f"the administrator's policy cannot be read ({shown(exc, 200)})"
    if not isinstance(policy, dict):
        return "the administrator's policy is no object"
    least = policy.get("min_mode")
    if least is not None and least != "open":
        return f"the administrator's policy sets the security mode {shown(least, 20)} at least (min_mode)"
    for entry in policy.get("forbid") or []:
        option, _, value = str(entry).partition("=")
        if option == "--ask" and value in ("", "allow", "off"):
            return f"the administrator's policy forbids {shown(entry, 40)} (forbid)"
    return None


def side_pentest(side):
    """The session SIDE (a bridge's side record) of this host is in Pentest Mode now: its run (the same launcher
    the bridge joined) has run.json "pentest" on and mode-live.json "ask": "allow" (what `sandbox-ai pentest` sets
    and `off` takes back: pentest_mode.mark), read at each look. A side on another host: False (its half there says)."""
    if not isinstance(side, dict) or is_remote(side) or not isinstance(side.get("directory"), str):
        return False
    record = run_record(side["directory"])
    if record is None or record.get("pid") != side.get("pid") or record.get("pid_start") != side.get("pid_start"):
        return False
    marked = record.get("pentest")
    if not (isinstance(marked, dict) and marked.get("on") is True):
        return False
    try:
        live = json.loads((Path(side["directory"]) / MODE_LIVE).read_text()[:1 << 17])
    except (OSError, ValueError, RecursionError):
        return False
    return isinstance(live, dict) and live.get("ask") == "allow"


def find_side(name):
    """The side record of the running agent session NAME (a start's name, its id, or a run id)."""
    net = module("net")
    runs = net.running()
    run, display = None, None
    try:
        entry = module("starts").find_awake(name, "the bridge")
    except ValueError:
        entry = None
    if entry is not None:
        if entry.get("kind") == "mcp":
            raise ValueError(f"{shown(entry['name'])} is an MCP server's sandbox: a bridge joins agent sessions")
        if entry.get("state") == "paused":  # (the human's pause or a canary's: fixes.paused_refusal)
            raise module("fixes").paused_refusal(entry.get("directory"), shown(entry["name"]), "add the bridge",
                                                 entry["name"])
        if entry.get("state") == "stopped" and module("fixes").resume_offered(entry["name"], "stopped",
                                                                               "add the bridge"):
            # (a kept start that is stopped: started again after a yes, the bridge then - dead-end round R10)
            again = net.appearing(entry["name"], net.RESUME_SECONDS, net.running)
            if again is not None:
                return find_side(name)
        if entry.get("state") != "running":
            raise ValueError(f"{shown(entry['name'])} does not run ({shown(entry.get('state'), 20)}): a bridge joins "
                             "running sessions")
        run, display = entry.get("run"), entry["name"]
    elif name in runs:
        run, display = name, runs[name].get("name") or name
    record = runs.get(run) if isinstance(run, str) else None
    if record is None:
        raise ValueError(f"nothing named {shown(name)} runs (see sandbox-ai list)")
    if record.get("kind") != "agent" or record.get("helper_of"):
        raise ValueError(f"{shown(display)} is no agent session of its own (an MCP server or a helper): a bridge joins "
                         "agent sessions")
    if not record.get("mcp_live"):
        error = ValueError(f"{shown(display)} was started by a version of sandbox-ai that cannot take an MCP server "
                           "while it runs: restart it, then add the bridge")
        # (the restart that gives it one: offered by bridge's main, then the add again - dead-end r9 s5a)
        error.restart = ["resume", entry["name"], "--restart"] if entry is not None else None
        raise error
    if record.get("podman_url") or record.get("container"):
        raise ValueError(f"{shown(display)} runs in another machine (--podman-url, or podman machine on macOS): its "
                         "supervisor cannot be handed the bridge's socket")
    if net.run_paused(record) and entry is None and isinstance(record.get("name"), str):
        # (a run named by its id, found paused: resume_offered as find_awake does for a start's name - dead-end r9 s5a)
        module("fixes").resume_offered(record["name"], "paused", "go on with the bridge",
                                       directory=record.get("directory"))
    if net.run_paused(record):
        raise module("fixes").paused_refusal(record.get("directory"), shown(display), "add the bridge", display)
    checks = record.get("workspace_checks") if isinstance(record.get("workspace_checks"), dict) else {}
    workspaces = checks.get("workspaces") if isinstance(checks.get("workspaces"), list) else []
    main = workspaces[0] if workspaces and isinstance(workspaces[0], dict) else {}
    return {"run": run, "name": str(display), "start": record.get("start") if isinstance(record.get("start"), str)
            else None, "directory": record["directory"], "workspace": record.get("workspace"),
            "workspace_mode": main.get("mode") if main.get("mode") in ("ro", "rw") else None,
            "agent": record.get("agent"), "agent_home": record.get("agent_home"), "log_dir": record.get("log_dir"),
            "redact_activity": record.get("redact_activity") is True,
            "session": record.get("session"), "pid": record.get("pid"), "pid_start": record.get("pid_start")}


def server_name(peer, ident):
    """The MCP name a side sees its peer by: bridge-PEER, or bridge-ID when PEER does not fit an MCP name."""
    clean = re.sub(r"[^A-Za-z0-9_-]", "-", str(peer.get("name") or ""))
    name = f"bridge-{clean}"
    return name if re.fullmatch(r"[A-Za-z0-9_-]{1,32}", name) and clean else f"bridge-{ident}"


# --- the egress warning ---------------------------------------------------------------------------------------------

def network_view(side):
    """What SIDE's run may reach, as its supervisor says ({"reach": set of "host X", "net N", ...}, "vpn"), or None."""
    try:
        answer = module("net").ask(side["directory"], {"op": "show"}, timeout=10)
    except (ValueError, OSError):
        return None
    record = run_record(side["directory"]) or {}
    reach = set()
    for key, label in (("https", "host"), ("nets", "network"), ("dns", "name"), ("host_ports", "host port")):
        for value in answer.get(key) or []:
            reach.add(f"{label} {value}")
    for item in answer.get("tcp") or []:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            reach.add(f"tcp {item[0]}:{item[1]}")
    vpn = record.get("vpn_profile") if isinstance(record.get("vpn_profile"), str) else None
    return {"reach": reach, "vpn": vpn, "vpn_type": record.get("vpn_type")}


def flows(grant):
    """The directions data moves under GRANT (what the side "from" may do to "to"): ["to", "from"] subsets, meaning
    from-to (from's data to its peer) and to-from (the peer's data to from)."""
    out = []
    if grant.get("message") or grant.get("ask") or any(e["mode"] == "rw" for e in grant.get("files") or []):
        out.append("out")
    if grant.get("ask") or grant.get("files") or grant.get("watch"):
        out.append("in")
    return out


def egress_warnings(sides, grants, views):
    """Warnings for each direction in which data can flow from a more restricted session to a less restricted one."""
    pairs = set()
    for actor, peer in (("a", "b"), ("b", "a")):
        for direction in flows(grants[actor]):
            pairs.add((actor, peer) if direction == "out" else (peer, actor))
            if direction == "out" and "hint" in grants[actor].get("actions", []):
                pairs.add((actor, peer))
    warnings = []
    for source, target in sorted(pairs):
        src, dst = views.get(source), views.get(target)
        names = (shown(sides[source]["name"]), shown(sides[target]["name"]))
        if src is None or dst is None:
            unknown = names[0] if src is None else names[1]
            warnings.append(f"the network permissions of {unknown} could not be read: data can flow from "
                            f"{names[0]} to {names[1]}, whose permissions may differ")
            continue
        extra = sorted(dst["reach"] - src["reach"])
        vpn = src["vpn"] and dst["vpn"] != src["vpn"]
        if extra or vpn:
            what = []
            if extra:
                what.append("reaches what it cannot: " + ", ".join(shown(e, 80) for e in extra[:5]) +
                            (f" and {len(extra) - 5} more" if len(extra) > 5 else ""))
            if vpn:
                what.append(f"leaves without its {'Tor' if src.get('vpn_type') == 'tor' else 'VPN'} "
                            f"({shown(src['vpn'], 64)})")
            warnings.append(f"data can flow from {names[0]} (more restricted) to {names[1]}, which " +
                            " and ".join(what))
    return warnings


# --- attaching a side (as `mcp attach --live` does) -----------------------------------------------------------------

def relay_config(data, side, notes=None, record=None):
    """What the side's supervisor relay checks for the bridge: the run's rules for tainted runs for that name (when it
    has a kept start: its options and the project file as its start read it - RECORD, its run.json, else read from
    the side's directory - never the file as it is now) and the bridge's ruleset, which marks every tool that returns
    content of the peer untrusted (its result taints the run before the agent reads it). A kept start whose rules
    cannot be read is a ValueError: the side is not attached without them (never "no rules"); a change of its
    project file since its start is said in NOTES."""
    name = data[side]["server"]
    rules = []
    start = data[side].get("start")
    if start:
        if record is None and data[side].get("directory"):
            record = run_record(data[side]["directory"])
        if record is None:  # (a side without its run's directory: the run of that start that runs now)
            with contextlib.suppress(Exception):
                record = next((found for found in module("net").running().values()
                               if found.get("start") == start and found.get("kind") == "agent"), None)
        try:
            mcp, sessions = module("mcp"), module("starts").module("sessions")
            try:
                kept = sessions.load(start)
            except (OSError, ValueError):
                if record is None:
                    raise
                kept = None  # (its kept start is not readable here, its run is: what that run started with)
            a = mcp.start_arguments(kept, run=record) if kept is not None else mcp.run_arguments(record)
            rules = list(mcp.launcher().mcp_relay_config(a, name).get("rules") or [])
        except Exception as exc:  # noqa: BLE001 - said; the side is not attached without its run's rules
            raise ValueError(f"{shown(data[side]['name'])}: its rules for tainted runs could not be read for the "
                             f"bridge ({shown(exc, 300)}): the bridge is not attached without them") from None
        if getattr(a, "project_changed", None) and notes is not None:
            notes.append(f"{shown(data[side]['name'])}: {shown(a.project_changed, 400)}")
    rules.append({"name": f"sandbox-ai bridge {data['id']}", "version": 1,
                  "untrusted": [{"id": "bridge-peer-content", "server": name, "tool": list(CONTENT_TOOLS)}]})
    return {"server": name, "rules": rules}


def attach_side(data, side, notes):
    """Open the relay of the side's bridge-PEER in its running sandbox and write it into its agent's configuration."""
    mcp, net = module("mcp"), module("net")
    record = run_record(data[side]["directory"])
    if record is None:
        raise ValueError(f"{shown(data[side]['name'])} has ended")
    name = data[side]["server"]
    directory = bridge_dir(data["id"]) / side
    with mcp.run_lock(record):
        listed = net.ask(record["directory"], {"op": "mcp-list"})
        if not listed.get("live"):
            raise ValueError(f"{shown(data[side]['name'])} made no place for MCP servers attached while it runs: "
                             "restart it, then add the bridge")
        if name in (listed.get("servers") or []) and name != f"bridge-{data['id']}":
            # Another peer whose name cleans to the same MCP name (my.app and my-app: bridge-my-app), or a server of
            # that name: this bridge is named by its id, which no other has.
            name = data[side]["server"] = f"bridge-{data['id']}"
        if name in (listed.get("servers") or []):
            raise ValueError(f"{shown(data[side]['name'])} has an MCP server named {name} already")
        fd = os.open(directory, O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        tree = None
        try:
            info = os.fstat(fd)
            if info.st_uid != os.getuid():
                raise ValueError(f"{directory} is not yours: not handed to the sandbox")
            tree = mcp.socket_dir_handle(record, directory, (info.st_dev, info.st_ino))
            answer = net.ask(record["directory"], {"op": "mcp-open", "name": name,
                                                   "relay": relay_config(data, side, notes, record)}, fds=[tree])
        finally:
            os.close(fd)
            if tree is not None:
                os.close(tree)
        if not answer.get("opened"):
            raise ValueError(f"{shown(data[side]['name'])}: the bridge's relay was not opened")
        try:
            data[side]["agent_config"] = mcp.agent_config(record, name)
        except (OSError, ValueError) as exc:
            notes.append(f"{shown(data[side]['name'])}: the agent's configuration was not changed ({shown(exc, 200)})")
    data[side]["attached"] = True


def detach_side(data, side):
    """Close the side's relay and take bridge-PEER out of its agent's configuration; never raises. True if closed."""
    closed = False
    if is_remote(data[side]):
        return False  # (its own half closes it there)
    with contextlib.suppress(Exception):
        record = run_record(data[side]["directory"])
        if record is None or not data[side].get("attached"):
            return False
        mcp, net = module("mcp"), module("net")
        with mcp.run_lock(record):
            with contextlib.suppress(ValueError, OSError):
                closed = bool(net.ask(record["directory"], {"op": "mcp-close", "name": data[side]["server"]},
                                      timeout=10).get("closed"))
            with contextlib.suppress(OSError, ValueError):
                mcp.agent_config(record, data[side]["server"], add=False)
    return closed


def activity_event(side, summary, details=None):
    """An event of kind bridge in the side's activity log (Monitoring, sandbox-ai activity, the report); never
    raises."""
    with contextlib.suppress(Exception):
        log_dir = side.get("log_dir")
        if not isinstance(log_dir, str) or not log_dir:
            return
        activity = module("activity")
        record = activity.finalize(activity.raw("bridge", summary, activity.stamp(time.time()), details or {},
                                                source="sandbox-ai"),
                                   side["run"], side.get("name"), side.get("agent"),
                                   activity.Redactor(patterns=side.get("redact_activity") is True))
        activity.append(Path(log_dir) / activity.ACTIVITY_FILE, [record])


def both_events(data, summary, details=None):
    for side in SIDES:
        activity_event(data[side], summary, {"bridge": data["id"], **(details or {})})


def notify(title, text, alarm=False):
    with contextlib.suppress(Exception):
        module("approvals").desktop_notification(title, text, alarm=alarm)


# --- the human's commands -------------------------------------------------------------------------------------------

def live(data):
    """DATA's state as it is: an active or suspended bridge whose broker is gone is "ended", and so is one that
    still starts while neither its broker nor the `bridge add` that makes it runs (orphaned)."""
    return "ended" if orphaned(data) else data.get("state")


ORPHAN_START = 300  # seconds after which a starting bridge of a record without its add's process counts as given up


def orphaned(data):
    """DATA's record says the bridge lives, but nothing will close it any more: its broker is gone (killed, the
    machine restarted) and, while it starts, the `bridge add` that makes it too (killed before its broker ran)."""
    state = data.get("state") if isinstance(data, dict) else None
    if state not in LIVE_STATES or broker_alive(data):
        return False
    if state == "starting":
        adder = data.get("adder_pid")
        if isinstance(adder, int) and not isinstance(adder, bool):
            return not module("net").alive(adder, data.get("adder_start"))
        # (a record of a half on another host, or without its add's process: given up after a while)
        return (epoch(data.get("created")) or 0) + ORPHAN_START < time.time()
    return True


def reap(ident):
    """Close what a bridge left whose broker is gone without closing it (orphaned): its relays in both runs (those
    that still run: the same launcher) and its server in their agents' configurations - never a server of the same
    name that another living bridge uses there now - and its record ended. (data, [names of the sessions whose relay
    was closed]), or None when it is no such bridge."""
    reason = "its broker had ended without closing it (killed, or the machine restarted)"
    with bridge_lock(ident):
        data = load(ident)
        if not orphaned(data):
            return None
        starting = data.get("state") == "starting"
        data.update(state="ended", reason=reason, ended=now_text())
        save(data)
    taken = set()
    for other_ident in all_ids():
        with contextlib.suppress(ValueError):
            other_data = load(other_ident)
            if other_ident != ident and live(other_data) in LIVE_STATES:
                taken |= {(side_key(other_data[side]), other_data[side].get("server")) for side in SIDES}
    closed = []
    for side in SIDES:
        if is_remote(data[side]) or not run_alive(data[side]):
            continue
        # (an add killed while it attached may have renamed the server by the bridge's id, and not said so yet)
        for server in dict.fromkeys([data[side].get("server"), *([f"bridge-{ident}"] if starting else [])]):
            if not server or (side_key(data[side]), server) in taken:
                continue
            if detach_side({side: {**data[side], "server": server, "attached": True}}, side):
                closed.append(data[side]["name"])
    both_events(data, f"bridge {ident} ended: {reason}", {"event": "ended"})
    append_log(ident, {"event": "ended", "reason": reason})
    forget_exposure([data[side] for side in SIDES if not is_remote(data[side]) and not run_alive(data[side])])
    return data, closed


BROKER_LOG_LIMIT = 1 << 20  # bytes of broker.log (the broker's and an SSH process's stderr) before it is cut to a new one


def bound_log(path, limit=None):
    """The log PATH, which a process of this bridge holds open for appending (the broker's stderr, the SSH process of
    the other half's), kept below LIMIT bytes (BROKER_LOG_LIMIT): once it is larger, its whole text is copied to
    PATH.1 (the older part, replacing the one before) and PATH emptied in place - its writer goes on appending to the
    same file, which it cannot be told to open again. What it wrote between the copy and the emptying is lost (a
    diagnostic log). True when it was cut. Called by the broker's and the relay's loops, each second."""
    limit = BROKER_LOG_LIMIT if limit is None else limit
    path = Path(path)
    try:
        fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return False
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size <= limit:
            return False
        older = path.with_name(path.name + ".1")
        temporary = path.with_name(f".{path.name}.1.{os.getpid()}.tmp")
        out = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            offset = 0
            while offset < info.st_size:
                data = os.pread(fd, min(1 << 20, info.st_size - offset), offset)
                if not data:
                    break
                os.write(out, data)
                offset += len(data)
            os.fsync(out)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
        finally:
            os.close(out)
        os.replace(temporary, older)
        os.ftruncate(fd, 0)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def broker_alive(data):
    pid, start = data.get("broker_pid"), data.get("broker_start")
    if not isinstance(pid, int):
        return False
    return bool(module("net").alive(pid, start))


def spawn_broker(ident):
    log = os.open(bridge_dir(ident) / "broker.log", os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW |
                  os.O_CLOEXEC, 0o600)
    try:
        return subprocess.Popen([sys.executable, "-I", str(Path(__file__).resolve()), "--internal-broker", ident],
                                stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=str(bridge_dir(ident)),
                                start_new_session=True, close_fds=True)
    finally:
        os.close(log)


def side_key(side):
    """What tells two bridges' sides apart: the run; a side on another host by its host and the name it was given."""
    return f"{side['host']}:{side.get('start_name')}" if is_remote(side) else side.get("run")


def sees_tools(grants, side):
    """Whether SIDE gets a tool of the bridge besides info (Broker.tools): what it may do itself, or the inbox and
    answer for what its peer may send it. A watched side alone gets none: its agent need not see the server."""
    mine, theirs = grants[side], grants[other(side)]
    return bool(mine.get("message") or mine.get("ask") or mine.get("files") or mine.get("watch") or
                theirs.get("message") or theirs.get("ask") or "hint" in (theirs.get("actions") or []))


def setup_warnings(sides, grants):
    """What `add` warns about: the direction in which data can flow to a less restricted session, a workspace granted
    whole, an agent that does not see a server added while it runs."""
    views = {side: remote().network_of(sides[side]) if is_remote(sides[side]) else network_view(sides[side])
             for side in SIDES}
    warnings = egress_warnings(sides, grants, views)
    for actor, peer in (("a", "b"), ("b", "a")):
        if any(entry["path"] == "." for entry in grants[actor]["files"]):
            writes = any(e["path"] == "." and e["mode"] == "rw" for e in grants[actor]["files"])
            warnings.append(f"{shown(sides[actor]['name'])} may {'read and write' if writes else 'read'} all of "
                            f"{shown(sides[peer]['name'])}'s workspace (.env files and the like too; .git never)")
    for side in SIDES:
        # (None: a far side not asked yet; a side with no tool but info, such as the watched one, misses nothing)
        if sides[side].get("agent") not in ("claude", None) and sees_tools(grants, side):
            warnings.append(f"{shown(sides[side]['name'])} runs {shown(sides[side].get('agent'), 20)}, which reads its "
                            "MCP servers only when it starts: its relay is open now, but its agent does not see "
                            f"{shown(sides[side].get('server'), 40)} (a restart does not keep a bridge)")
    return warnings


def add(a_name, b_name, allow, both=False, until=None, ask="first", observer_actions=None, limits=(), out=print,
        spawn=None, wait=None, dry_run=False):
    """`sandbox-ai bridge add`: the bridge, attached to both sessions now. Returns its record. A or B may be HOST:NAME,
    a session on a host of `sandbox-ai hosts`: that host's half of the bridge is started there over SSH
    (bridge_remote.py) and attaches it there. DRY_RUN: every check and every warning as for the bridge, nothing made
    (state "planned", id None): what the app shows before asking (a session on another host is checked by its half
    only when the bridge is added: said in the notes)."""
    refuse_inside("add")
    if ask not in ASK_POLICIES:
        raise ValueError(f"--ask: {', '.join(ASK_POLICIES)}")
    places = {"a": remote().parse_name(a_name), "b": remote().parse_name(b_name)}  # (HOST or None, NAME)
    relay = all(place[0] for place in places.values())
    if relay and places["a"][0] == places["b"][0]:
        # Both on one other host: the bridge is made there, as a bridge of two of its own sessions (no hop through
        # this machine; it lasts while that host runs).
        return remote().delegate_add(places["a"][0], places["a"][1], places["b"][1], allow, both=both, until=until,
                                     ask=ask, observer_actions=observer_actions, limits=limits, out=out,
                                     dry_run=dry_run)
    # (two other hosts: each runs its half, this machine relays between them - bridge_remote.Relay)
    sides = {side: remote().remote_side(*place, relay=relay) if place[0] else find_side(place[1])
             for side, place in places.items()}
    if side_key(sides["a"]) == side_key(sides["b"]):
        raise ValueError("a bridge joins two different sessions")
    grants = {"a": parse_caps(allow, sides["b"].get("workspace")),
              "b": parse_caps(allow, sides["a"].get("workspace")) if both else empty_grant()}
    for actor, peer in (("a", "b"), ("b", "a")):
        grants[actor]["actions"] = parse_actions(observer_actions, grants[actor]["watch"]) \
            if grants[actor]["watch"] or actor == "a" else []
        # (a side on another host: its own half checks its workspace's mode there, before anything is attached)
        if any(entry["mode"] == "rw" for entry in grants[actor]["files"]) and not is_remote(sides[peer]) and \
                sides[peer]["workspace_mode"] != "rw":
            raise ValueError(f"files:rw: the workspace of {shown(sides[peer]['name'])} is "
                             f"{'read-only for it' if sides[peer]['workspace_mode'] == 'ro' else 'of unknown mode'}"
                             "; a bridge never writes where the session itself may not")
    limits = parse_limits(limits)
    until_at = parse_until(until) if until else None
    with add_lock() if not dry_run else contextlib.nullcontext():
        # (held from the look for another bridge of the two to this one's record: two adds at once make one)
        data = plan_bridge(sides, grants, ask, limits, until_at, both, dry_run, out)
    if dry_run:
        return data
    ident = data["id"]
    fars = [side for side in SIDES if is_remote(sides[side])]
    directory = bridge_dir(ident)
    process = None
    try:
        process = (spawn or spawn_broker)(ident)
        # (relayed: both halves are described, then opened, one step after the other)
        deadline = time.monotonic() + (wait or (remote().REMOTE_START_WAIT + (remote().OPEN_WAIT if relay else 0)
                                                if fars else START_WAIT))
        while True:
            ready = all((directory / side / "server.sock").exists() for side in SIDES if side not in fars)
            if fars:
                # The other host's half (or both, relayed) is up and attached there (the broker wrote what it said
                # of its side), or the broker said why not.
                current = load(ident)
                if current.get("state") not in ("starting", "active"):
                    raise ValueError(shown(current.get("reason") or current.get("state"), 600))
                ready = ready and all(current[far].get("ready") for far in fars)
                if ready:
                    for far in fars:
                        data[far] = current[far]
                    data["a"]["server"] = current["a"]["server"]
                    data["b"]["server"] = current["b"]["server"]
            if ready:
                break
            if time.monotonic() > deadline or (process is not None and getattr(process, "poll", lambda: None)()
                                               is not None):
                raise ValueError("the bridge's broker did not start" + (
                    f" or {' or '.join(shown(sides[far]['host']) for far in fars)} did not answer" if fars else "") +
                    f" (see {directory / 'broker.log'})")
            time.sleep(0.05)
        warnings = setup_warnings(data, grants)
        notes = [relay_note()] if relay else []
        for side in SIDES:
            if side not in fars:
                attach_side(data, side, notes)
        data["notes"], data["warnings"] = notes, warnings

        def activate(current):
            current.update({key: data[key] for key in SIDES if key not in fars})
            current.update(notes=data["notes"], warnings=data["warnings"])
            if current.get("state") == "starting":
                current["state"] = "active"
        data = change(ident, activate)
        if data["state"] != "active":
            raise ValueError(f"the bridge ended while it started ({shown(data.get('reason'), 200)})")
    except BaseException as exc:
        for side in SIDES:
            detach_side(data, side)
        reason = f"it could not be set up: {exc}"
        with contextlib.suppress(Exception):
            change(ident, lambda current: current.update(state="failed", reason=reason))
        stop_broker(load(ident) if (directory / "bridge.json").exists() else data)
        if process is not None and getattr(process, "poll", lambda: 0)() is None:
            process.terminate()  # one that has not recorded itself yet (it would end at its first look all the same)
        raise
    both_events(data, f"bridge {ident} {data['a']['name']} -> {data['b']['name']}: {grant_text(grants['a'])}"
                + (f"; back: {grant_text(grants['b'])}" if both else ""), {"event": "created"})
    append_log(ident, {"event": "created", "a": data["a"]["run"], "b": data["b"]["run"],
                       "grants": {side: grant_text(grants[side]) for side in SIDES}})
    out(f"bridge {ident}: {shown(data['a']['name'])} -> {shown(data['b']['name'])} ({grant_text(grants['a'])})" +
        (f", {shown(data['b']['name'])} -> {shown(data['a']['name'])} ({grant_text(grants['b'])})" if both else ""))
    out(f"  {shown(data['a']['name'])} sees it as MCP server {data['a']['server']}, {shown(data['b']['name'])} as "
        f"{data['b']['server']}; --ask {ask}; writes are asked every time"
        + (f"; until {data['until']}" if data["until"] else "; until either session ends"))
    for warning in warnings:
        out(f"  warning: {warning}")
    for note in data.get("notes") or []:
        out(f"  note: {note}")
    return data


def relay_note():
    return ("both sessions run on other hosts: each host runs its half of the bridge, and this machine passes their "
            "frames on over two SSH connections (the hosts never connect to each other); when this machine sleeps or "
            "loses a host, it re-establishes the bridge with the same grant once both sessions still run (sandbox-ai "
            "0.1.99 or later on both hosts; else it ends), and it ends when this machine shuts down")


@contextlib.contextmanager
def add_lock():
    """Held by one `bridge add` at a time while it looks for another bridge of its two sessions and writes its own
    record (the look and the record otherwise let two adds at once both make one)."""
    root = private_dir(state_root())
    fd = os.open(root / ".add.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def plan_bridge(sides, grants, ask, limits, until_at, both, dry_run, out):
    """add's part under add_lock: no other bridge of the two sessions lives (one whose broker is gone without closing
    it is closed first: its relays would hold the peer's server name), then the new bridge's record ("starting", with
    the add's own process, so that an add killed meanwhile leaves no bridge that seems to start for ever) - or, for
    DRY_RUN, what it would be."""
    for ident in all_ids():
        try:
            other = load(ident)
        except ValueError:
            continue
        if {side_key(other["a"]), side_key(other["b"])} != {side_key(sides["a"]), side_key(sides["b"])}:
            continue
        if orphaned(other) and not dry_run:
            with contextlib.suppress(Exception):
                reap(ident)
        elif live(other) in LIVE_STATES:
            # (another grant for the two: asked - No first, the bridge they have ends - and that one revoked here,
            # then this one added; dead-end r9 s5a: it named `bridge revoke ID`, then the add to type again)
            if dry_run or not module("fixes").choice_asked(
                    f"{shown(sides['a']['name'])} and {shown(sides['b']['name'])} are bridged already ({ident}): end "
                    "that bridge and add this one"):
                raise ValueError(f"{shown(sides['a']['name'])} and {shown(sides['b']['name'])} are bridged already "
                                 f"({ident}); to change what it allows: sandbox-ai bridge revoke {ident}, then add it "
                                 "anew")
            revoke(ident, out, reason="replaced by a new bridge of the two (sandbox-ai bridge add)")
    while True:
        ident = secrets.token_hex(4)
        if not bridge_dir(ident).exists():
            break
    sides["a"]["server"], sides["b"]["server"] = server_name(sides["b"], ident), server_name(sides["a"], ident)
    fars = [side for side in SIDES if is_remote(sides[side])]
    if dry_run:
        warnings = setup_warnings(sides, grants)
        notes = [f"{shown(sides[far]['name'])}: its host checks the session, its workspace and its network only when "
                 "the bridge is added (its half of the bridge, over SSH)" for far in fars]
        notes += [relay_note()] if len(fars) == len(SIDES) else []
        out(f"bridge (dry run, nothing made): {shown(sides['a']['name'])} -> {shown(sides['b']['name'])} "
            f"({grant_text(grants['a'])})" + (f", back: {grant_text(grants['b'])}" if both else ""))
        for warning in warnings:
            out(f"  warning: {warning}")
        for note in notes:
            out(f"  note: {note}")
        return {"id": None, "state": "planned", "dry_run": True, "a": sides["a"], "b": sides["b"], "grants": grants,
                "ask": ask, "limits": limits, "until": now_text(until_at) if until_at else None, "warnings": warnings,
                "notes": notes}
    data = {"id": ident, "created": now_text(), "state": "starting", "reason": None, "a": sides["a"], "b": sides["b"],
            **({"relay": True} if len(fars) == len(SIDES) else {}), "grants": grants, "ask": ask, "limits": limits,
            "until": now_text(until_at) if until_at else None,
            "warnings": [], "notes": [], "alerts": [], "calls": 0, "volume": {"day": None, "bytes": 0},
            "canary_baseline": {side: canary_count(sides[side]) for side in SIDES},
            "adder_pid": os.getpid(), "adder_start": module("net").process_start(os.getpid())}
    private_dir(state_root())  # (mkdir makes the folders above a new one with the umask's mode)
    directory = private_dir(bridge_dir(ident))
    for side in SIDES:
        private_dir(directory / side)
    private_dir(directory / "approvals")
    save(data)
    return data


def stop_broker(data):
    """End the bridge's broker process (its pid and start time checked); never raises."""
    with contextlib.suppress(Exception):
        if broker_alive(data):
            os.kill(data["broker_pid"], signal.SIGTERM)


def revoke(ident, out=print, reason="revoked by the human (sandbox-ai bridge revoke)"):
    refuse_inside("revoke")
    before = load(ident)
    reaped = reap(ident) if orphaned(before) else None
    if reaped:
        data, closed = reaped
        out(f"bridge {ident} had ended: its broker was gone without closing it; what it left is closed now"
            + (f" (relays closed in {', '.join(shown(n) for n in closed)})" if closed else ""))
        return data
    if before.get("state") in ("revoked", "ended", "failed") and not broker_alive(before):
        out(f"bridge {ident} has ended already ({shown(before.get('state'), 20)})")
        return before

    def apply(current):
        current.update(state="revoked", reason=reason, ended=now_text())
    data = change(ident, apply)
    stop_broker(data)
    closed = [data[side]["name"] for side in SIDES if detach_side(data, side)]
    both_events(data, f"bridge {ident} revoked", {"event": "revoked"})
    append_log(ident, {"event": "revoked"})
    out(f"bridge {ident} revoked: {shown(data['a']['name'])} and {shown(data['b']['name'])} no longer reach each other"
        + (f" (relays closed in {', '.join(shown(n) for n in closed)})" if closed else ""))
    return data


def resume(ident, out=print):
    """Lift a suspension once its cause (a kill switch, a canary alarm) is gone."""
    refuse_inside("resume")
    data = load(ident)
    if live(data) != "suspended":
        raise ValueError(f"bridge {ident} is {shown(live(data), 20)}, not suspended")
    for side in SIDES:
        if is_remote(data[side]):
            continue  # (its half there checks its own kill switch when it hears of the resume)
        cut = module("net").cut_state(data[side]["directory"])
        # (the kill switch is the human's: asked - No first - and lifted here, then the bridge goes on; dead-end
        # r9 s5a: it named `net cut NAME off` to type, then the resume again)
        if cut and module("fixes").choice_asked(f"the kill switch of {shown(data[side]['name'])} still holds "
                                                f"({shown(cut, 80)}): lift it and resume the bridge"):
            lifted = module("fixes").run_one(["sandbox-ai", "net", "cut", data[side]["name"], "off"], True)[0]
            cut = module("net").cut_state(data[side]["directory"]) if lifted == 0 else cut
        if cut:
            raise ValueError(f"the kill switch of {shown(data[side]['name'])} still holds ({cut}): lift it first "
                             f"(sandbox-ai net cut {shown(data[side]['name'])} off)")

    def apply(current):
        # The canary events seen so far are the human's to have looked at: only new ones suspend it again.
        current.update(state="active", reason=None, resumed=now_text(), resumes=int(current.get("resumes") or 0) + 1,
                       canary_baseline={side: canary_count(current[side]) for side in SIDES})
    data = change(ident, apply)
    both_events(data, f"bridge {ident} resumed by the human", {"event": "resumed"})
    append_log(ident, {"event": "resumed"})
    out(f"bridge {ident} active again")
    return data


def listing(include_all=False):
    rows = []
    for ident in all_ids():
        with contextlib.suppress(ValueError):
            data = load(ident)
            state = live(data)
            if include_all or state in LIVE_STATES:
                gone = orphaned(data)
                reason = "its broker is gone without closing it: sandbox-ai bridge revoke " + ident + \
                    " closes what it left" if gone else data.get("reason")
                rows.append({"id": ident, "state": state, "reason": reason, "orphaned": gone,
                             "created": data.get("created"),
                             "until": data.get("until"), "a": data["a"]["name"], "b": data["b"]["name"],
                             "a_run": data["a"]["run"], "b_run": data["b"]["run"],
                             "a_host": data["a"].get("host"), "b_host": data["b"].get("host"),
                             "remote_half": bool(data.get("remote_half")), "relay": bool(data.get("relay")),
                             "relayed_by": data.get("relayed_by"),
                             "a_to_b": grant_text(data["grants"]["a"]), "b_to_a": grant_text(data["grants"]["b"]),
                             "observer_actions": data["grants"]["a"].get("actions", []), "ask": data.get("ask"),
                             "calls": data.get("calls", 0), "warnings": len(data.get("warnings") or []),
                             # both sessions in Pentest Mode: its questions and limits pass unasked (the broker's mark)
                             "pentest": data.get("pentest") is True and state == "active",
                             # a relayed bridge whose link was lost (this machine slept): re-established meanwhile
                             "reconnecting": (data.get("link") or {}).get("state") == "reconnecting"
                             and state in LIVE_STATES, "reconnects": int(data.get("reconnects") or 0)})
    return rows


def recent_calls(ident, count=20):
    try:
        lines = (bridge_dir(ident) / "bridge.jsonl").read_bytes()[-(256 << 10):].splitlines()
    except OSError:
        return []
    found = []
    for line in lines[-count:]:
        with contextlib.suppress(ValueError):
            record = json.loads(line)
            if isinstance(record, dict):
                found.append(record)
    return found


def recent_result(call):
    """The RESULT cell of one record of the bridge's log in `bridge show`: a refusal's words; what Pentest Mode on
    both sides let pass, said as such ("allow (Pentest Mode: both sides)", "rate lifted (...)", "on (...)")."""
    if call.get("result"):
        return shown(call["result"], 120)
    if not call.get("by"):
        return "-"
    what = call.get("decision") or (f"{call['limit']} lifted" if call.get("limit") else
                                    ("on" if call.get("on") else "off") if "on" in call else "")
    return shown(f"{what} ({call['by']})".strip(), 120)


def show(ident, out=print, as_json=False):
    data = load(ident)
    document = {**{k: v for k, v in data.items() if k not in ("canary_baseline",)}, "state": live(data),
                "recent": recent_calls(ident)}
    if as_json:
        out(json.dumps(document, indent=2))
        return document
    t = module("textout")
    out(f"bridge {ident}: {t.state(live(data))}" + (f" ({shown(data.get('reason'), 300)})" if data.get("reason")
                                                   else ""))
    link = data.get("link") or {}
    if link.get("state") == "reconnecting" and live(data) in LIVE_STATES:
        out(f"  reconnecting since {shown(link.get('since'), 20)}: {shown(link.get('reason'), 200)} (both halves are "
            "started again with the same grant while both sessions run)")
    elif data.get("reconnects"):
        out(f"  re-established {int(data['reconnects'])} time(s) after its link was lost (last: "
            f"{shown(data.get('reconnected'), 20)})")
    if data.get("pentest") is True and live(data) == "active":
        out(f"  {PENTEST_BY}")
    out(f"  created {data.get('created')}; " + (f"until {data['until']}" if data.get("until")
                                                  else "until either session ends"))
    for actor, peer in (("a", "b"), ("b", "a")):
        grant = data["grants"][actor]
        out(f"  {shown(data[actor]['name'])} ({data[actor]['run']}) -> {shown(data[peer]['name'])}: "
            f"{grant_text(grant)}" + (f"; observer actions: {', '.join(grant.get('actions') or []) or 'none'}"
                                      if grant.get("watch") else "")
            + f"; sees MCP server {data[actor]['server']}")
    limits = data.get("limits") or {}
    out(f"  --ask {data.get('ask')}; limits: rate {limits.get('rate')}/min, size {limits.get('size')} B, ask timeout "
        f"{limits.get('ask-timeout')} s, daily {limits.get('daily')} B; calls {data.get('calls', 0)}, today "
        f"{(data.get('volume') or {}).get('bytes', 0)} B")
    for warning in data.get("warnings") or []:
        out(f"  warning: {warning}")
    alerts = (data.get("alerts") or [])[-10:]  # (the newest alerts and calls, each a table: cli tables 2026-12-30)
    if alerts:
        t.grid(["ALERT", "FROM", "SEVERITY", "TEXT"],
                [[shown(alert.get("time"), 20), shown(alert.get("from")), shown(alert.get("severity"), 10),
                  shown(alert.get("text"), ALERT_TEXT)] for alert in alerts], out=out)
    if document["recent"]:
        t.grid(["TIME", "SIDE", "TOOL", "RESULT"],
                [[shown(call.get("time"), 20), shown(call.get("side", "-"), 2),
                  shown(call.get("tool") or call.get("event"), 40), recent_result(call)]
                 for call in document["recent"]], out=out)
    return document


# --- the observer's terminal snapshot -------------------------------------------------------------------------------
#
# watch_terminal: the peer's agent window as plain text. It is made inside the peer's sandbox: its shell relay (the
# one `sandbox-ai shell` uses, started by the guard inside the agent's confinement) runs `tmux capture-pane -p`
# there; this host only reads frames from that relay's socket. A tmux client on the host talking to the agent's tmux
# server is never used (that server is the agent's: it could tell a client to run commands). What comes back is the
# peer's and hostile: at most TERMINAL_READ bytes are read, within TERMINAL_SECONDS, then cleaned (terminal_text).

ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]?"                    # CSI ... final
                  r"|\x1b\][^\x07\x1b\x9c]*(?:\x07|\x1b\\|\x9c)?"   # OSC ... BEL or ST
                  r"|\x1b[PX^_][^\x1b\x9c]*(?:\x1b\\|\x9c)?"         # DCS, SOS, PM, APC ... ST
                  r"|\x1b[ -/]*[0-~]?"                              # the other escapes (charsets, keypad, ...)
                  r"|\x9b[0-?]*[ -/]*[@-~]?"                        # C1 CSI
                  r"|[\x90\x98\x9d\x9e\x9f][^\x07\x1b\x9c]*(?:\x07|\x1b\\|\x9c)?")  # C1 DCS, SOS, OSC, PM, APC
CUT_NOTE = "... (the snapshot was cut: too large, or the peer's relay did not finish in time)"


def terminal_socket(side):
    """The shell relay's socket of SIDE's sandbox (in its session's tmux folder), or None: a side on another host (its
    half there makes the snapshot), or a run without one (a start in the foreground has no relay)."""
    start = side.get("start")
    if is_remote(side) or not isinstance(start, str):
        return None
    sessions = module("starts").module("sessions")
    try:
        directory = sessions.session_dir(start)
    except (ValueError, AttributeError):
        return None
    # (where the socket lies is the session's record's word, which only the host writes: sessions.relay_socket)
    path = sessions.relay_socket(directory, session_record(sessions, start), "shell")
    return path if os.path.lexists(path) else None


def session_record(sessions, start):
    """The record (session.json) of the start START, {} when it cannot be read."""
    try:
        return sessions.load(start)
    except (OSError, ValueError):
        return {}


def older_start(side):
    """SIDE is a start in tmux made by a sandbox-ai before 0.1.97: its attach relay is there, its shell relay is not
    (sessions.shell says the same to `sandbox-ai shell`)."""
    start = side.get("start")
    if is_remote(side) or not isinstance(start, str):
        return False
    sessions = module("starts").module("sessions")
    try:
        directory = sessions.session_dir(start) / "tmux"
    except (ValueError, AttributeError):
        return False
    if sessions.sealed_relays(session_record(sessions, start)):
        return False  # (a start of 0.1.117 or later: its relays lie in tmux/relay)
    return os.path.lexists(directory / "attach.sock") and not os.path.lexists(directory / "shell.sock")


def capture_argv(lines=0):
    """What the peer's relay runs: tmux's text of the agent window, with LINES of scrollback above it. -J: a line the
    terminal wrapped is one line again - a secret value printed there (env, echo $TOKEN) that ran past the window's
    edge came with a line break in it, which no exact value and no token shape matches: the observer got it in clear
    (review 0.2.80 f)."""
    return ["tmux", "capture-pane", "-p", "-J", "-t", "sandbox:agent", *(["-S", f"-{int(lines)}"] if lines else [])]


def terminal_snapshot(path, argv, limit=None, seconds=None):
    """(output bytes, exit status or None, cut) of ARGV run by the shell relay at PATH (runtime.relay_shell, on
    pipes): at most LIMIT bytes of its output, within SECONDS; CUT when there was more or the time ran out (the
    connection closed: the relay ends what it started). The relay is reached as `sandbox-ai shell` reaches it (no
    link followed, a socket of this user only); its error output is not kept. Refused when it cannot be reached."""
    runtime = module("runtime")
    limit, seconds = limit or TERMINAL_READ, seconds or TERMINAL_SECONDS
    deadline = time.monotonic() + seconds
    output, status, cut, buffer = bytearray(), None, False, b""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(seconds)
        try:
            runtime.connect_relay(client, str(path))
            client.sendall(runtime.attach_frame(b"c", json.dumps({"argv": argv, "tty": False}).encode()))
            client.sendall(runtime.attach_frame(b"e", b""))
        except OSError as exc:
            if exc.errno in (errno.ECONNREFUSED, errno.ENOENT):  # (its socket there, nobody listening; or gone)
                raise Refused("the peer's session is not running: its terminal is gone (it ended, or is ending or "
                              "starting); see: sandbox-ai list") from None
            raise Refused(f"the peer's terminal relay is not reachable ({shown(exc.strerror or exc, 120)})") from None
        try:
            while status is None and not cut:
                left = deadline - time.monotonic()
                if left <= 0:
                    cut = True
                    break
                client.settimeout(left)
                chunk = client.recv(65536)
                if not chunk:
                    break
                frames, buffer = runtime.frames_within(buffer + chunk, limit + 65536)
                for kind, payload in frames:
                    if kind == b"o":
                        output += payload[:limit - len(output)]
                        cut = cut or len(output) >= limit
                    elif kind == b"x" and len(payload) == 4:
                        status = int.from_bytes(payload, "big", signed=True)
        except (OSError, ValueError):  # the time ran out (a timeout is an OSError), or what came is no frame
            cut = True
    return bytes(output), status, cut


def terminal_line(text):
    """One line of a snapshot: escape and control sequences removed, any other character that is not printable
    shown as an escape (\\xNN, \\uNNNN), a tab as spaces, cut to TERMINAL_COLUMNS characters."""
    out, size = [], 0
    for char in ANSI.sub("", text):
        if size > TERMINAL_COLUMNS:
            break
        size += 1
        if char == "\t":
            out.append("    ")
        elif char.isprintable():
            out.append(char)
        else:
            code = ord(char)
            out.append(f"\\x{code:02x}" if code < 0x100 else f"\\u{code:04x}" if code < 0x10000 else
                       f"\\U{code:08x}")
    line = "".join(out).rstrip()
    return line if len(line) <= TERMINAL_COLUMNS else line[:TERMINAL_COLUMNS - 1] + "~"


def terminal_text(data, cut=False):
    """The text of a snapshot - DATA: bytes from the peer's relay, or the text the other host's half made (cleaned
    again here: nothing is taken on its word) - UTF-8 (what is not, replaced), each line cleaned (terminal_line),
    the trailing empty ones dropped, at most TERMINAL_LINES of them (the newest kept) and TERMINAL_BYTES in all, and
    a note when something was cut. Cleaning the result again changes nothing."""
    if isinstance(data, bytes):
        data = data.decode("utf-8", "replace")
    raw = data.replace("\r\n", "\n").split("\n")
    if raw and raw[-1] == CUT_NOTE:
        raw.pop()
        cut = True
    lines = [terminal_line(line) for line in raw]
    while lines and not lines[-1]:
        lines.pop()
    if len(lines) > TERMINAL_LINES:
        lines, cut = lines[-TERMINAL_LINES:], True
    total, kept = len(CUT_NOTE) + 1, []
    for line in reversed(lines):
        total += len(line.encode("utf-8", "replace")) + 1
        if total > TERMINAL_BYTES:
            cut = True
            break
        kept.append(line)
    kept.reverse()
    if cut:
        kept.append(CUT_NOTE)
    return "\n".join(kept) or "(the screen is empty)"


# --- the broker: files ----------------------------------------------------------------------------------------------

class Refused(Exception):
    """A call refused here: its message goes back to the agent."""


def canary_events(run):
    """The size of the run RUN's canary events (canary.py appends them on the host): it grows with each event."""
    if not RUN_NAME.fullmatch(str(run)):
        return 0
    try:
        return os.stat(module("canary").run_state(run).with_suffix(".events.jsonl")).st_size
    except (OSError, ValueError):
        return 0


def canary_count(side):
    """canary_events of SIDE's run; 0 for a side on another host (its half there watches its canaries)."""
    return 0 if is_remote(side) else canary_events(side["run"])


def canary_paths(run):
    """The host paths of the run's canary decoy files."""
    try:
        record = json.loads(module("canary").run_state(run).read_text())
    except (OSError, ValueError, RecursionError):
        return set()
    found = set()
    for entry in (record.get("canaries") if isinstance(record, dict) else None) or []:
        if isinstance(entry, dict) and isinstance(entry.get("host_path"), str):
            found.add(os.path.normpath(entry["host_path"]))
    return found


def open_folder(path):
    """A descriptor of the folder PATH (absolute), walked from / one component at a time without following a link:
    the peer's workspace may lie inside a folder another sandbox writes, which could turn the workspace's host path,
    or a folder above it, into a link to the host user's files (the workspace was resolved at its start, so its path
    holds no link of its own). OSError (ELOOP, ENOTDIR) for a link; ENOENT for a path that is not absolute."""
    path = str(path)
    if not path.startswith("/"):
        raise OSError(errno.ENOENT, "not an absolute path", path)
    fd = os.open("/", DIR_FLAGS)
    try:
        for part in [part for part in path.split("/") if part not in ("", ".")]:
            if part == "..":
                raise OSError(errno.ENOENT, "'..' in the workspace's path", path)
            child = os.open(part, DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def under(path, tree):
    return path == tree or path.startswith(tree.rstrip("/") + "/")


class Workspace:
    """The peer's main workspace on the host, reached only below the granted paths, never through a link: every
    component is opened from its parent's descriptor with O_NOFOLLOW."""

    def __init__(self, side, grants, canaries=()):
        self.side, self.root = side, os.path.normpath(str(side.get("workspace") or ""))
        self.grants = [(entry["path"].split("/") if entry["path"] != "." else [], entry["mode"]) for entry in grants]
        self.canaries = set(canaries)
        record = run_record(side["directory"]) or {}
        checks = record.get("workspace_checks") if isinstance(record.get("workspace_checks"), dict) else {}
        self.private = [os.path.normpath(item[0]) for key in ("private", "held") for item in checks.get(key) or []
                        if isinstance(item, list) and item and isinstance(item[0], str)]

    def parts(self, value, write=False):
        try:
            parts = path_parts(value, self.root)
        except ValueError as exc:
            raise Refused(str(exc)) from None
        if not any(parts[:len(prefix)] == prefix and (mode == "rw" or not write) for prefix, mode in self.grants):
            allowed = ", ".join(f"{'/'.join(p) or '.'} ({m})" for p, m in self.grants) or "nothing"
            raise Refused(f"{'/'.join(parts) or '.'} is not granted {'for writing ' if write else ''}on this bridge "
                          f"(granted: {allowed})")
        host = os.path.join(self.root, *parts)
        for tree in self.private:
            # A private folder of the run inside its workspace (one that holds the workspace is not this run's to
            # refuse: the launcher allowed the workspace there).
            if under(tree, self.root) and under(host, tree):
                raise Refused(f"{'/'.join(parts) or '.'} holds a private folder of the run: never reached")
        if host in self.canaries:
            raise CanaryTouched(host)
        return parts

    def open_root(self):
        try:
            return open_folder(self.root)
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                raise Refused("the peer's workspace is reached through a link now (one of its folders, or a folder "
                              "above it, was turned into a link after its start): links are never followed") from None
            raise Refused(f"the peer's workspace cannot be opened ({exc.strerror})") from None

    def open_dir(self, parts):
        """A descriptor of the folder PARTS (each component without following a link)."""
        fd = self.open_root()
        try:
            for part in parts:
                try:
                    child = os.open(part, DIR_FLAGS, dir_fd=fd)
                except OSError as exc:
                    if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                        raise Refused(f"{part}: not a folder (links are never followed)") from None
                    raise Refused(f"{part}: {exc.strerror}") from None
                os.close(fd)
                fd = child
            return fd
        except BaseException:
            os.close(fd)
            raise

    def stat_name(self, dirfd, name):
        try:
            return os.stat(name, dir_fd=dirfd, follow_symlinks=False)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise Refused(f"{name}: {exc.strerror}") from None

    def read_regular(self, dirfd, name, limit, offset=0):
        """(bytes, size) of the regular file NAME in DIRFD: never a link, a FIFO, a socket or a device."""
        flags = (O_PATH or os.O_RDONLY | os.O_NONBLOCK) | os.O_NOFOLLOW | os.O_CLOEXEC
        try:
            handle = os.open(name, flags, dir_fd=dirfd)
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise Refused(f"{name} is a link: never followed") from None
            raise Refused(f"{name}: {exc.strerror}") from None
        try:
            info = os.fstat(handle)
            if stat.S_ISLNK(info.st_mode):
                raise Refused(f"{name} is a link: never followed")
            if not stat.S_ISREG(info.st_mode):
                raise Refused(f"{name} is not a regular file")
            if O_PATH:
                fd = os.open(f"/proc/self/fd/{handle}", os.O_RDONLY | os.O_CLOEXEC | os.O_NOCTTY)
            else:
                fd = os.dup(handle)
            try:
                if offset:
                    os.lseek(fd, offset, os.SEEK_SET)
                chunks, left = [], limit
                while left > 0:
                    chunk = os.read(fd, min(left, 1 << 16))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    left -= len(chunk)
                return b"".join(chunks), info.st_size, info
            finally:
                os.close(fd)
        finally:
            os.close(handle)

    def listing(self, value):
        parts = self.parts(value)
        fd = self.open_dir(parts)
        try:
            rows = []
            with os.scandir(fd) as entries:
                for entry in entries:
                    if entry.name == ".git":
                        continue
                    if len(rows) >= LIST_LIMIT:
                        rows.append(f"... more than {LIST_LIMIT} entries")
                        break
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    kind = "d" if stat.S_ISDIR(info.st_mode) else "f" if stat.S_ISREG(info.st_mode) else \
                        "l" if stat.S_ISLNK(info.st_mode) else "?"
                    rows.append(f"{kind} {entry.name}{'/' if kind == 'd' else ''}" +
                                (f" {info.st_size}" if kind == "f" else " (link, not followed)" if kind == "l" else ""))
            return "/".join(parts) or ".", sorted(rows)
        finally:
            os.close(fd)

    def read(self, value, offset=0, limit=READ_LIMIT):
        parts = self.parts(value)
        if not parts:
            raise Refused("read_file reads a file; list_files lists a folder")
        fd = self.open_dir(parts[:-1])
        try:
            data, size, _ = self.read_regular(fd, parts[-1], limit, offset)
            return "/".join(parts), data, size
        finally:
            os.close(fd)

    def current(self, dirfd, name):
        """(content or None, info or None) of NAME before a write: None for a file that is not there."""
        info = self.stat_name(dirfd, name)
        if info is None:
            return None, None
        if stat.S_ISLNK(info.st_mode):
            raise Refused(f"{name} is a link: a bridge never writes through or over one")
        if not stat.S_ISREG(info.st_mode):
            raise Refused(f"{name} is not a regular file")
        data, size, info = self.read_regular(dirfd, name, DIFF_SOURCE_LIMIT + 1)
        return data, info

    def prepare_write(self, value):
        parts = self.parts(value, write=True)
        if not parts:
            raise Refused("write_file writes a file")
        fd = self.open_dir(parts[:-1])
        try:
            old, info = self.current(fd, parts[-1])
        finally:
            os.close(fd)
        return parts, old, info

    def write(self, parts, content, expected_digest):
        """Replace (or create) the file PARTS with CONTENT, if it is still what the human saw (EXPECTED_DIGEST, None:
        not there): a temporary file in the same folder descriptor, then renamed over it."""
        fd = self.open_dir(parts[:-1])
        name = parts[-1]
        try:
            old, info = self.current(fd, name)
            if digest(old) != expected_digest:
                raise Refused(f"{'/'.join(parts)} changed since you were asked about it; nothing written (call again)")
            mode = (info.st_mode & 0o777) if info is not None else 0o644
            temporary = f".{name[:100]}.bridge-{secrets.token_hex(6)}.tmp"
            # A file without a name while it is written (Linux: O_TMPFILE), named only once complete: a broker
            # killed halfway leaves nothing in the peer's workspace. Elsewhere (macOS, a file system without it):
            # the named temporary file from the start.
            out, named = None, False
            if getattr(os, "O_TMPFILE", 0) and Path("/proc/self/fd").is_dir():
                with contextlib.suppress(OSError):
                    out = os.open(".", os.O_WRONLY | os.O_TMPFILE | os.O_CLOEXEC, mode, dir_fd=fd)
            if out is None:
                out, named = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                                     mode, dir_fd=fd), True
            try:
                view = memoryview(content)
                while view:
                    view = view[os.write(out, view):]
                os.fsync(out)
                os.fchmod(out, mode)
                if not named:
                    os.link(f"/proc/self/fd/{out}", temporary, dst_dir_fd=fd, follow_symlinks=True)
                    named = True
            except BaseException:
                os.close(out)
                if named:
                    with contextlib.suppress(OSError):
                        os.unlink(temporary, dir_fd=fd)
                raise
            os.close(out)
            try:
                os.rename(temporary, name, src_dir_fd=fd, dst_dir_fd=fd)
            except OSError as exc:
                with contextlib.suppress(OSError):
                    os.unlink(temporary, dir_fd=fd)
                raise Refused(f"{'/'.join(parts)}: {exc.strerror}") from None
        finally:
            os.close(fd)


class CanaryTouched(Exception):
    """A tool reached a canary decoy file of a run."""


def digest(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def text_of(data):
    """DATA as text if it is UTF-8 without NUL, else None."""
    if b"\0" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def write_diff(path, old, new):
    """What the human reads about a write: a unified diff, or sizes and digests for binary content."""
    old_text = "" if old is None else text_of(old) if len(old) <= DIFF_SOURCE_LIMIT else None
    new_text = text_of(new)
    if old_text is None or new_text is None:
        return (f"{path}: binary content or a file too large for a diff\n"
                f"  now:   {'not there' if old is None else f'{len(old)} bytes, sha256 {digest(old)}'}\n"
                f"  after: {len(new)} bytes, sha256 {digest(new)}")
    lines = list(difflib.unified_diff(old_text.splitlines(keepends=True), new_text.splitlines(keepends=True),
                                      fromfile="/dev/null" if old is None else f"a/{path}", tofile=f"b/{path}"))
    text = "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n" for line in lines)
    return text or f"{path}: unchanged ({len(new)} bytes)"


def diff_floor(old_text, new_text):
    """Bytes a unified diff of OLD_TEXT and NEW_TEXT holds at least: every line of one that the other lacks (counted
    as often as it is there) is a line of the diff. Linear, unlike the diff itself."""
    old_lines = collections.Counter(old_text.splitlines(keepends=True))
    new_lines = collections.Counter(new_text.splitlines(keepends=True))
    return sum(len(line) * count for line, count in ((old_lines - new_lines) + (new_lines - old_lines)).items())


def bounded_diff(path, old, new, seconds=None):
    """write_diff(PATH, OLD, NEW) with its cost bounded: difflib takes time quadratic in the lines for some contents
    (minutes of CPU for a write of 256 KiB). A diff that cannot fit into a question (QUESTION_DETAILS) is refused at
    once where that shows in linear time (the sizes, the lines one side lacks); any other is made by a process of its
    own, ended after DIFF_SECONDS. Refused for what cannot be shown."""
    old_text = "" if old is None else text_of(old) if len(old) <= DIFF_SOURCE_LIMIT else None
    new_text = text_of(new)
    if old_text is None or new_text is None:
        return write_diff(path, old, new)  # sizes and digests: no diff is made
    too_large = f"the diff of this write is more than the {QUESTION_DETAILS} bytes a question shows the human " \
                "whole; nothing is asked or done (a bridge moves only what the human can see in full: make it smaller)"
    if abs(len(old or b"") - len(new)) > QUESTION_DETAILS or diff_floor(old_text, new_text) > QUESTION_DETAILS:
        raise Refused(too_large)
    request = json.dumps({"path": path, "old": None if old is None else base64.b64encode(old).decode(),
                          "new": base64.b64encode(new).decode()})
    try:
        done = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "--internal-diff"],
                              input=request.encode(), capture_output=True, timeout=DIFF_SECONDS if seconds is None
                              else seconds, check=False, close_fds=True)
    except subprocess.TimeoutExpired:
        raise Refused(f"the diff of this write took more than {DIFF_SECONDS:g} s to make; nothing is asked or done "
                      "(make the change smaller)") from None
    if done.returncode != 0:
        raise Refused("the diff of this write could not be made; nothing is asked or done")
    return done.stdout.decode("utf-8", "surrogateescape")


def diff_main():
    """`bridge.py --internal-diff`: write_diff of the JSON request on stdin, on stdout (bounded_diff's process)."""
    request = json.loads(sys.stdin.buffer.read())
    old = None if request["old"] is None else base64.b64decode(request["old"])
    sys.stdout.buffer.write(write_diff(request["path"], old, base64.b64decode(request["new"])).encode(
        "utf-8", "surrogateescape"))
    return 0


# --- the broker: exposure (hops and loops) --------------------------------------------------------------------------

@contextlib.contextmanager
def exposure_lock():
    directory = private_dir(state_root() / "exposure")
    fd = os.open(directory / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield directory
    finally:
        os.close(fd)


def read_exposure(directory, side):
    """{origin run: {"hops", "bridges"}} of SIDE's run: what content entered it through bridges (its own launcher's
    record only: a later run of the same session starts empty)."""
    if not RUN_NAME.fullmatch(str(side["run"])):
        return {}
    try:
        record = json.loads((directory / f"{side['run']}.json").read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(record, dict) or record.get("pid") != side.get("pid") or \
            record.get("pid_start") != side.get("pid_start") or not isinstance(record.get("origins"), dict):
        return {}
    return record["origins"]


def forget_exposure(sides):
    """The exposure records of runs that have ended (their content went with them); never raises."""
    with contextlib.suppress(OSError):
        with exposure_lock() as directory:
            for side in sides:
                if not is_remote(side) and RUN_NAME.fullmatch(str(side.get("run"))) and \
                        read_exposure(directory, side):
                    with contextlib.suppress(FileNotFoundError):
                        (directory / f"{side['run']}.json").unlink()


def origin_key(side):
    """How SIDE's run is named among the origins of an exposure: its run id; a run of another host as
    HOST-ID:RUN (HOST-ID: that host's bridge identity, bridge_remote.host_id)."""
    return f"{side['host_id']}:{side['run']}" if is_remote(side) else side["run"]


def transfer(ident, source, target, apply=True, carried=None):
    """Check (and with APPLY record) that content may move from SOURCE's run into TARGET's over bridge IDENT: no origin
    new to TARGET may have passed more than MAX_HOPS bridges, and no content of TARGET may come back to it over
    another bridge than the one it left by (a loop). Refused names why. Across hosts each host checks what enters its
    own side: a TARGET on another host is checked there (nothing here); a SOURCE on another host brings its exposure
    along (CARRIED, else the call from there that this thread serves: INCOMING)."""
    if is_remote(target):
        return
    with exposure_lock() as directory:
        if is_remote(source):
            origins = carried if carried is not None else getattr(INCOMING, "exposure", None) or {}
        else:
            origins = read_exposure(directory, source)
        known = read_exposure(directory, target)
        carried = {origin_key(source): {"hops": 0, "bridges": []}, **{run: entry for run, entry in origins.items()
                                                                       if isinstance(entry, dict)}}
        for run, entry in carried.items():
            bridges = set(entry.get("bridges") or [])
            hops = int(entry.get("hops") or 0) + 1
            if run == target["run"]:
                if bridges - {ident}:
                    raise Refused(f"content of {shown(target['name'])} reached {shown(source['name'])} through another "
                                  f"bridge ({', '.join(sorted(bridges - {ident}))}); sending it back over this one "
                                  "would close a loop (sandbox-ai's loop guard; it holds while these runs last)")
                continue
            if run not in known and hops > MAX_HOPS:
                raise Refused(f"content of another session would pass {hops} bridges this way (at most {MAX_HOPS}: "
                              f"{shown(source['name'])} received it through a bridge); bridges are not transitive")
        if not apply:
            return
        merged = dict(known)
        for run, entry in carried.items():
            if run == target["run"]:
                continue
            hops = int(entry.get("hops") or 0) + 1
            before = merged.get(run) if isinstance(merged.get(run), dict) else None
            merged[run] = {"hops": min(hops, int(before["hops"])) if before else hops,
                           "bridges": sorted(set((before or {}).get("bridges") or []) |
                                             set(entry.get("bridges") or []) | {ident})}
        if RUN_NAME.fullmatch(str(target["run"])):
            write_private(directory / f"{target['run']}.json", {"pid": target.get("pid"),
                                                                "pid_start": target.get("pid_start"),
                                                                "origins": merged})
