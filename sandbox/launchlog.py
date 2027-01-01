"""The launcher's own log: what a start (or another command of sandbox-ai) was asked, what it decided and why, which
outside commands it ran (podman, ssh, git, a build), how long they took and how they ended.

  $XDG_STATE_HOME/sandbox-ai/launcher.log    (~/.local/state/sandbox-ai/launcher.log)

One line each: "TIME PID LEVEL AREA: MESSAGE". INFO, WARNING and ERROR lines are always written (a start writes a few);
DEBUG lines - every outside command, every background check, every error a fallback takes over - only with
SANDBOX_AI_DEBUG=1 in the environment, and the launcher (agent_sandbox.py) then says each line on its standard error
too, so a session's supervisor.log has them as well. The log is rotated: past LIMIT bytes it becomes launcher.log.1
(KEEP files are kept). The same line said again within REPEAT_WINDOW seconds is written once, then
"(said N more times)". A state (changed(): a session's status, a host reached) is said once per change across
processes - launcher.states.json beside the log keeps the last of each (STATES_KEPT) - since the app polls a command
every few seconds, each a process of its own.

Nothing secret is written: each line passes redact() - progress.scrub's patterns for tokens, keys and passwords (and
in the launcher the proxy's, runtime.redact_text), the values of secret options and NAME=VALUE pairs with a secret
NAME (command_line), and the values given to secret(). A failure to write the log never fails what is logged.

Loaded once per process, as sys.modules["sandbox_ai_launchlog"] (load(); the modules that log have the same few lines,
since each is loaded by its path): every module that logs shares this one. Standard library only.
"""
import contextlib
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import sys
import threading
import time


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
NAME = "sandbox_ai_launchlog"  # its name in sys.modules: one per process
DEBUG_VARIABLE = "SANDBOX_AI_DEBUG"
LIMIT = 2 << 20  # bytes of launcher.log before it is rotated
KEEP = 3         # launcher.log.1 ... launcher.log.KEEP
LINE_LIMIT = 4000  # characters of one message
TAIL_LIMIT = 600   # characters of a command's error output kept in its line
REPEAT_WINDOW = 60  # seconds: the same line said again within them is counted, not written (then once more)
SLOW_SECONDS = 10  # an outside command (run()) still running after them is said once while it runs
# The states changed() keeps across processes (launcher.states.json). Past STATES_KEPT of them those said more than
# STATES_AGE ago are dropped, the oldest first (starts deleted since, hosts removed); one said since stays - with more
# starts, hosts and images than STATES_KEPT, dropping the oldest for each new one dropped a state still polled, which
# was said again at the next poll and dropped the next: every state at every poll (1010 kept starts: 1010 lines in
# launcher.log and 1010 rewrites of the file for each `sandbox-ai list`). Never more than STATES_MOST, whatever
# their age.
STATES_KEPT = 1000
STATES_AGE = 30 * 86400
STATES_MOST = 20000
LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40}
# Options whose value is secret (the value after them, or after "="), and names of NAME=VALUE pairs that are.
SECRET_OPTIONS = LazyRegex(r"^--?[a-z0-9-]*(?:token|secret|password|passwd|api-?key|apikey|credential|auth-key"
                            r"|private-key|passphrase)[a-z0-9-]*$", re.I)
SECRET_NAME = LazyRegex(r"(?:token|secret|passw|api_?key|apikey|credential|auth|cookie|private|signature|session"
                         r"|passphrase)", re.I)
# A [secret] of this module's own that stands as a whole value (after a space or "=", before a space, the end or one
# of ":,;" and a space): not a value for the redaction functions that run after it (redact).
OWN_PLACEHOLDER = LazyRegex(r"((?<![^\s=])\[secret\](?=[:,;]?(?:\s|$)))")
# An HTTP credential (Authorization: Bearer X, Basic X, token X): before progress.scrub, which masks the scheme only.
BEARER = LazyRegex(r"\b(Bearer|Basic|token)\s+[A-Za-z0-9._~+/=-]{8,}", re.I)

