# Part 1 of 2 of sandbox/activity.py: not a module. activity.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of activity.py.


HERE = Path(__file__).resolve().parent
ACTIVITY_FILE = "activity.jsonl"
SCHEMA = 1
KINDS = ("prompt", "reply", "tool", "command", "file", "network", "approval", "mcp", "session", "tokens", "bridge",
         "resources", "limits")
ACTIVITY_LIMIT = 256 << 20   # activity.jsonl per log directory; then its older part goes to activity.jsonl.TIME
TEXT_LIMIT = 2000            # characters of a prompt, a reply or a command kept
VALUE_LIMIT = 500            # characters of any other text in the details
SUMMARY_LIMIT = 240
RECORD_LIMIT = 64 << 10      # one record, as JSON
READ_LIMIT = 16 << 20        # bytes read from one transcript per poll (a longer line is skipped)
POLL_BUDGET = 64 << 20       # bytes read per poll in all
JSON_FILE_LIMIT = 4 << 20    # one JSON file of OpenCode's storage
QUESTION_FILE_LIMIT = 1 << 20  # one question file of the run (approvals.QUESTION_FILE_LIMIT: its arguments in full)
FILES_LIMIT = 5000           # files looked at per source and poll
DEPTH_LIMIT = 6
INTERVAL = 2.0               # seconds between two polls while the sandbox runs
FINAL_SECONDS = 20           # the last read after the run, at most
RUNNING_AFTER = 5.0          # a tool call still open after this many seconds is shown as running
REPEAT_WINDOW = 60.0         # repeated network events are counted and shown at most once a minute
REPEAT_TARGETS = 4096        # destinations whose repeats are counted at a time (Connections: the quietest go first)
GROUP_FILES = 5              # more file events than this in one folder and poll become one record

DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC

_modules = {}
_modules_lock = threading.Lock()


def module(name):
    """sandbox-ai's module NAME (runtime, textout, approvals, agent_sandbox, net, sessions), loaded by path
    like the other commands do."""
    with _modules_lock:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_activity", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


# -- time --

ISO = re.compile(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d):(\d\d)(?:[.,](\d{1,9}))?\s*(Z|z|[+-]\d\d:?\d\d)?$")


def epoch(value):
    """Seconds since the epoch of VALUE (ISO 8601 text, or a number of seconds or milliseconds), or None."""
    import calendar
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if not math.isfinite(value) or value <= 0:
            return None
        return value / 1000 if value > 1e11 else float(value)
    if not isinstance(value, str):
        return None
    match = ISO.match(value.strip()[:64])
    if not match:
        return None
    try:
        seconds = calendar.timegm(tuple(int(part) for part in match.groups()[:6]) + (0, 0, 0))
    except (ValueError, OverflowError):
        return None
    zone = match.group(8)
    if zone and zone not in "Zz":
        digits = zone[1:].replace(":", "")
        seconds -= (1 if zone[0] == "+" else -1) * (int(digits[:2]) * 3600 + int(digits[2:]) * 60)
    return seconds + (float("0." + match.group(7)) if match.group(7) else 0.0)


def stamp(seconds):
    """'YYYY-MM-DDTHH:MM:SS.mmmZ' (UTC) of SECONDS since the epoch."""
    seconds = min(max(float(seconds), 0.0), 253402300799.0)
    whole = int(seconds)
    millis = min(999, int(round((seconds - whole) * 1000)))
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(whole)) + f".{millis:03d}Z"


def when(value, fallback=None):
    """The record time of VALUE (see epoch), else FALLBACK, else now."""
    seconds = epoch(value)
    if seconds is None:
        seconds = fallback if fallback is not None else time.time()
    return stamp(seconds)


def since_value(text, now=None):
    """Seconds since the epoch for --since: an ISO time, HH:MM (today, local time), or an age such as
    30s, 10m, 2h, 3d."""
    now = time.time() if now is None else now
    text = text.strip()
    match = re.fullmatch(r"(\d+)\s*([smhd])", text)
    if match:
        return now - int(match.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[match.group(2)]
    match = re.fullmatch(r"(\d{1,2}):(\d\d)(?::(\d\d))?", text)
    if match:
        today = time.localtime(now)
        return time.mktime((today.tm_year, today.tm_mon, today.tm_mday, int(match.group(1)), int(match.group(2)),
                            int(match.group(3) or 0), 0, 0, -1))
    if re.fullmatch(r"\d{4}-\d\d-\d\d", text):
        return time.mktime(time.strptime(text, "%Y-%m-%d"))
    seconds = epoch(text if re.search(r"(Z|z|[+-]\d\d:?\d\d)$", text) else None)
    if seconds is None and ISO.match(text):  # without a zone: local time
        try:
            seconds = time.mktime(time.strptime(text.replace("T", " ")[:19], "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            seconds = None
    if seconds is None:
        raise ValueError(f"--since: not a time: {text!r} (examples: 10m, 2h, 14:30, 2026-11-04, "
                         "2026-11-04T14:30:00Z)")
    return seconds


# -- text --

def text_of(value):
    """VALUE as str with what UTF-8 cannot hold (lone surrogates) replaced."""
    text = value if isinstance(value, str) else str(value)
    return text.encode("utf-8", "replace").decode("utf-8")


def cut(text, limit):
    text = text_of(text)
    return text if len(text) <= limit else text[:limit] + "…"


def one_line(text, limit=SUMMARY_LIMIT):
    return cut(" ".join(text_of(text).split()), limit)


# Beyond the connection log's patterns (runtime.SECRET_TEXT): variables assigned in a command, header lines,
# private keys.
EXTRA_SECRETS = [
    (re.compile(r"\b([A-Za-z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|APIKEY|ACCESS_?KEY|PRIVATE_?KEY"
                r"|CREDENTIALS?)[A-Za-z0-9_]*\s*=\s*)(\"[^\"]*\"|'[^']*'|[^\s\"';&|)]+)", re.I), r"\1[redacted]"),
    (re.compile(r"((?:x-api-key|api-key|x-auth-token|private-token|authorization|proxy-authorization|cookie)"
                r"\s*:\s*)(?:(?:Bearer|Basic|token)\s+)?[^\s\"',;]+", re.I), r"\1[redacted]"),
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)", re.S),
     "[redacted private key]"),
]
SECRET_NAME = re.compile(r"token|secret|passw|api_?key|apikey|auth|credential|private|cookie|session_?key", re.I)
SECRET_KEY = re.compile(r"^(?:.*(?:token|secret|password|passwd|api_?key|apikey|authorization|credential"
                        r"|cookie|private_?key).*)$", re.I)


LIVE_SECRETS_FILE = "secret-env.json"  # = secret_env_live.RECORD_FILE
# The start's secret values (its secret variables, the canary tokens, the keys the proxy adds) for an agent that watches
# this run through a bridge (watch_activity, watch_llm): in the run's own directory (0600, on the host, never in the
# sandbox), so that what an agent is told is masked whatever redact_activity says (user 2026-12-13).
OBSERVER_SECRETS_FILE = "observer-secrets.json"


def forms_of(values):
    """VALUES (strings of 6 characters or more) and every form a record may carry them in - URL-encoded, JSON-escaped, hex,
    base64 at each offset, a Basic login among them (canary.forms: the forms the connection log's secret guard masks) -
    longest first: a secret is masked in the timeline as it is in the connection log (with redact_activity on)."""
    found = set()
    for value in values:
        if isinstance(value, str) and len(value) >= 6:
            found.add(value)
            found.update(module("canary").forms(value))
    return sorted(found, key=lambda text: (-len(text), text))


class Redactor:
    """Text without the secrets we know of: the exact VALUES (--env, --secret-env), the token formats and
    credential patterns of the connection log, and EXTRA_SECRETS. LIVE: the run's record of the secrets given as
    variables while it runs (secret_env_live.RECORD_FILE, in its directory: yours), read again by refresh() when it
    changed - the Collector refreshes before every batch it writes, after it read the batch's events, so a value the
    agent could have had in them is known by then; LEARN(value): told of each value learnt so (launcher.log's
    redaction list). A value once known stays. PATTERNS False (the setting redact_activity off, the default of a
    start's timeline): nothing is masked - no pattern, no key name (clean), no value of the run's secrets or its canary
    tokens (the values are still learnt: LEARN tells the launcher's own log, which always masks them)."""

    def __init__(self, values=(), live=None, learn=None, patterns=True):
        self.patterns = patterns
        self.values = forms_of(values)
        self.live, self.learn, self.stamp = (os.fspath(live) if live else None), learn, None

    def refresh(self):
        if self.live is None:
            return
        try:
            info = os.stat(self.live)
        except OSError:
            return
        stamp = (info.st_ino, info.st_mtime_ns, info.st_size)
        if stamp == self.stamp:
            return
        try:
            with open(self.live, encoding="utf-8") as stream:
                document = json.loads(stream.read(1 << 22))
        except (OSError, ValueError, RecursionError):
            return  # (read again at the next batch: the stamp is not taken)
        self.stamp = stamp
        found = [entry.get("value") for entry in (document.get("given") if isinstance(document, dict) else None) or []
                 if isinstance(entry, dict)]
        new = [v for v in found if isinstance(v, str) and len(v) >= 6 and v not in self.values]
        if new:
            self.values = sorted(set(self.values) | set(forms_of(new)), key=len, reverse=True)
            for value in new:
                if self.learn is not None:
                    with contextlib.suppress(Exception):
                        self.learn(value)

    def __call__(self, text, limit=VALUE_LIMIT):
        # Cut with a margin first (bounded work), redact, then cut: a secret across the cut is still found.
        text = text_of(text)
        if len(text) > limit + 1000:
            text = text[:limit + 1000]
        if not self.patterns:  # (the setting redact_activity off: a record masks nothing, no value either)
            return cut(text, limit)
        for value in self.values:
            if value in text:
                text = text.replace(value, "[redacted]")
        if self.patterns:
            for pattern, replacement in EXTRA_SECRETS:
                text = pattern.sub(replacement, text)
            text = module("runtime").redact_text(text)
        return cut(text, limit)


LONG_KEYS = {"text", "command", "arguments", "patch", "query", "url", "description", "prompt", "error"}


def clean(value, redact, limit=VALUE_LIMIT, budget=None, depth=0):
    """VALUE for the details of a record: strings redacted and cut, at most 150 items in all, 6 levels;
    values under names of secrets are left out, environments keep only their variable names."""
    budget = budget if budget is not None else [150]
    if budget[0] <= 0:
        return "…"
    budget[0] -= 1
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value if abs(value) < 1 << 63 else str(value)[:40]
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        return redact(value, limit)
    if depth >= 6:
        return "…"
    if isinstance(value, dict):
        result = {}
        for key, item in list(value.items())[:60]:
            key = cut(key, 80)
            if key.lower() in ("env", "environment", "envs") and isinstance(item, dict):
                result[key] = sorted(cut(name, 80) for name in list(item)[:60])  # names only, never values
            elif getattr(redact, "patterns", True) and SECRET_KEY.match(key) \
                    and not isinstance(item, (bool, int, float)) and item is not None:
                result[key] = "[redacted]"
            else:
                result[key] = clean(item, redact, TEXT_LIMIT if key in LONG_KEYS else limit, budget, depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [clean(item, redact, limit, budget, depth + 1) for item in list(value)[:60]]
    return redact(str(value), limit)


# -- records --

def raw(kind, summary, time=None, details=None, key=None, agent=None, source=None, conversation=None,
        subagent=None, update=False):
    """An event as a parser reports it; finalize() makes it a record of the timeline."""
    return {"kind": kind, "summary": summary, "time": time, "details": details or {}, "key": key, "agent": agent,
            "source": source, "conversation": conversation, "subagent": subagent, "update": update}


def finalize(event, run, session, agent, redact, counter=None):
    """The activity.jsonl record of EVENT (see raw()): the common fields, everything the agent chose
    redacted and bounded, an id (equal for a later record that replaces an earlier one: "update")."""
    details = clean(event.get("details") or {}, redact)
    source = event.get("source") or "sandbox-ai"
    key = event.get("key")
    if key is None:
        key = f"#{next(counter) if counter is not None else time.monotonic_ns()}"
    record = {"v": SCHEMA, "time": event.get("time") or stamp(time.time()), "run": run, "session": session,
              "agent": event.get("agent") or agent, "kind": event["kind"],
              "summary": one_line(redact(event.get("summary") or "", SUMMARY_LIMIT + 200)),
              "details": details, "source": source,
              "id": hashlib.sha256(f"{run}\0{source}\0{key}".encode("utf-8", "replace")).hexdigest()[:16]}
    for name in ("conversation", "subagent"):
        if event.get(name):
            record[name] = cut(event[name], 120)
    if event.get("update"):
        record["update"] = True
    if len(json.dumps(record, ensure_ascii=False)) > RECORD_LIMIT:
        record["details"] = {"note": "details left out: too large"}
    return record


def counter():
    number = 0
    while True:
        number += 1
        yield number


def append(path, records, limit=ACTIVITY_LIMIT):
    """Append RECORDS to the activity log PATH (never through a link). A log that holds LIMIT bytes is renamed to
    PATH.TIME first - the timeline goes on in a new one, what every reader reads; sandbox-ai gc compresses the older
    part (it stopped there before: a run of days had no timeline after its first 256 MiB). True when written."""
    if not records:
        return True
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records).encode("utf-8", "replace")
    path = Path(path)
    for _ in range(2):
        fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise OSError(f"{path} is not a regular file")
            if info.st_size + len(data) <= limit or not info.st_size:
                # a line cut by a writer that was killed mid-record is ended first: else this batch's first record
                # joined it, and both were lost to every reader
                cut = info.st_size and os.pread(fd, 1, info.st_size - 1) not in (b"\n", b"")
                os.write(fd, b"\n" + data if cut else data)
                return True
        finally:
            os.close(fd)
        older = path.with_name(f"{path.name}.{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}")
        if older.exists() or older.with_name(older.name + ".gz").exists():
            return False  # rotated within this second already (another run): this batch is not kept
        with contextlib.suppress(FileNotFoundError):
            current = os.stat(path, follow_symlinks=False)
            if current.st_ino == info.st_ino:  # (not one another writer made meanwhile)
                try:  # never over a part of that second (a rename replaces; the look above is another step)
                    os.link(path, older, follow_symlinks=False)
                except FileExistsError:
                    return False
                except (OSError, NotImplementedError):
                    os.rename(path, older)  # (a file system without links)
                else:
                    os.unlink(path)
    return False


# -- reading what the agent wrote, safely --

def open_dir(base, parts=()):
    """A descriptor of the directory BASE/PARTS; no part may be a symbolic link."""
    fd = os.open(base, DIR_FLAGS)
    for part in parts:
        if part in ("", ".", "..") or "/" in part:
            os.close(fd)
            raise OSError(f"bad path part {part!r}")
        try:
            new = os.open(part, DIR_FLAGS, dir_fd=fd)
        finally:
            os.close(fd)
        fd = new
    return fd


def open_file(base, relative):
    """(descriptor, stat) of the regular file BASE/RELATIVE, opened without following any link."""
    parts = relative.split("/")
    directory = open_dir(base, parts[:-1])
    try:
        fd = os.open(parts[-1], FILE_FLAGS, dir_fd=directory)
    finally:
        os.close(directory)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise OSError(f"{relative} is not a regular file")
        os.set_blocking(fd, True)
        return fd, info
    except BaseException:
        os.close(fd)
        raise


def read_at(fd, offset, size):
    chunks, left = [], size
    os.lseek(fd, offset, os.SEEK_SET)
    while left > 0:
        chunk = os.read(fd, min(left, 1 << 20))
        if not chunk:
            break
        chunks.append(chunk)
        left -= len(chunk)
    return b"".join(chunks)


def read_small(base, relative, limit=JSON_FILE_LIMIT):
    """The bytes of the regular file BASE/RELATIVE if it has at most LIMIT bytes, else None."""
    try:
        fd, info = open_file(base, relative)
    except OSError:
        return None
    try:
        return read_at(fd, 0, info.st_size) if info.st_size <= limit else None
    except OSError:
        return None
    finally:
        os.close(fd)


def json_object(data):
    """DATA (bytes or text) parsed as a JSON object, or None (anything else, damaged, too deeply nested)."""
    try:
        value = json.loads(data)
    except (ValueError, RecursionError, UnicodeDecodeError, TypeError):
        return None
    return value if isinstance(value, dict) else None


def regular_files(base, parts, accept, descend=lambda relative: True, depth=DEPTH_LIMIT, limit=FILES_LIMIT):
    """{relative path: stat} of the regular files under BASE/PARTS that ACCEPT(relative path) wants;
    DESCEND(relative path) picks the directories to enter. Links are never followed; at most LIMIT files,
    DEPTH levels and 20000 entries per directory."""
    found = {}
    try:
        top = open_dir(base, parts)
    except OSError:
        return found

    def walk(fd, prefix, level):
        try:
            with os.scandir(fd) as entries:
                listed = []
                for entry in entries:
                    listed.append(entry)
                    if len(listed) >= 20000:
                        break
        except OSError:
            return
        for entry in sorted(listed, key=lambda e: e.name):
            if len(found) >= limit:
                return
            relative = prefix + entry.name
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if level < depth and descend(relative):
                        try:
                            sub = os.open(entry.name, DIR_FLAGS, dir_fd=fd)
                        except OSError:
                            continue
                        try:
                            walk(sub, relative + "/", level + 1)
                        finally:
                            os.close(sub)
                elif entry.is_file(follow_symlinks=False) and accept(relative):
                    found[relative] = entry.stat(follow_symlinks=False)
            except OSError:
                continue

    try:
        walk(top, "", 1)
    finally:
        os.close(top)
    return found


class Follow:
    """The read position in one append-only file (a transcript or a log) and its parser."""

    def __init__(self, inode=None, offset=0, parser=None):
        self.inode, self.offset, self.parser, self.skipping = inode, offset, parser, False


def new_lines(base, relative, follow, budget, final=False):
    """[(offset, line)]: the complete lines BASE/RELATIVE got since FOLLOW.offset (up to READ_LIMIT bytes
    read, nothing without BUDGET left; the rest waits for the next read); FOLLOW moves on. A replaced or truncated file is read from its
    start, a line longer than READ_LIMIT is skipped. FINAL: a last line without its newline counts too."""
    fd, info = open_file(base, relative)
    try:
        if follow.inode != info.st_ino or info.st_size < follow.offset:
            follow.inode, follow.offset, follow.skipping = info.st_ino, 0, False
            if follow.parser is not None:
                follow.parser.restart()
        if info.st_size <= follow.offset:
            return []
        start = follow.offset
        # BUDGET only says whether to read: one read is up to READ_LIMIT, so a long line always fits.
        data = read_at(fd, start, min(READ_LIMIT, info.st_size - start)) if budget > 0 else b""
    finally:
        os.close(fd)
    if not data:
        return []
    if follow.skipping:
        end = data.find(b"\n")
        if end < 0:
            follow.offset += len(data)
            return []
        follow.skipping = False
        follow.offset += end + 1
        start, data = start + end + 1, data[end + 1:]
    end = data.rfind(b"\n")
    if end < 0 and len(data) >= READ_LIMIT:  # one line longer than READ_LIMIT: skipped
        follow.offset += len(data)
        follow.skipping = True
        return []
    complete = data[:end + 1] if end >= 0 else b""
    if final:
        complete = data
    lines, position = [], start
    for line in complete.split(b"\n"):
        if line:
            lines.append((position, line))
        position += len(line) + 1
    follow.offset = start + len(complete)
    return lines


# -- the agents' transcripts --

def arguments_summary(name, arguments):
    """The most telling argument of a tool call, for its one-line summary."""
    if not isinstance(arguments, dict):
        return one_line(arguments, 160) if isinstance(arguments, str) else ""
    for key in ("command", "cmd", "file_path", "filePath", "notebook_path", "pattern", "path", "url", "query",
                "description", "skill", "prompt", "title", "subject", "name"):
        value = arguments.get(key)
        if isinstance(value, list) and all(isinstance(v, str) for v in value):
            value = " ".join(value)
        if isinstance(value, str) and value.strip():
            extra = arguments.get("path") if key in ("pattern",) and isinstance(arguments.get("path"), str) else None
            return one_line(value, 160) + (f" in {one_line(extra, 80)}" if extra else "")
    return ""


def tool_details(arguments):
    """Tool arguments for the details: large contents are left out (only their size is kept)."""
    if not isinstance(arguments, dict):
        return {"input": arguments} if arguments not in (None, "", {}) else {}
    kept = {}
    for key, value in list(arguments.items())[:40]:
        if key in ("content", "old_string", "new_string", "oldString", "newString", "edits", "new_source",
                   "contents", "data", "patch", "input") and isinstance(value, (str, list)):
            kept[f"{key}_size"] = len(value)
        else:
            kept[key] = value
    return {"arguments": kept}


FILE_TOOLS = {"Write": "created or replaced", "Edit": "modified", "MultiEdit": "modified",
              "NotebookEdit": "modified", "write": "created or replaced", "edit": "modified",
              "multiedit": "modified"}
SHELL_TOOLS = {"Bash", "bash", "shell", "local_shell", "exec_command", "shell_command", "container.exec",
               "run_shell_command"}


def mcp_name(name, separator="__"):
    """(server, tool) of an MCP tool's name (mcp__server__tool), or None."""
    if isinstance(name, str) and name.startswith("mcp" + separator):
        server, _, tool = name[len("mcp" + separator):].partition(separator)
        if server and tool:
            return server, tool
    return None


class ToolCalls:
    """Tool calls whose result has not come yet; one shown as running when it takes a while."""

    def __init__(self):
        self.open = {}

    def begin(self, call_id, event, started):
        self.open[call_id] = {"event": event, "started": started, "shown": False}

    def end(self, call_id):
        return self.open.pop(call_id, None)

    def running(self, now, final=False):
        """Events for the calls open for RUNNING_AFTER seconds (once each) or, FINAL, every open call."""
        events = []
        for call_id, call in list(self.open.items()):
            if final:
                event = dict(call["event"], details={**call["event"]["details"], "status": "no result recorded"},
                             summary=call["event"]["summary"] + " · no result recorded", update=call["shown"])
                events.append(event)
                del self.open[call_id]
            elif not call["shown"] and call["started"] is not None and now - call["started"] >= RUNNING_AFTER:
                call["shown"] = True
                events.append(dict(call["event"], details={**call["event"]["details"], "status": "running"},
                                   summary=call["event"]["summary"] + " · running"))
        return events


def finish_tool(call, status, ended=None, extra=None):
    """The event of a tool call that ended (CALL from ToolCalls.end) with STATUS."""
    event = call["event"]
    details = {**event["details"], "status": status, **(extra or {})}
    if ended is not None and call["started"] is not None and ended >= call["started"]:
        details["duration_ms"] = int((ended - call["started"]) * 1000)
    summary = event["summary"] + (f" · {status}" if status != "ok" and event["kind"] != "command" else "")
    return dict(event, details=details, summary=summary, update=call["shown"])


def status_text(details):
    """' · exit 2 · 1.4 s' for a summary line."""
    parts = []
    status = details.get("status")
    if isinstance(details.get("exit_code"), int):
        parts.append(f"exit {details['exit_code']}")
    elif status and status != "ok":
        parts.append(str(status))
    if isinstance(details.get("duration_ms"), int):
        parts.append(f"{details['duration_ms'] / 1000:.1f} s")
    return "".join(f" · {part}" for part in parts)


class Turn:
    """Token usage of the model calls of one turn (one prompt to the end of the answer)."""

    def __init__(self):
        self.calls = {}  # call key: (usage, model, time)

    def add(self, key, usage, model=None, at=None):
        """A model call's usage; a call reported again (KEY seen before) replaces its earlier numbers."""
        numbers = {name: value for name, value in usage.items()
                   if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 1 << 40}
        if numbers:
            self.calls[key] = (numbers, model if isinstance(model, str) and model else None, at)

    def flush(self, agent, source, conversation, key, at=None, subagent=None, extra=None):
        """The tokens event of the turn so far, or None; starts a new turn."""
        if not self.calls:
            return None
        usage, model, last = {}, None, None
        for numbers, call_model, call_at in self.calls.values():
            for name, value in numbers.items():
                usage[name] = usage.get(name, 0) + value
            model = call_model or model
            last = call_at if call_at is not None else last
        calls = len(self.calls)
        self.calls = {}
        total = sum(v for k, v in usage.items() if k in TOKEN_TOTAL)
        parts = ", ".join(f"{name} {value}" for name, value in usage.items())
        return raw("tokens", f"{calls} model call(s){' to ' + model if model else ''}: {parts}",
                   time=when(at if at is not None else last),
                   details={"model": model, "calls": calls, "usage": usage, "total": total, **(extra or {})},
                   key=key, agent=agent, source=source, conversation=conversation, subagent=subagent)


TOKEN_TOTAL = {"input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "input",
               "output", "reasoning", "cache_read", "cache_write"}


class ClaudeParser:
    """One Claude Code transcript (~/.claude/projects/PROJECT/SESSION.jsonl; a subagent's in
    SESSION/subagents/agent-ID.jsonl). Lines: {"type": "user"|"assistant"|"system"|"attachment"|...,
    "timestamp", "sessionId", "isSidechain", "agentId", "message": {"role", "content": str | [blocks],
    "model", "usage"}, "toolUseResult", "permissionDecision", "toolDenialKind", ...}."""

    agent = "claude"

    def __init__(self, relative, meta=None):
        self.relative, self.meta = relative, meta
        self.subagent = None
        match = re.search(r"/subagents/agent-([A-Za-z0-9_-]{1,64})\.jsonl$", relative)
        if match:
            self.subagent = match.group(1)
        self.restart()

    def restart(self):
        self.tools, self.turn, self.conversation = ToolCalls(), Turn(), None

    def label(self):
        meta = self.meta() if callable(self.meta) else None
        kind = meta.get("agentType") if isinstance(meta, dict) else None
        return f"{kind}:{self.subagent}" if isinstance(kind, str) and kind else self.subagent

    def event(self, kind, summary, at, details=None, key=None, update=False):
        return raw(kind, summary, time=when(at), details=details, key=key and f"claude:{key}", agent=self.agent,
                   source="claude", conversation=self.conversation,
                   subagent=self.label() if self.subagent else None, update=update)

    def line(self, data, offset):
        events = []
        if not isinstance(data, dict):
            return events
        if isinstance(data.get("sessionId"), str):
            self.conversation = data["sessionId"][:80]
        kind, at = data.get("type"), data.get("timestamp")
        seconds = epoch(at)
        message = data.get("message") if isinstance(data.get("message"), dict) else {}
        content = message.get("content")
        if kind == "user":
            events += self.user(data, content, at, seconds, offset)
        elif kind == "assistant":
            events += self.assistant(data, message, content, at, seconds, offset)
        elif kind == "system" and data.get("subtype") == "turn_duration":
            flushed = self.turn.flush(self.agent, "claude", self.conversation, f"claude:tokens:{self.relative}:{offset}",
                                      at=seconds, subagent=self.label() if self.subagent else None,
                                      extra={"duration_ms": data.get("durationMs")}
                                      if isinstance(data.get("durationMs"), int) else None)
            events += [flushed] if flushed else []
        elif kind == "attachment" and isinstance(data.get("attachment"), dict):
            attachment = data["attachment"]
            if attachment.get("type") == "queued_command" and isinstance(attachment.get("prompt"), str):
                events.append(self.event("prompt", attachment["prompt"], at,
                                         {"text": cut(attachment["prompt"], TEXT_LIMIT), "queued": True},
                                         key=f"prompt:{self.relative}:{offset}"))
        return events

    def user(self, data, content, at, seconds, offset):
        events = []
        texts, results = [], []
        if isinstance(content, str):
            texts.append(content)
        elif isinstance(content, list):
            for block in content[:200]:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and isinstance(block.get("text"), str):
                    texts.append(block["text"])
                elif block.get("type") == "tool_result":
                    results.append(block)
        for block in results:
            events += self.result(data, block, at, seconds, offset)
        text = "\n".join(texts).strip()
        if not text or data.get("isMeta"):
            return events
        origin = data.get("origin") if isinstance(data.get("origin"), dict) else {}
        if text.startswith("[Request interrupted by user"):
            events.append(self.event("session", "interrupted by the user", at, {"event": "interrupt"},
                                     key=f"interrupt:{self.relative}:{offset}"))
            return events
        if text.startswith(("<local-command-stdout>", "<local-command-stderr>", "<bash-stdout>", "<bash-stderr>",
                            "<local-command-caveat>")):
            return events
        if text.startswith("<task-notification>") or origin.get("kind") not in (None, "human"):
            summary, state = tagged(text, "summary"), tagged(text, "status")
            events.append(self.event("tool", "notification: " + one_line(summary if summary is not None else text, 200),
                                     at, {"event": "notification", "origin": origin.get("kind"),
                                          "status": state[:40] if state is not None else None},
                                     key=f"note:{self.relative}:{offset}"))
            return events
        bash = re.match(r"<bash-input>(.*?)</bash-input>", text, re.S)
        if bash:
            events.append(self.event("command", "! " + one_line(bash.group(1), 200), at,
                                     {"command": bash.group(1), "by": "user"}, key=f"user-bash:{self.relative}:{offset}"))
            return events
        command = tagged(text, "command-name")
        if command is not None:
            arguments = tagged(text, "command-args")
            text = command.strip() + (" " + arguments.strip() if arguments is not None else "")
        by = "agent" if data.get("isSidechain") and self.subagent else "user"
        if by == "user":  # a new turn: the tokens of the last one, if its end was not recorded
            flushed = self.turn.flush(self.agent, "claude", self.conversation, f"claude:tokens:{self.relative}:{offset}")
            events += [flushed] if flushed else []
        events.append(self.event("prompt", text, at, {"text": cut(text, TEXT_LIMIT), "chars": len(text), "by": by},
                                 key=f"prompt:{self.relative}:{offset}"))
        return events

    def result(self, data, block, at, seconds, offset):
        call_id = block.get("tool_use_id")
        call = self.tools.end(call_id) if isinstance(call_id, str) else None
        if call is None:
            return []
        denied = data.get("toolDenialKind")
        error = bool(block.get("is_error"))
        status = "denied" if denied else "error" if error else "ok"
        extra = {}
        output = block.get("content")
        if isinstance(output, list):
            output = " ".join(b.get("text", "") for b in output[:20] if isinstance(b, dict) and isinstance(b.get("text"), str))
        if error and isinstance(output, str):
            code = re.match(r"Exit code (\d{1,3})\b", output)
            if code:
                extra["exit_code"] = int(code.group(1))
            extra["error"] = one_line(output, 300)
        elif call["event"]["kind"] == "command" and not error:
            extra["exit_code"] = 0
        result = data.get("toolUseResult")
        if isinstance(result, dict):
            for name in ("interrupted", "returnCodeInterpretation", "backgroundTaskId", "timedOutAfterMs", "type",
                         "status", "agentId"):
                if isinstance(result.get(name), (str, int, bool)) and result.get(name) not in (False, ""):
                    extra[name] = result[name]
            if isinstance(result.get("gitOperation"), dict):
                extra["git"] = result["gitOperation"]
        events = [finish_tool(call, status, seconds, extra)]
        if call["event"]["kind"] == "file" and isinstance(result, dict) and result.get("type") == "create":
            events[0]["details"]["action"] = "created"
            events[0]["summary"] = events[0]["summary"].replace("created or replaced", "created", 1)
        if call["event"]["kind"] == "command":
            events[0]["summary"] += status_text(events[0]["details"])
        changed = result.get("bashEditDiff") if isinstance(result, dict) else None
        if isinstance(changed, dict) and isinstance(changed.get("files"), list):
            for index, item in enumerate(changed["files"][:50]):
                if isinstance(item, dict) and isinstance(item.get("filePath"), str):
                    events.append(self.event("file", f"modified {one_line(item['filePath'], 200)} (by a command)", at,
                                             {"action": "modified", "path": item["filePath"], "by": "command",
                                              "tool_call": call_id}, key=f"bash-file:{call_id}:{index}"))
        decision = data.get("permissionDecision")
        if denied or (isinstance(decision, dict) and (decision.get("source") not in (None, "config")
                                                       or decision.get("decision") not in (None, "accept"))):
            answer = "denied" if denied else str(decision.get("decision") if isinstance(decision, dict) else "?")
            events.append(self.event("approval", f"{answer}: {call['event']['details'].get('tool')} "
                                                 f"{arguments_summary(None, call['event']['details'].get('arguments'))}",
                                     at, {"question": f"use the tool {call['event']['details'].get('tool')}",
                                          "answer": answer, "denial": denied,
                                          "decision": decision if isinstance(decision, dict) else None,
                                          "tool_call": call_id}, key=f"approval:{call_id}"))
        return events

    def assistant(self, data, message, content, at, seconds, offset):
        events = []
        usage, message_id = message.get("usage"), message.get("id")
        if isinstance(usage, dict):
            # A message is written once per content block, each time with the usage so far: counted once.
            self.turn.add(message_id if isinstance(message_id, str) else offset, usage, message.get("model"), seconds)
        if not isinstance(content, list):
            content = [{"type": "text", "text": content}] if isinstance(content, str) else []
        for index, block in enumerate(content[:200]):
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text" and isinstance(block.get("text"), str) and block["text"].strip():
                text = block["text"].strip()
                events.append(self.event("reply", text, at, {"text": cut(text, TEXT_LIMIT), "chars": len(text),
                                                             "model": message.get("model")},
                                         key=f"reply:{self.relative}:{offset}:{index}"))
            elif block.get("type") == "tool_use" and isinstance(block.get("name"), str):
                events += self.tool_use(block, at, seconds)
        return events

    def tool_use(self, block, at, seconds):
        name, arguments = block["name"][:200], block.get("input")
        call_id = block.get("id") if isinstance(block.get("id"), str) else f"{name}:{at}"
        details = {"tool": name, **tool_details(arguments), "call_id": call_id}
        server = mcp_name(name)
        if server:
            kind, summary = "mcp", f"{server[0]}: {server[1]}"
            details.update(server=server[0], mcp_tool=server[1])
            arguments_text = arguments_summary(name, arguments)
            summary += f" {arguments_text}" if arguments_text else ""
        elif name in SHELL_TOOLS:
            command = arguments.get("command") if isinstance(arguments, dict) else None
            kind, summary = "command", one_line(command or "", 200)
            details["command"] = command if isinstance(command, str) else None
            if isinstance(details.get("arguments"), dict):
                details["arguments"] = {k: v for k, v in details["arguments"].items() if k != "command"}
        elif name in FILE_TOOLS:
            path = arguments.get("file_path") or arguments.get("notebook_path") if isinstance(arguments, dict) else None
            kind, summary = "file", f"{FILE_TOOLS[name]} {one_line(path or '?', 200)} ({name})"
            details.update(action=FILE_TOOLS[name], path=path)
        else:
            kind = "tool"
            if name in ("Task", "Agent") and isinstance(arguments, dict):
                summary = f"subagent {arguments.get('subagent_type') or ''}: {one_line(arguments.get('description') or '', 160)}"
            else:
                summary = f"{name} {arguments_summary(name, arguments)}".strip()
        event = self.event(kind, summary, at, details, key=f"tool:{call_id}")
        self.tools.begin(call_id, event, seconds)
        return []

    def tick(self, now, final=False):
        events = self.tools.running(now, final)
        if final:
            flushed = self.turn.flush(self.agent, "claude", self.conversation, f"claude:tokens:{self.relative}:end",
                                      subagent=self.label() if self.subagent else None)
            events += [flushed] if flushed else []
        return events


class TranscriptSource:
    """The JSONL transcripts of one agent under HOME/PARTS: what they got since the collector started (or,
    with FROM_START, all of it)."""

    def __init__(self, home, parts, accept, descend, parser, from_start=False):
        self.home, self.parts, self.accept, self.descend, self.parser = home, parts, accept, descend, parser
        self.from_start, self.follows, self.started = from_start, {}, False

    def files(self):
        return regular_files(self.home, self.parts, self.accept, self.descend)

    def snapshot(self):
        """Remember where every transcript ends now: older conversations are not this run's."""
        if not self.from_start:
            for relative, info in self.files().items():
                self.follows[relative] = Follow(info.st_ino, info.st_size, None)
        self.started = True

    def poll(self, budget, now, final=False):
        events = []
        for relative, info in self.files().items():
            follow = self.follows.get(relative)
            if follow is None:
                follow = self.follows[relative] = Follow(None, 0, None)
            if follow.parser is None:
                follow.parser = self.parser(relative, self)
            while (info.st_size != follow.offset or info.st_ino != follow.inode) and budget[0] > 0:
                before = (follow.inode, follow.offset)
                try:
                    lines = new_lines(self.home, "/".join(self.parts + [relative]), follow, budget[0], final)
                except OSError:
                    break
                budget[0] -= max(1, follow.offset - before[1]) if follow.inode == before[0] else 1
                for offset, line in lines:
                    data = json_object(line) if line.strip() else None
                    if data is None:
                        continue
                    try:
                        events += follow.parser.line(data, offset)
                    except Exception:  # noqa: BLE001 - garbage the parser did not expect: skipped
                        continue
                if (follow.inode, follow.offset) == before:
                    break  # nothing complete to read yet
            try:
                events += follow.parser.tick(now, final)
            except Exception:  # noqa: BLE001 - as above
                pass
        return events


def claude_source(home, from_start=False):
    def accept(relative):
        return bool(re.fullmatch(r"[^/]+/[^/]+\.jsonl|[^/]+/[^/]+/subagents/agent-[^/]+\.jsonl", relative))

    def descend(relative):
        depth = relative.count("/")
        return depth == 0 or (depth == 1 and not relative.endswith(("/memory", "/tool-results"))) or \
            (depth == 2 and relative.endswith("/subagents"))

    def parser(relative, owner):
        meta_cache = {}

        def meta():
            if "value" not in meta_cache:
                data = read_small(home, "/".join(owner.parts + [relative[:-len(".jsonl")] + ".meta.json"]), 1 << 16)
                value = json_object(data) if data else None
                if value is not None:
                    meta_cache["value"] = value
                return value
            return meta_cache["value"]
        return ClaudeParser(relative, meta if "/subagents/" in relative else None)
    return TranscriptSource(home, [".claude", "projects"], accept, descend, parser, from_start)


def shell_text(command):
    """The command line of a shell call: [bash, -lc, TEXT] gives TEXT, other lists are joined."""
    if isinstance(command, list) and command and all(isinstance(c, str) for c in command[:200]):
        if len(command) >= 3 and command[0].rsplit("/", 1)[-1] in ("bash", "sh", "zsh", "dash") and \
                command[1] in ("-lc", "-c", "-lic", "-ic"):
            return command[2]
        return " ".join(shlex.quote(c) for c in command[:200])
    return command if isinstance(command, str) else None


PATCH_FILE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.{1,1000})$", re.M)
PATCH_MOVE = re.compile(r"^\*\*\* Move to: (.{1,1000})$", re.M)
PATCH_ACTIONS = {"Add": "created", "Update": "modified", "Delete": "deleted", "add": "created", "update": "modified",
                 "delete": "deleted"}