_lock = threading.RLock()
_secrets = set()
_redactor = None
_last = {"key": None, "repeats": 0}
_states = {}
# launcher.states.json as this process last read or wrote it; "stamp": the file's (_stamp) when what was read is still
# what it holds unless the stamp changed (_known_now), else None
_read = {"path": None, "raw": None, "known": {}, "stamp": None}
# A file modified this many nanoseconds or less before it was read may be modified again without a new mtime (a
# filesystem's timestamps are that coarse: FAT 2 s, HFS+ 1 s, ext4 a few ms): its stamp is not trusted (_known_now).
STAMP_SLACK = 2_000_000_000
_to_stderr = {"on": False}
_local = threading.local()  # .relaying: lines said on another process' behalf (relayed())


def load():
    """This module, once per process: the copy every module of sandbox-ai logs through (its secrets, its collapsing of
    repeated lines and its state changes are shared)."""
    loaded = sys.modules.get(NAME)
    if loaded is None:
        spec = importlib.util.spec_from_file_location(NAME, HERE / "launchlog.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        with _lock:
            loaded = sys.modules.setdefault(NAME, made)
    return loaded


def path():
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "launcher.log"


_states_path_made = (None, None, None)  # (XDG_STATE_HOME, HOME, the path they gave): a listing asks it per session


def states_path():
    """Where changed() keeps the states it logged, for every process: the app's polls are a process each, and a
    state said by one poll is not said again by the next."""
    global _states_path_made
    base, home = os.environ.get("XDG_STATE_HOME"), os.environ.get("HOME")
    made = _states_path_made
    if made[0] == base and made[1] == home and made[2] is not None:
        return made[2]
    found = path().with_name("launcher.states.json")
    _states_path_made = (base, home, found)
    return found


def debugging():
    """SANDBOX_AI_DEBUG is on (1, true, yes, on): DEBUG lines are written too."""
    return os.environ.get(DEBUG_VARIABLE, "").strip().lower() in ("1", "true", "yes", "on")


NOTES_VARIABLE = "SANDBOX_AI_NOTES"


def notes_shown(environ=None):
    """Whether a note of an action that worked is shown (note()): in debug mode only - `sandbox-ai --debug`,
    SANDBOX_AI_DEBUG on - or when a front end asks for them in its own debug mode (SANDBOX_AI_NOTES on: the app's
    debug setting, the web page's Debug mode)."""
    environ = os.environ if environ is None else environ
    return any(str(environ.get(name, "")).strip().lower() in ("1", "true", "yes", "on")
               for name in (DEBUG_VARIABLE, NOTES_VARIABLE))


def note(text, say=None, level="INFO", area="note"):
    """A note of an action that worked (user 2026-12-28: "nur noch wenn es fehler oder probleme gibt"): a risk you
    chose and what it means ("the agent can change...", "read-only is the safer choice"), where to look ("the agent's
    intro lists..."), a side remark of what was kept or taken. Always written to launcher.log (LEVEL, AREA); said -
    SAY(text), default: standard error - only when notes_shown(). Errors, refusals, problems that need you, questions
    and the one result line of the action are never notes: they are said as before. True when it was said."""
    log(level, area, str(text).strip())
    if not notes_shown():
        return False
    if say is None:
        print(text, file=sys.stderr)
    else:
        say(text)
    return True


def noter(say=None, level="INFO", area="note"):
    """note() as a function of the text alone, with SAY, LEVEL and AREA given now."""
    return lambda text: note(text, say, level, area)


def to_stderr(on=True):
    """With SANDBOX_AI_DEBUG on, every line is said on standard error as well ("agent-sandbox: debug: ..."): the
    launcher turns this on, so its terminal and a session's supervisor.log carry them."""
    _to_stderr["on"] = bool(on)


def set_redactor(function):
    """FUNCTION(text) -> text: the proxy's redaction (runtime.redact_text), handed over by the launcher, which has
    runtime.py loaded already (a listing the app polls never loads it: progress.scrub's patterns hold meanwhile)."""
    global _redactor
    _redactor = function


def secret(*values):
    """VALUES never appear in a line (replaced by [secret]); empty and very short values are ignored."""
    with _lock:
        _secrets.update(str(value) for value in values if value and len(str(value)) >= 4)


_scrub = {}


def scrubber():
    """progress.scrub (credentials in NAME=VALUE and NAME: VALUE, URL passwords, tokens of the usual forms): a small
    module, loaded once."""
    if "function" not in _scrub:
        try:
            spec = importlib.util.spec_from_file_location("sandbox_ai_progress_for_log", HERE / "progress.py")
            progress = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(progress)
            _scrub["function"] = progress.scrub
        except Exception:  # noqa: BLE001 - the values given to secret() and the launcher's redaction still hold
            _scrub["function"] = lambda text: text
    return _scrub["function"]


def redact(text):
    """TEXT without the values given to secret(), progress.scrub's matches and (in the launcher) the proxy's."""
    text = str(text)
    with _lock:
        values = sorted(_secrets, key=len, reverse=True)
    for value in values:
        if value in text:
            text = text.replace(value, "[secret]")
    text = BEARER.sub(r"\1 [secret]", text)
    for function in (_redactor, scrubber()):
        if function is not None:
            try:  # (around a [secret] that is a whole value: the proxy's took "--token [secret]:" for the token, the
                # colon with it; one inside a longer word stays in its word, all of which is redacted as before)
                text = "".join(part if index % 2 else function(part)
                               for index, part in enumerate(OWN_PLACEHOLDER.split(text)))
            except Exception:  # noqa: BLE001 - never fail what is logged
                pass
    return text


def printable(text):
    """TEXT on one line: control and other non-printable characters escaped (a newline as \\n)."""
    return "".join(c if c.isprintable() else "\\n" if c == "\n" else f"\\x{ord(c):02x}" if ord(c) < 256
                   else f"\\u{ord(c):04x}" for c in str(text))


def command_line(argv):
    """ARGV as a shell would read it, the values of secret options (--git-token-file is a path, kept; --token X,
    --password=X are not) and of NAME=VALUE pairs with a secret NAME replaced by [secret]."""
    shown, hide = [], False
    for token in (str(part) for part in argv):
        if hide:
            shown.append("[secret]")
            hide = False
            continue
        option, equals, value = token.partition("=")
        if token.startswith("-") and SECRET_OPTIONS.match(option) and not option.endswith("-file"):
            if equals:
                shown.append(f"{shlex.quote(option)}=[secret]")
            else:
                shown.append(shlex.quote(token))
                hide = True
            continue
        if equals and not token.startswith("-") and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", option) and \
                SECRET_NAME.search(option):
            shown.append(f"{option}=[secret]")
            continue
        shown.append(shlex.quote(token))
    return " ".join(shown)


def tail(text, limit=TAIL_LIMIT):
    """The end of TEXT (a command's error output), at most LIMIT characters, without blank lines."""
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    lines = [line.rstrip() for line in str(text or "").strip().splitlines() if line.strip()]
    joined = " | ".join(lines)
    return joined if len(joined) <= limit else "..." + joined[-limit:]


def _write(line):
    target = path()
    try:
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            if target.stat().st_size >= LIMIT:
                _rotate(target)
        except FileNotFoundError:
            pass
        fd = os.open(target, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
        try:
            os.write(fd, line.encode("utf-8", "replace"))
        finally:
            os.close(fd)
    except OSError:
        pass  # a full disk, a read-only HOME: what is logged goes on


def _rotate(target):
    """launcher.log -> .1 -> ... -> .KEEP, under a lock (another process may rotate at the same time: the size is
    asked again under it)."""
    lock = os.open(target.with_name(target.name + ".lock"), os.O_WRONLY | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            if target.stat().st_size < LIMIT:
                return
        except FileNotFoundError:
            return
        for number in range(KEEP - 1, 0, -1):
            with contextlib.suppress(FileNotFoundError):
                os.replace(target.with_name(f"{target.name}.{number}"), target.with_name(f"{target.name}.{number + 1}"))
        os.replace(target, target.with_name(target.name + ".1"))
    finally:
        os.close(lock)


def _line(level, area, message):
    now = time.time()
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)) + f".{int(now % 1 * 1000):03d}"
    return f"{stamp} {os.getpid()} {level:<7} {area}: {message}\n"


def exception_text(exc):
    """EXC as "Type: text". A subprocess error's own text repeats its whole command (secret option values included,
    as a Python list the patterns do not see): only its type, exit status or timeout and the tail of its output."""
    if hasattr(exc, "cmd"):
        status = f"exit status {exc.returncode}" if getattr(exc, "returncode", None) is not None else \
            f"no answer within {exc.timeout} s" if getattr(exc, "timeout", None) is not None else ""
        output = tail(getattr(exc, "stderr", None) or getattr(exc, "output", None) or "")
        return f"{type(exc).__name__}" + (f": {status}" if status else "") + (f"; error output: {output}" if output
                                                                              else "")
    # A text of many lines (a session's start error quotes the end of its supervisor.log): its first line and its
    # last EXCEPTION_LINES. The first line's own hint ("  -> the network needs pasta: ...", right after it) is the
    # cause, kept with it: the lines of what fixes it, which follow since 0.2.87, would push it out.
    lines = [line.rstrip() for line in str(exc).splitlines() if line.strip()]
    head = 1
    while head < len(lines) and lines[head].lstrip().startswith("-> "):
        head += 1
    if len(lines) > head + EXCEPTION_LINES:
        lines = [*lines[:head], "...", *lines[-EXCEPTION_LINES:]]
    return f"{type(exc).__name__}: " + " | ".join(lines)


EXCEPTION_LINES = 3  # lines of a long exception text kept after its first


def log(level, area, message, exc=None, collapse=True):
    """One line at LEVEL (DEBUG, INFO, WARNING, ERROR) from AREA (start, image, session, mcp, ...): MESSAGE, and EXC (an
    exception) as its type and text. DEBUG lines only with SANDBOX_AI_DEBUG on. Never raises. COLLAPSE: the same
    line said again at once is counted, not written (not for changed(): a state said again has changed meanwhile,
    perhaps by another process)."""
    try:
        level = level.upper()
        debug = debugging()
        if LEVELS.get(level, 20) < 20 and not debug:
            return
        if exc is not None:
            message = f"{message}: {exception_text(exc)}"
        message = printable(redact(message))
        if len(message) > LINE_LIMIT:
            message = message[:LINE_LIMIT] + "..."
        with _lock:
            key, now = (level, area, message, str(path())), time.monotonic()
            if collapse and key == _last["key"] and now - _last.get("since", now) < REPEAT_WINDOW:
                _last["repeats"] += 1
                return
            if _last["repeats"]:
                _write(_line(_last["key"][0], _last["key"][1], f"(said {_last['repeats']} more times)"))
            _last.update(key=key, repeats=0, since=now)
            _write(_line(level, area, message))
        if debug and _to_stderr["on"]:
            with contextlib.suppress(Exception):
                print(f"agent-sandbox: debug: {level.lower()} {area}: {message}", file=sys.stderr, flush=True)
    except Exception:  # noqa: BLE001 - never fail what is logged
        pass


def debug(area, message, exc=None):
    log("DEBUG", area, message, exc)


def info(area, message, exc=None):
    log("INFO", area, message, exc)


def warning(area, message, exc=None):
    log("WARNING", area, message, exc)


def error(area, message, exc=None):
    log("ERROR", area, message, exc)


def catch_threads(area="thread"):
    """A thread of this process that ends by an exception nobody caught - a watch, a poller, a relay of the launcher
    or of the web service - leaves an ERROR line (its name, the exception, the place it was raised) besides the
    traceback on standard error, which nobody may read (a session's supervisor, a service in the background): it
    ended silently before. Once per process; the hook before it still runs."""
    with _lock:
        if getattr(threading.excepthook, "_sandbox_ai", False):
            return
        before = threading.excepthook

        def hook(args):
            if args.exc_type is not SystemExit:
                try:
                    frames = traceback_frames(args.exc_traceback)
                    where = f" at {frames}" if frames else ""
                    name = args.thread.name if args.thread is not None else "?"
                    log("ERROR", area, f"the thread {name} ended by an error{where}", args.exc_value)
                except Exception:  # noqa: BLE001 - never fail what is logged
                    pass
            before(args)
        hook._sandbox_ai = True
        threading.excepthook = hook


def traceback_frames(tb):
    """"FILE:LINE in FUNCTION" of the innermost frame of TB, "" without one."""
    import traceback
    frames = traceback.extract_tb(tb) if tb is not None else []
    if not frames:
        return ""
    last = frames[-1]
    return f"{os.path.basename(last.filename)}:{last.lineno} in {last.name}"


def forget_states():
    """What changed() remembers, forgotten (a test begins anew)."""
    with _lock:
        _states.clear()
        _last["key"], _last["repeats"] = None, 0
        _read["stamp"] = None
        with contextlib.suppress(OSError):
            states_path().unlink()


def _state_key(key):
    return json.dumps(key, default=str)


def _state_value(state):
    return json.loads(json.dumps(state, default=str))


@contextlib.contextmanager
def _states_file():
    """{key: {"v": state, "t": time}} of launcher.states.json, under its lock; written back when the block changed
    it (beyond STATES_KEPT without the old ones: STATES_AGE, STATES_MOST). OSError when it cannot be locked (this
    process' own states then)."""
    target = states_path()
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = os.open(target.with_name(target.name + ".lock"), os.O_WRONLY | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        raw, stamp, reading = None, None, time.time_ns()
        try:
            with open(target, "rb") as stream:
                info = os.fstat(stream.fileno())
                raw = stream.read()
            # (the stamp of the file read - never one taken after it: another file may be in its place by then)
            stamp = _stamp(info) if info.st_mtime_ns < reading - STAMP_SLACK else None
        except OSError:
            raw = None
        # Parsed once for the same bytes (_read: this process' last reading of this file): a listing asks every
        # start's status, each of them a changed() - the whole file was parsed again for each start (1000 starts:
        # 68 KB of JSON 1000 times, half of `sandbox-ai list`'s time). The entries are never changed in place.
        if raw is not None and _read["path"] == str(target) and _read["raw"] == raw:
            known = dict(_read["known"])
        else:
            try:
                known = json.loads(raw.decode()) if raw is not None else {}
            except (ValueError, RecursionError):
                known = {}
            known = known if isinstance(known, dict) else {}
            _read.update(path=str(target), raw=raw, known=dict(known))
        _read["stamp"] = stamp if raw is not None else None
        before = dict(known)
        yield known
        if known != before:
            if len(known) > STATES_KEPT:
                def said(name):
                    when = known[name].get("t", 0) if isinstance(known[name], dict) else 0
                    return when if isinstance(when, (int, float)) and not isinstance(when, bool) else 0
                oldest, aged = sorted(known, key=said), time.time() - STATES_AGE
                for name in oldest[:len(known) - STATES_KEPT]:
                    if said(name) < aged or len(known) > STATES_MOST:
                        del known[name]
            fresh = target.with_name(f"{target.name}.{os.getpid()}.new")
            written = json.dumps(known).encode()
            fd = os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
            try:
                done = 0
                while done < len(written):  # (a full disk writes part of it: never renamed into place half done)
                    done += os.write(fd, written[done:])
            except BaseException:
                os.close(fd)
                with contextlib.suppress(OSError):
                    os.unlink(fresh)  # (one left per polling process on a full disk)
                raise
            os.close(fd)
            os.replace(fresh, target)
            _read.update(path=str(target), raw=written, known=dict(known), stamp=None)  # (just written: not trusted)
    finally:
        os.close(lock)


def _stamp(info):
    """What tells one launcher.states.json from another (or from itself rewritten): device, inode, size, the times
    of its last modification and change."""
    import stat
    if not stat.S_ISREG(info.st_mode):
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _known_now():
    """The states of launcher.states.json as this process read them last, without its lock and without reading it,
    when the file is still the one read (its _stamp the same, and it was older than STAMP_SLACK when read); else
    None. A listing asks each start's status every few seconds, each a changed() of a state that stays the same:
    the file was locked, read and compared for each start (100 starts: 100 locked reads per look, a third of it)."""
    stamp = _read["stamp"]
    if stamp is None:
        return None
    target = states_path()
    if _read["path"] != str(target):
        return None
    try:
        if _stamp(os.stat(target)) != stamp:
            return None
    except OSError:
        return None
    return _read["known"]


def changed(key, state, area, message, level="INFO"):
    """MESSAGE at LEVEL once STATE of KEY (a session's status, an image's presence ...) differs from the one logged
    before - by this process or by another (launcher.states.json: the app polls a command every few seconds, each a
    process of its own, and each said "q1: running" again); True when it was logged. The same state polled again
    says nothing. MESSAGE None: the state is noted only."""
    name, value = _state_key(key), _state_value(state)
    with _lock:
        known = _known_now()
        entry = known.get(name) if known is not None else None
        if isinstance(entry, dict) and entry.get("v", object()) == value:  # (as said: the file unchanged since)
            _states[key] = value
            return False
        try:
            with _states_file() as known:
                entry = known.get(name)
                if isinstance(entry, dict) and entry.get("v", object()) == value:
                    _states[key] = value
                    return False
                known[name] = {"v": value, "t": int(time.time())}
        except Exception:  # noqa: BLE001 - no state file (a read-only HOME): this process' own memory
            if _states.get(key, object()) == value:
                return False
        _states[key] = value
    if message is not None:
        log(level, area, message, collapse=False)
    return True


def state(key, default=None):
    """The state of KEY changed() noted last, here or in another process (DEFAULT when none was)."""
    with _lock:
        known = _known_now()
        if known is not None:  # (the file unchanged since it was read: what it holds, without its lock)
            entry = known.get(_state_key(key))
            return entry["v"] if isinstance(entry, dict) and "v" in entry else _states.get(key, default)
        try:
            with _states_file() as known:
                entry = known.get(_state_key(key))
                if isinstance(entry, dict) and "v" in entry:
                    return entry["v"]
        except Exception:  # noqa: BLE001 - this process' own memory
            pass
        return _states.get(key, default)


@contextlib.contextmanager
def relayed():
    """What this thread says meanwhile is said on another process' behalf (a session's supervisor's lines, which it
    logged itself): the terminal shows it, launcher.log does not get it twice (relaying())."""
    before = getattr(_local, "relaying", False)
    _local.relaying = True
    try:
        yield
    finally:
        _local.relaying = before


def relaying():
    return getattr(_local, "relaying", False)


def flush():
    """The pending "(said N more times)" of the last line, written now."""
    with _lock:
        if _last["repeats"]:
            _write(_line(_last["key"][0], _last["key"][1], f"(said {_last['repeats']} more times)"))
        _last["key"], _last["repeats"] = None, 0


def ran(area, what, argv, started, returncode=None, stderr=None, exc=None, ok=(0,)):
    """The line of an outside command that ran: WHAT it was for, its command line (command_line), how long it took
    since STARTED (time.monotonic()) and how it ended - its exit status and the tail of its error output, or the
    exception EXC that kept it from running or finishing. DEBUG when it succeeded (an exit status in OK), else
    WARNING."""
    seconds = time.monotonic() - started
    text = f"{what}: {command_line(argv)} ({seconds:.1f} s)"
    if exc is not None:
        log("WARNING", area, f"{text} failed", exc)
    elif returncode in ok:
        log("DEBUG", area, f"{text}: exit status {returncode}")
    else:
        end = tail(stderr) if stderr else ""
        log("WARNING", area, f"{text}: exit status {returncode}" + (f"; error output: {end}" if end else ""))


def run(area, what, argv, runner=None, ok=(0,), **kwargs):
    """subprocess.run(ARGV, **KWARGS) - its result or its exception unchanged - with its line (ran()). RUNNER: another
    run function of the same signature (a test's)."""
    import subprocess
    runner = runner or subprocess.run
    started = time.monotonic()
    # A command that hangs (Podman waiting for a lock, a pull, SSH) is said while it runs, once: else nothing in the
    # log tells what a slow start waits for until it ends.
    slow = threading.Timer(SLOW_SECONDS, lambda: log("INFO", area, f"still running after {SLOW_SECONDS} s: {what}: "
                                                                   f"{command_line(argv)}"))
    slow.daemon = True
    slow.start()
    try:
        result = runner(argv, **kwargs)
    except Exception as exc:
        ran(area, what, argv, started, exc=exc)
        raise
    finally:
        slow.cancel()
    ran(area, what, argv, started, returncode=getattr(result, "returncode", None),
        stderr=getattr(result, "stderr", None) if not isinstance(getattr(result, "stderr", None), int) else None,
        ok=ok)
    return result