def patch_files(text):
    """[(action, path)] of an apply_patch text (*** Add File: / *** Update File: / *** Delete File:)."""
    if not isinstance(text, str):
        return []
    found = [(PATCH_ACTIONS[m.group(1)], m.group(2).strip()) for m in PATCH_FILE.finditer(text[:1 << 20])]
    moved = [m.group(1).strip() for m in PATCH_MOVE.finditer(text[:1 << 20])]
    return found[:200] + [("moved here", path) for path in moved[:50]]


def files_event(files, at, tool, key, agent, source, conversation=None, subagent=None, details=None):
    """One file event for the files a tool changed ([(action, path)])."""
    files = [(a, p) for a, p in files if isinstance(p, str) and p]
    if not files:
        return None
    if len(files) == 1:
        action, path = files[0]
        summary, extra = f"{action} {one_line(path, 200)} ({tool})", {"action": action, "path": path}
    else:
        names = ", ".join(one_line(p, 80) for _, p in files[:5]) + (", …" if len(files) > 5 else "")
        summary, extra = f"changed {len(files)} files ({tool}): {names}", {"files": [{"action": a, "path": p}
                                                                                     for a, p in files[:100]]}
    return raw("file", summary, time=at, details={"tool": tool, **extra, **(details or {})}, key=key, agent=agent,
               source=source, conversation=conversation, subagent=subagent)


def output_text(output):
    """The text of a tool output: a string, [{type: input_text|output_text|text, text}] or {content|output}."""
    if isinstance(output, str):
        return output
    if isinstance(output, list):
        return "\n".join(item.get("text") for item in output[:50]
                         if isinstance(item, dict) and isinstance(item.get("text"), str))
    if isinstance(output, dict):
        for key in ("content", "output", "text"):
            if key in output:
                return output_text(output[key])
    return ""


def codex_result(output):
    """(status, details) of a Codex tool output: the exit code, wall time and rejections it reports."""
    text = output_text(output)
    details = {}
    legacy = json_object(text) if text.startswith("{") and len(text) < 1 << 20 else None
    if legacy is not None and isinstance(legacy.get("metadata"), dict):  # {"output", "metadata": {exit_code, ...}}
        metadata = legacy["metadata"]
        if isinstance(metadata.get("exit_code"), int):
            details["exit_code"] = metadata["exit_code"]
        if isinstance(metadata.get("duration_seconds"), (int, float)):
            details["duration_ms"] = int(metadata["duration_seconds"] * 1000)
        text = output_text(legacy.get("output"))
    match = re.search(r"Process exited with code (-?\d{1,4})|Exit code: (-?\d{1,4})", text[:4000])
    if match:
        details["exit_code"] = int(match.group(1) or match.group(2))
    match = re.search(r"Wall time: ([0-9]{1,7}(?:\.[0-9]+)?) seconds", text[:4000])
    if match:
        details["duration_ms"] = int(float(match.group(1)) * 1000)
    match = re.search(r"Process running with session ID (\d{1,12})", text[:4000])
    if match:
        details["session_id"] = int(match.group(1))
        return "running in the background", details
    if re.search(r"\b(?:exec command|patch) rejected by user|rejected by the user", text[:4000], re.I):
        return "denied", details
    if isinstance(details.get("exit_code"), int):
        return ("ok" if details["exit_code"] == 0 else "error"), details
    if re.match(r"(?:error|failed|execution error)\b", text[:200].strip(), re.I):
        details["error"] = one_line(text, 300)
        return "error", details
    return "ok", details


CODEX_SHELLS = {"exec_command", "shell", "shell_command", "container.exec", "local_shell"}


class CodexParser:
    """One Codex rollout (~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl, archived_sessions/). Lines:
    {"timestamp", "type": "session_meta"|"turn_context"|"response_item"|"event_msg"|..., "payload"}; new
    threads (rust-v0.158.0 on) keep "paginated" history: the prompts and the commands' results are
    item_completed events there, in "legacy" history user_message events and the tool outputs' text."""

    agent = "codex"

    def __init__(self, relative, owner=None):
        self.relative = relative
        self.restart()

    def restart(self):
        self.tools, self.turn, self.conversation, self.subagent = ToolCalls(), Turn(), None, None
        self.model, self.ended, self.last_total = None, {}, None

    def event(self, kind, summary, at, details=None, key=None, update=False):
        return raw(kind, summary, time=when(at), details=details, key=key and f"codex:{key}", agent=self.agent,
                   source="codex", conversation=self.conversation, subagent=self.subagent, update=update)

    def remember(self, call_id):
        self.ended[call_id] = True
        if len(self.ended) > 5000:
            self.ended.pop(next(iter(self.ended)))

    def line(self, data, offset):
        kind, payload = data.get("type"), data.get("payload")
        if not isinstance(payload, dict):
            if isinstance(kind, str) and kind in ("message", "function_call", "function_call_output", "local_shell_call",
                                                  "custom_tool_call", "custom_tool_call_output", "web_search_call"):
                kind, payload = "response_item", data  # rollouts from before the envelope
            else:
                return []
        at = data.get("timestamp") if data.get("timestamp") is not None else payload.get("timestamp")
        seconds = epoch(at)
        if kind == "session_meta":
            return self.session_meta(payload, at, offset)
        if kind == "turn_context":
            if isinstance(payload.get("model"), str):
                self.model = payload["model"][:100]
            return []
        if kind == "response_item":
            return self.response_item(payload, at, seconds, offset)
        if kind == "event_msg":
            return self.event_msg(payload, at, seconds, offset)
        return []

    def session_meta(self, meta, at, offset):
        ident = meta.get("id") or meta.get("session_id")
        if isinstance(ident, str):
            self.conversation = ident[:80]
        source = meta.get("source")
        spawn = source.get("subagent") if isinstance(source, dict) else None
        if isinstance(spawn, dict) or meta.get("parent_thread_id"):
            spawn = spawn.get("thread_spawn") if isinstance(spawn, dict) and isinstance(spawn.get("thread_spawn"), dict) else {}
            label = spawn.get("agent_nickname") or spawn.get("agent_role") or meta.get("agent_nickname") or \
                meta.get("agent_role") or "subagent"
            self.subagent = str(label)[:60]
        git = meta.get("git") if isinstance(meta.get("git"), dict) else {}
        return [self.event("session", f"codex conversation in {one_line(meta.get('cwd') or '?', 160)}", at,
                           {"event": "conversation", "cwd": meta.get("cwd"), "cli_version": meta.get("cli_version"),
                            "originator": meta.get("originator"), "model_provider": meta.get("model_provider"),
                            "history_mode": meta.get("history_mode") or "legacy", "branch": git.get("branch"),
                            "parent": meta.get("parent_thread_id")}, key=f"meta:{self.relative}:{offset}")]

    def response_item(self, item, at, seconds, offset):
        kind = item.get("type")
        if kind == "message" and item.get("role") == "assistant":
            text = output_text(item.get("content")).strip()
            if not text:
                return []
            return [self.event("reply", text, at, {"text": cut(text, TEXT_LIMIT), "chars": len(text),
                                                   "phase": item.get("phase"), "model": self.model},
                               key=f"reply:{self.relative}:{offset}")]
        if kind in ("function_call", "custom_tool_call", "local_shell_call"):
            return self.call(item, kind, at, seconds, offset)
        if kind in ("function_call_output", "custom_tool_call_output"):
            call_id = item.get("call_id")
            call = self.tools.end(call_id) if isinstance(call_id, str) else None
            if call is None:
                return []
            self.remember(call_id)
            status, extra = codex_result(item.get("output"))
            event = finish_tool(call, status, seconds, {k: v for k, v in extra.items()
                                                        if k != "duration_ms" or call["started"] is None})
            if "duration_ms" in extra and "duration_ms" not in event["details"]:
                event["details"]["duration_ms"] = extra["duration_ms"]
            if event["kind"] == "command":
                event["summary"] += status_text(event["details"])
            events = [event]
            if status == "denied":
                events.append(self.event("approval", f"denied: {event['summary']}", at,
                                         {"question": f"run the tool {event['details'].get('tool')}", "answer": "denied",
                                          "tool_call": call_id}, key=f"approval:{call_id}"))
            return events
        if kind == "web_search_call":
            action = item.get("action") if isinstance(item.get("action"), dict) else {}
            what = action.get("query") or action.get("url") or ", ".join(
                q for q in (action.get("queries") or [])[:5] if isinstance(q, str))
            return [self.event("tool", f"web search {one_line(what or '', 160)}".strip(), at,
                               {"tool": "web_search", "action": action, "status": item.get("status")},
                               key=f"search:{self.relative}:{offset}")]
        return []

    def call(self, item, kind, at, seconds, offset):
        call_id = item.get("call_id") or item.get("id") or f"{self.relative}:{offset}"
        call_id = str(call_id)[:120]
        name = str(item.get("name") or ("local_shell" if kind == "local_shell_call" else "?"))[:200]
        namespace = item.get("namespace") if isinstance(item.get("namespace"), str) else None
        if kind == "local_shell_call":
            action = item.get("action") if isinstance(item.get("action"), dict) else {}
            arguments = {"command": action.get("command"), "workdir": action.get("working_directory"),
                         "timeout_ms": action.get("timeout_ms")}
        elif kind == "custom_tool_call":
            arguments = {"input": item.get("input")}
        else:
            text = item.get("arguments")
            arguments = json_object(text) if isinstance(text, str) and len(text) < 1 << 20 else None
            if arguments is None:
                arguments = {"input": text} if isinstance(text, str) else {}
        full = f"{namespace}__{name}" if namespace else name
        details = {"tool": full, "call_id": call_id}
        server = mcp_name(full)
        if name == "apply_patch" or (kind == "custom_tool_call" and name in ("apply_patch", "patch")):
            text = arguments.get("input") if isinstance(arguments.get("input"), str) else arguments.get("patch")
            event = files_event(patch_files(text), when(at), "apply_patch", f"codex:tool:{call_id}", self.agent,
                                "codex", self.conversation, self.subagent,
                                {"call_id": call_id, "patch_size": len(text) if isinstance(text, str) else None})
            if event is None:
                event = self.event("tool", "apply_patch", at, {**details, "patch_size": len(text or "")},
                                   key=f"tool:{call_id}")
        elif server:
            details.update(server=server[0], mcp_tool=server[1], **tool_details(arguments))
            event = self.event("mcp", f"{server[0]}: {server[1]} {arguments_summary(name, arguments)}".strip(), at,
                               details, key=f"tool:{call_id}")
        elif name in CODEX_SHELLS:
            command = shell_text(arguments.get("cmd") if "cmd" in arguments else arguments.get("command"))
            details.update(command=command, workdir=arguments.get("workdir"),
                           escalated=arguments.get("sandbox_permissions") not in (None, "use_default") or None,
                           justification=arguments.get("justification"))
            event = self.event("command", one_line(command or "", 200), at, details, key=f"tool:{call_id}")
        else:
            details.update(tool_details(arguments))
            event = self.event("tool", f"{name} {arguments_summary(name, arguments)}".strip(), at, details,
                               key=f"tool:{call_id}")
        self.tools.begin(call_id, event, seconds)
        return []

    def event_msg(self, message, at, seconds, offset):
        kind = message.get("type")
        if kind == "user_message":
            return self.prompt(message.get("message"), at, seconds, offset)
        if kind == "token_count":
            info = message.get("info") if isinstance(message.get("info"), dict) else None
            usage = info.get("last_token_usage") if info else None
            total = info.get("total_token_usage") if info else None
            if isinstance(usage, dict) and total != self.last_total:  # a repeat (rate limits only) adds nothing
                self.last_total = total
                self.turn.add(offset, usage, self.model, seconds)
            return []
        if kind in ("task_complete", "turn_complete", "turn_aborted"):
            events = []
            extra = {"duration_ms": message["duration_ms"]} if isinstance(message.get("duration_ms"), int) else None
            flushed = self.turn.flush(self.agent, "codex", self.conversation, f"codex:tokens:{self.relative}:{offset}",
                                      at=seconds, subagent=self.subagent, extra=extra)
            events += [flushed] if flushed else []
            if kind == "turn_aborted":
                events.append(self.event("session", f"turn aborted ({one_line(message.get('reason') or '?', 60)})",
                                         at, {"event": "interrupt", "reason": message.get("reason")},
                                         key=f"abort:{self.relative}:{offset}"))
            return events
        if kind == "item_completed" and isinstance(message.get("item"), dict):
            return self.item(message["item"], at, seconds, offset)
        return []

    def prompt(self, text, at, seconds, offset):
        if not isinstance(text, str) or not text.strip():
            return []
        events = []
        flushed = self.turn.flush(self.agent, "codex", self.conversation, f"codex:tokens:{self.relative}:{offset}:before",
                                  subagent=self.subagent)
        events += [flushed] if flushed else []
        text = text.strip()
        events.append(self.event("prompt", text, at, {"text": cut(text, TEXT_LIMIT), "chars": len(text),
                                                      "by": "agent" if self.subagent else "user"},
                                 key=f"prompt:{self.relative}:{offset}"))
        return events

    def item(self, item, at, seconds, offset):
        """A completed turn item (paginated history)."""
        kind, ident = item.get("type"), str(item.get("id") or "")[:120]
        if kind == "UserMessage":
            return self.prompt(output_text(item.get("content")), at, seconds, offset)
        status = item.get("status")
        known = ident in self.ended or ident in self.tools.open
        events = []
        if kind == "CommandExecution":
            duration = item.get("duration")
            extra = {"exit_code": item["exit_code"]} if isinstance(item.get("exit_code"), int) else {}
            if isinstance(duration, dict) and isinstance(duration.get("secs"), int):
                extra["duration_ms"] = duration["secs"] * 1000 + int(duration.get("nanos") or 0) // 1000000
            state = {"completed": "ok", "failed": "error", "declined": "denied"}.get(status, str(status or "ok"))
            if state == "ok" and extra.get("exit_code") not in (None, 0):
                state = "error"
            if ident in self.tools.open:
                call = self.tools.end(ident)
                self.remember(ident)
                event = finish_tool(call, state, seconds, extra)
                event["summary"] += status_text(event["details"])
                events.append(event)
            elif not known:
                command = shell_text(item.get("command"))
                by = "user" if item.get("source") == "user_shell" else "agent"
                details = {"command": command, "status": state, "by": by, "cwd": item.get("cwd"), **extra}
                events.append(self.event("command", ("! " if by == "user" else "") + one_line(command or "", 200)
                                         + status_text(details), at, details, key=f"tool:{ident}"))
        elif kind == "FileChange" and not known:
            changes = item.get("changes") if isinstance(item.get("changes"), dict) else {}
            files = [(PATCH_ACTIONS.get(c.get("type"), "modified") if isinstance(c, dict) else "modified", path)
                     for path, c in list(changes.items())[:200]]
            event = files_event(files, when(at), "patch", f"codex:tool:{ident}", self.agent, "codex",
                                self.conversation, self.subagent, {"status": status})
            events += [event] if event else []
        elif kind == "McpToolCall" and not known:
            details = {"server": item.get("server"), "mcp_tool": item.get("tool"), "status": status,
                       **tool_details(item.get("arguments"))}
            events.append(self.event("mcp", f"{one_line(item.get('server') or '?', 60)}: {one_line(item.get('tool') or '?', 80)}",
                                     at, details, key=f"tool:{ident}"))
        if status == "declined" and kind in ("CommandExecution", "FileChange") and \
                f"codex:approval:{ident}" not in self.ended:
            self.remember(f"codex:approval:{ident}")
            events.append(self.event("approval", f"declined: {kind}", at, {"question": kind, "answer": "denied",
                                                                           "tool_call": ident},
                                     key=f"approval:{ident}"))
        return events

    def tick(self, now, final=False):
        events = self.tools.running(now, final)
        if final:
            flushed = self.turn.flush(self.agent, "codex", self.conversation, f"codex:tokens:{self.relative}:end",
                                      subagent=self.subagent)
            events += [flushed] if flushed else []
        return events


def codex_source(home, from_start=False):
    def accept(relative):
        return bool(re.fullmatch(r"sessions/\d{4}/\d\d/\d\d/rollout-[^/]+\.jsonl|archived_sessions/rollout-[^/]+\.jsonl",
                                 relative))

    def descend(relative):
        return bool(re.fullmatch(r"sessions(?:/\d{4}(?:/\d\d(?:/\d\d)?)?)?|archived_sessions", relative))
    return TranscriptSource(home, [".codex"], accept, descend, CodexParser, from_start)


# -- OpenCode --

OPENCODE_TOOLS = {"bash", "read", "glob", "grep", "edit", "write", "apply_patch", "patch", "task", "todowrite", "todoread",
                  "skill", "question", "webfetch", "websearch", "invalid", "execute", "lsp", "plan_exit", "plan_enter",
                  "codesearch", "batch", "list", "ls", "multiedit"}
OPENCODE_DATA = [".local", "share", "opencode"]
DATABASE_LIMIT = 512 << 20   # an OpenCode database (and its WAL) copied for reading
DATABASE_INTERVAL = 10.0     # seconds between two reads of a database while the sandbox runs
ROW_LIMIT = 5000             # rows read per table and read
def tagged(text, name):
    """The text between the first <NAME> and the next </NAME>, or None: what re.search(r"<NAME>(.*?)</NAME>", re.S)
    finds, in linear time (that regex is quadratic on a line of many "<NAME>" without its end, and the agent
    writes the transcripts: a long one would hold the launcher's threads, the canaries' and the memory watch's)."""
    start = text.find(f"<{name}>")
    if start < 0:
        return None
    start += len(name) + 2
    end = text.find(f"</{name}>", start)
    return text[start:end] if end >= 0 else None


REJECTED = re.compile(r"user rejected permission|user has specified a rule which prevents|permission.*denied", re.I)


class OpenCodeState:
    """What OpenCode's sessions, messages and parts say, whichever way they are stored: an event once a
    part is complete (a tool call ended, a text written) and tokens once an answer is complete."""

    agent = "opencode"

    def __init__(self):
        self.sessions, self.messages, self.done, self.running = {}, {}, set(), {}

    def remember(self, key):
        self.done.add(key)
        if len(self.done) > 200000:
            self.done.clear()

    def session(self, info):
        ident = info.get("id")
        if isinstance(ident, str):
            self.sessions[ident] = {"parent": info.get("parentID") or info.get("parent_id"),
                                    "agent": info.get("agent"), "title": info.get("title")}

    def labels(self, session_id):
        info = self.sessions.get(session_id) or {}
        subagent = None
        if info.get("parent"):
            subagent = str(info.get("agent") or "subagent")[:60]
        return (str(session_id)[:80] if session_id else None), subagent

    def event(self, kind, summary, at, details, key, session_id, update=False):
        conversation, subagent = self.labels(session_id)
        return raw(kind, summary, time=when(at), details=details, key=f"opencode:{key}", agent=self.agent,
                   source="opencode", conversation=conversation, subagent=subagent, update=update)

    def message(self, info, final=False):
        ident = info.get("id")
        if not isinstance(ident, str):
            return []
        self.messages[ident] = info
        if len(self.messages) > 50000:
            self.messages.pop(next(iter(self.messages)))
        times = info.get("time") if isinstance(info.get("time"), dict) else {}
        events = []
        if info.get("role") == "assistant" and (times.get("completed") or final) and f"tokens:{ident}" not in self.done:
            tokens = info.get("tokens") if isinstance(info.get("tokens"), dict) else {}
            cache = tokens.get("cache") if isinstance(tokens.get("cache"), dict) else {}
            usage = {k: tokens[k] for k in ("input", "output", "reasoning") if isinstance(tokens.get(k), int)}
            usage.update({f"cache_{k}": cache[k] for k in ("read", "write") if isinstance(cache.get(k), int)})
            if usage and any(usage.values()):
                self.remember(f"tokens:{ident}")
                turn = Turn()
                turn.add(ident, usage, info.get("modelID"))
                cost = info.get("cost") if isinstance(info.get("cost"), (int, float)) else None
                flushed = turn.flush(self.agent, "opencode", None, f"opencode:tokens:{ident}",
                                     at=epoch(times.get("completed") or times.get("created")),
                                     extra={"provider": info.get("providerID"), "cost": cost})
                conversation, subagent = self.labels(info.get("sessionID"))
                flushed.update(conversation=conversation, subagent=subagent)
                events.append(flushed)
            error = info.get("error")
            if isinstance(error, dict) and f"error:{ident}" not in self.done:
                self.remember(f"error:{ident}")
                data = error.get("data") if isinstance(error.get("data"), dict) else {}
                events.append(self.event("session", f"model error: {one_line(error.get('name') or '?', 60)} "
                                                    f"{one_line(data.get('message') or '', 200)}".strip(),
                                         times.get("completed") or times.get("created"),
                                         {"event": "error", "error": error.get("name"), "message": data.get("message")},
                                         f"error:{ident}", info.get("sessionID")))
        return events

    def part(self, part, now, final=False):
        ident, kind = part.get("id"), part.get("type")
        if not isinstance(ident, str) or ident in self.done:
            return []
        message = self.messages.get(part.get("messageID")) or {}
        session_id = part.get("sessionID") or message.get("sessionID")
        times = message.get("time") if isinstance(message.get("time"), dict) else {}
        if kind == "tool":
            return self.tool(part, ident, session_id, now, final)
        if kind == "text" and isinstance(part.get("text"), str) and not part.get("synthetic") and not part.get("ignored"):
            text = part["text"].strip()
            role = message.get("role")
            part_time = part.get("time") if isinstance(part.get("time"), dict) else {}
            if not text or role not in ("user", "assistant"):
                return [] if not final else []
            if role == "assistant" and not (part_time.get("end") or times.get("completed") or final):
                return []  # still being written
            self.remember(ident)
            at = part_time.get("start") or times.get("created")
            if role == "user":
                return [self.event("prompt", text, at, {"text": cut(text, TEXT_LIMIT), "chars": len(text),
                                                        "by": "agent" if self.labels(session_id)[1] else "user"},
                                   f"prompt:{ident}", session_id)]
            return [self.event("reply", text, at, {"text": cut(text, TEXT_LIMIT), "chars": len(text),
                                                   "model": message.get("modelID")}, f"reply:{ident}", session_id)]
        if kind == "patch" and isinstance(part.get("files"), list):
            self.remember(ident)
            event = files_event([("modified", f) for f in part["files"][:200] if isinstance(f, str)],
                                when(times.get("completed") or times.get("created")), "snapshot",
                                f"opencode:patch:{ident}", self.agent, "opencode", *self.labels(session_id))
            return [event] if event else []
        if kind == "subtask":
            self.remember(ident)
            return [self.event("tool", f"subagent {one_line(part.get('agent') or '', 40)}: "
                                       f"{one_line(part.get('description') or '', 160)}",
                               times.get("created"), {"tool": "subtask", "agent": part.get("agent"),
                                                      "description": part.get("description"),
                                                      "prompt": part.get("prompt")}, f"subtask:{ident}", session_id)]
        return []

    def tool(self, part, ident, session_id, now, final):
        state = part.get("state") if isinstance(part.get("state"), dict) else {}
        status = state.get("status")
        name = str(part.get("tool") or "?")[:200]
        arguments = state.get("input") if isinstance(state.get("input"), dict) else {}
        times = state.get("time") if isinstance(state.get("time"), dict) else {}
        started = epoch(times.get("start"))
        ended = epoch(times.get("end"))
        details = {"tool": name, "call_id": part.get("callID"), **tool_details(arguments)}
        if status == "completed":
            details["status"] = "ok"
        elif status == "error":
            error = state.get("error")
            details.update(status="denied" if isinstance(error, str) and REJECTED.search(error[:4000]) else "error",
                           error=one_line(error or "", 300))
        elif final:
            details["status"] = "no result recorded"
        elif status == "running" and started is not None and now - started >= RUNNING_AFTER and ident not in self.running:
            details["status"] = "running"
        else:
            return []
        if started is not None and ended is not None and ended >= started:
            details["duration_ms"] = int((ended - started) * 1000)
        metadata = state.get("metadata") if isinstance(state.get("metadata"), dict) else {}
        if name == "bash":
            command = arguments.get("command")
            details.update(command=command if isinstance(command, str) else None, workdir=arguments.get("workdir"))
            if isinstance(details.get("arguments"), dict):
                details["arguments"] = {k: v for k, v in details["arguments"].items() if k != "command"}
            if isinstance(metadata.get("exit"), int):
                details["exit_code"] = metadata["exit"]
                if details["status"] == "ok" and metadata["exit"] != 0:
                    details["status"] = "error"
            kind, summary = "command", one_line(command or state.get("title") or "", 200)
            summary += status_text(details)
        elif name in ("edit", "write", "multiedit"):
            path = arguments.get("filePath")
            action = "modified" if name != "write" else "created or replaced"
            kind, summary = "file", f"{action} {one_line(path or '?', 200)} ({name})"
            details.update(action=action, path=path)
        elif name in ("apply_patch", "patch"):
            files = patch_files(arguments.get("patchText") or arguments.get("patch"))
            kind = "file"
            if len(files) == 1:
                details.update(action=files[0][0], path=files[0][1])
                summary = f"{files[0][0]} {one_line(files[0][1], 200)} ({name})"
            else:
                details["files"] = [{"action": a, "path": p} for a, p in files[:100]]
                summary = f"changed {len(files)} files ({name})"
        elif name not in OPENCODE_TOOLS and "_" in name:
            server, _, tool = name.partition("_")
            kind, summary = "mcp", f"{server}: {tool} {arguments_summary(name, arguments)}".strip()
            details.update(server=server, mcp_tool=tool)
        else:
            kind = "tool"
            if name == "task":
                summary = f"subagent {one_line(arguments.get('subagent_type') or '', 40)}: " \
                          f"{one_line(arguments.get('description') or '', 160)}"
            else:
                summary = f"{name} {arguments_summary(name, arguments)}".strip()
        if details["status"] not in ("ok", "running") and kind != "command":
            summary += f" · {details['status']}"
        update = ident in self.running
        if details["status"] == "running":
            self.running[ident] = True
        else:
            self.remember(ident)
            self.running.pop(ident, None)
        events = [self.event(kind, summary, times.get("start"), details, f"tool:{ident}", session_id, update)]
        if details["status"] == "denied":
            events.append(self.event("approval", f"denied: {name} {arguments_summary(name, arguments)}".strip(),
                                     times.get("end") or times.get("start"),
                                     {"question": f"use the tool {name}", "answer": "denied",
                                      "reason": details.get("error"), "tool_call": part.get("callID")},
                                     f"approval:{ident}", session_id))
        return events


class OpenCodeSource:
    """OpenCode's sessions: the SQLite database (~/.local/share/opencode/opencode*.db, v1.2.0 on) and the JSON
    files of older versions (storage/session|message|part/...). A database is copied (bounded, never through
    a link) into a private directory and read there with SQLite's defensive settings; every
    DATABASE_INTERVAL seconds at most while the sandbox runs."""

    def __init__(self, home, from_start=False):
        self.home, self.from_start = home, from_start
        self.state, self.marks, self.seen_rows, self.copied = OpenCodeState(), {}, {}, {}
        self.files, self.since, self.next_read, self.scratch = {}, 0.0, 0.0, None

    def snapshot(self):
        self.since = 0.0 if self.from_start else time.time()
        if not self.from_start:
            for name in self.databases():
                marks = self.read_database(name, marks_only=True)
                if marks:
                    self.marks[name] = marks
        self.started = True

    def databases(self):
        found = regular_files(self.home, OPENCODE_DATA, lambda r: bool(re.fullmatch(r"opencode(?:-[A-Za-z0-9_.-]{1,40})?\.db", r)),
                              lambda r: False, limit=20)
        return sorted(found)

    def poll(self, budget, now, final=False):
        events = []
        if final or now >= self.next_read:
            began = time.monotonic()
            for name in self.databases():
                events += self.read_database(name, now=now, final=final) or []
            # A large database takes a while to copy: read it less often then.
            took = time.monotonic() - began
            self.next_read = now + max(DATABASE_INTERVAL, 10 * took if took > 1 else 0)
        events += self.read_files(now, final)
        if final:
            for info in list(self.state.messages.values()):
                events += self.state.message(info, final=True)
            self.close()
        return events

    def close(self):
        if self.scratch is not None:
            shutil.rmtree(self.scratch, ignore_errors=True)
            self.scratch = None

    def copy(self, name):
        """A private copy of the database NAME and its WAL, or None (missing, a link, too large, unchanged
        since the last copy: then the old copy)."""
        sources, state = {}, []
        for suffix in ("", "-wal"):
            try:
                fd, info = open_file(self.home, "/".join(OPENCODE_DATA + [name + suffix]))
            except OSError:
                if suffix == "":
                    return None
                continue
            sources[suffix] = (fd, info)
            state.append((suffix, info.st_ino, info.st_size, info.st_mtime_ns))
        try:
            if sum(info.st_size for _, info in sources.values()) > DATABASE_LIMIT:
                return None
            if self.scratch is None:
                self.scratch = tempfile.mkdtemp(prefix="sandbox-ai-activity-")
            target = Path(self.scratch) / re.sub(r"[^A-Za-z0-9_.-]", "_", name)
            if self.copied.get(name) == state and target.exists():
                return target
            for suffix in ("-wal", "-shm", ""):
                with contextlib.suppress(OSError):
                    os.unlink(f"{target}{suffix}")
            for suffix, (fd, info) in sources.items():
                out = os.open(f"{target}{suffix}", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                              0o600)
                try:
                    offset = 0
                    while offset < info.st_size:
                        chunk = read_at(fd, offset, min(4 << 20, info.st_size - offset))
                        if not chunk:
                            break
                        os.write(out, chunk)
                        offset += len(chunk)
                finally:
                    os.close(out)
            self.copied[name] = state
            return target
        finally:
            for fd, _ in sources.values():
                os.close(fd)

    def read_database(self, name, marks_only=False, now=None, final=False):
        try:
            import sqlite3
        except ImportError:
            return None
        try:
            path = self.copy(name)
        except OSError:
            return None
        if path is None:
            return None
        deadline = time.monotonic() + 10
        try:
            connection = sqlite3.connect(f"file:{path}?mode=rw", uri=True, timeout=1, isolation_level=None)
        except sqlite3.Error:
            return None
        events, marks = [], dict(self.marks.get(name) or {})
        try:
            if hasattr(connection, "setconfig") and hasattr(sqlite3, "SQLITE_DBCONFIG_DEFENSIVE"):
                connection.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
            for pragma in ("trusted_schema=OFF", "cell_size_check=ON", "mmap_size=0", "query_only=ON"):
                connection.execute(f"PRAGMA {pragma}")
            connection.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10000)
            kinds = dict(connection.execute("SELECT name, type FROM sqlite_master WHERE name IN "
                                            "('session', 'message', 'part')").fetchall())
            if any(kinds.get(table) != "table" for table in ("message", "part")):
                return None
            queries = {"session": "SELECT id, time_updated, parent_id, agent, title FROM session",
                       "message": "SELECT id, time_updated, session_id, data FROM message",
                       "part": "SELECT id, time_updated, session_id, message_id, data FROM part"}
            for table in ("session", "message", "part"):
                if kinds.get(table) != "table":
                    continue
                if marks_only:  # where the table ends now; rows of that very millisecond count as seen
                    value = connection.execute(f"SELECT max(time_updated) FROM {table}").fetchone()[0]
                    marks[table] = value if isinstance(value, int) else 0
                    for (ident,) in connection.execute(f"SELECT id FROM {table} WHERE time_updated = ? LIMIT ?",
                                                       (marks[table], ROW_LIMIT)):
                        self.seen_rows[(name, table, ident)] = marks[table]
                    continue
                rows = connection.execute(f"{queries[table]} WHERE time_updated >= ? ORDER BY time_updated LIMIT ?",
                                          (int(marks.get(table, 0)), ROW_LIMIT)).fetchall()
                for row in rows:
                    ident, updated = row[0], row[1]
                    if not isinstance(ident, str) or not isinstance(updated, int):
                        continue
                    seen_key = (name, table, ident)
                    if self.seen_rows.get(seen_key, -1) >= updated:
                        continue
                    self.seen_rows[seen_key] = updated
                    marks[table] = max(marks.get(table, 0), updated)
                    if table == "session":
                        self.state.session({"id": ident, "parent_id": row[2], "agent": row[3], "title": row[4]})
                        continue
                    data = json_object(row[-1]) if isinstance(row[-1], (str, bytes)) and len(row[-1]) < JSON_FILE_LIMIT else None
                    if data is None:
                        continue
                    if table == "message":
                        events += self.state.message({**data, "id": ident, "sessionID": row[2]}, final)
                        continue
                    if isinstance(row[3], str) and row[3] not in self.state.messages:
                        # A new part of a message from before the start: its role says what a text is.
                        found = connection.execute("SELECT session_id, data FROM message WHERE id = ?",
                                                   (row[3],)).fetchone()
                        message = json_object(found[1]) if found and isinstance(found[1], str) else None
                        if message is not None:
                            self.state.messages[row[3]] = {**message, "id": row[3], "sessionID": found[0]}
                    events += self.state.part({**data, "id": ident, "sessionID": row[2], "messageID": row[3]},
                                              now if now is not None else time.time(), final)
                if len(self.seen_rows) > 400000:
                    self.seen_rows.clear()
        except (sqlite3.Error, ValueError, TypeError, OverflowError):
            return events
        finally:
            connection.close()
        self.marks[name] = marks
        return marks if marks_only else events

    def changed_files(self, parts, depth):
        """{relative path: stat} of the JSON files under storage/PARTS changed since the start."""
        since_ns = int(self.since * 1e9) - 5 * 10 ** 9 if self.since else 0
        found = {}
        try:
            top = open_dir(self.home, OPENCODE_DATA + ["storage"] + parts)
        except OSError:
            return found
        try:
            with os.scandir(top) as entries:
                folders = []
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False) and entry.stat(follow_symlinks=False).st_mtime_ns >= since_ns:
                            folders.append(entry.name)
                    except OSError:
                        continue
                    if len(folders) >= FILES_LIMIT:
                        break
        except OSError:
            folders = []
        finally:
            os.close(top)
        for folder in sorted(folders):
            for relative, info in regular_files(self.home, OPENCODE_DATA + ["storage"] + parts + [folder],
                                                lambda r: r.endswith(".json") and "/" not in r, lambda r: False,
                                                limit=2000).items():
                if info.st_mtime_ns >= since_ns:
                    found[f"{folder}/{relative}"] = info
        return found

    def read_files(self, now, final):
        """The JSON files of OpenCode before v1.2.0 (storage/session/PROJECT/ID.json, message/SESSION/ID.json,
        part/MESSAGE/ID.json): those written since the start, each again when it changed."""
        events = []
        for kind, parts in (("session", ["session"]), ("message", ["message"]), ("part", ["part"])):
            for relative, info in self.changed_files(parts, 2).items():
                key = (kind, relative)
                if self.files.get(key) == (info.st_mtime_ns, info.st_size):
                    continue
                self.files[key] = (info.st_mtime_ns, info.st_size)
                data = read_small(self.home, "/".join(OPENCODE_DATA + ["storage"] + parts + [relative]))
                value = json_object(data) if data else None
                if value is None:
                    continue
                if kind == "session":
                    self.state.session(value)
                elif kind == "message":
                    events += self.state.message(value, final)
                else:
                    events += self.state.part(value, now, final)
        return events


def opencode_source(home, from_start=False):
    return OpenCodeSource(home, from_start)


# -- sandbox-ai's own logs --
