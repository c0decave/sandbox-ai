"""The app's log (app.log when it runs in the background, else the terminal): every entry says when, where and in
which versions. An exception in a slot or a thread is written as one entry with the component that raised it
(module.Class.function, file and line of the innermost frame of the app's own code) and the place Qt or the thread
delivered it; Qt's own warnings get the same header. The app goes on after an error, as before."""
import datetime
import faulthandler
import os
from pathlib import Path
import platform
import re
import sys
import threading
import time
import traceback

APP_PACKAGE = "sandbox_ai_app"
LOG_LIMIT, LOG_KEEP = 5 << 20, 3  # app.log is rotated at 5 MiB, app.log.1 ... app.log.3 kept
_versions = {}
_installed = False
_debug = False
_file = None  # the app's own log file, when standard error is not it already
_path = None  # where _file was opened (rotated there again while the app runs: keep_rotated)
_rotating = threading.Lock()
# The log window (logview.LogHub) and anything else that wants every entry: called with one dict per entry
# ({"time", "level", "where", "message"}), from whichever thread logged it (the hub hands it to the GUI thread).
_listeners = []
_debug_wanted = False  # the log window shows debug entries: debug() hands them to the listeners, not to the files
LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "FATAL")


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="milliseconds")


def versions():
    """{name: version} of the app, sandbox-ai, Python and Qt (what is known; read once)."""
    if "app" not in _versions:  # sandbox-ai's may be known first
        from . import __version__
        _versions["app"] = __version__
        try:
            import PySide6
            from PySide6 import QtCore
            _versions["pyside"], _versions["qt"] = PySide6.__version__, QtCore.qVersion()
        except Exception:  # noqa: BLE001 - a log line must never fail
            pass
        _versions["python"] = platform.python_version()
    return dict(_versions)


def set_sandbox_ai(version, home=None):
    """sandbox-ai's version (and its folder) once the app knows it."""
    _versions["sandbox-ai"] = str(version)
    if home:
        _versions["sandbox-ai home"] = str(home)


def frame_name(frame_summary, frame=None):
    """module.Class.function of one frame (the class from the frame's self or cls, where there is one)."""
    module = os.path.splitext(os.path.basename(frame_summary.filename))[0]
    owner = None
    if frame is not None:
        holder = frame.f_locals.get("self", frame.f_locals.get("cls"))
        if holder is not None:
            owner = holder.__name__ if isinstance(holder, type) else type(holder).__name__
    return ".".join(part for part in (module, owner, frame_summary.name) if part)


def component(tb):
    """(name, "file:line") of the innermost frame of the app's own code in TB, else of the innermost frame."""
    frames = list(traceback.walk_tb(tb))
    if not frames:
        return "unknown", "?"
    chosen = frames[-1]
    for frame, line in reversed(frames):
        if f"{os.sep}{APP_PACKAGE}{os.sep}" in frame.f_code.co_filename:
            chosen = (frame, line)
            break
    frame, line = chosen
    summary = traceback.FrameSummary(frame.f_code.co_filename, line, frame.f_code.co_name, lookup_line=False)
    return frame_name(summary, frame), f"{os.path.basename(frame.f_code.co_filename)}:{line}"


def header(level, where, thread=None):
    known = versions()
    tail = ", ".join(f"{name} {value}" for name, value in known.items() if name != "sandbox-ai home")
    return (f"{now()} {level} [{where}] pid {os.getpid()}, thread {thread or threading.current_thread().name}"
            f"{', ' + tail if tail else ''}")


def entry(exc_type, exc, tb, delivered=None, thread=None):
    """The log entry of one exception: a header line, the exception, the traceback, indented."""
    name, place = component(tb)
    lines = [header("ERROR", name, thread) + f" at {place}" + (f" (delivered by {delivered})" if delivered else "")]
    lines.append(f"  {exc_type.__name__}: {safe_message(exc)}")
    shown = "".join(traceback.format_exception(exc_type, exc, tb))
    # What the exceptions of the chain say may quote a credential (a failed command's text is its whole argv, the value
    # of --token in it; a login's error the header it was refused for): each text is replaced by its masked form. The
    # traceback's own lines (source code) are left as they are.
    seen, chained = set(), exc
    while chained is not None and id(chained) not in seen and len(seen) < 8:
        seen.add(id(chained))
        raw, safe = str(chained), safe_message(chained)
        if raw and raw != safe:
            shown = shown.replace(raw, safe)
        chained = chained.__cause__ or chained.__context__
    for text in [shown]:
        lines += ["  | " + line for line in text.rstrip("\n").split("\n")]
    return "\n".join(lines) + "\n"


def safe_message(exc):
    """The text of the exception EXC for a log: a failed command (subprocess's errors hold the whole argv) as its masked
    command line, its status and the masked tail of its output; any other text with what looks like a credential
    masked (backstop)."""
    if hasattr(exc, "cmd"):
        status = f", exit status {exc.returncode}" if getattr(exc, "returncode", None) is not None else \
            f", no answer within {exc.timeout} s" if getattr(exc, "timeout", None) is not None else ""
        output = getattr(exc, "stderr", None) or getattr(exc, "output", None) or ""
        if isinstance(output, bytes):
            output = output.decode("utf-8", "replace")
        error = tail(output, lines=3, limit=400) if str(output).strip() else ""
        cmd = exc.cmd if isinstance(exc.cmd, (list, tuple)) else str(exc.cmd).split()
        return f"command {argv_text(cmd)}{status}" + (f"; error output: {error}" if error else "")
    return backstop(str(exc))


def log_path(environ=None):
    """~/.local/state/sandbox-ai/app.log (XDG_STATE_HOME), the same file the launcher script writes to."""
    environ = os.environ if environ is None else environ
    return Path(environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "sandbox-ai" / "app.log"


def rotate(path, limit=LOG_LIMIT, keep=LOG_KEEP):
    """app.log -> app.log.1 ... (the oldest dropped) once it is larger than LIMIT."""
    try:
        if path.stat().st_size <= limit:
            return
    except OSError:
        return
    for index in range(keep, 0, -1):
        older = path.with_name(f"{path.name}.{index}")
        newer = path.with_name(f"{path.name}.{index - 1}") if index > 1 else path
        try:
            os.replace(newer, older)
        except OSError:
            pass


def open_log(path=None):
    """The app's own log file (append, mode 0600, never through a link), or None. Not opened when standard error
    already is that file (the launcher script started the app in the background into it)."""
    path = path or log_path()
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        rotate(path)
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except OSError:
        return None
    try:
        mine, err = os.fstat(fd), os.fstat(sys.stderr.fileno())
        if (mine.st_dev, mine.st_ino) == (err.st_dev, err.st_ino):
            os.close(fd)
            return None
    except (OSError, ValueError, AttributeError):
        pass
    return os.fdopen(fd, "a", buffering=1, encoding="utf-8", errors="replace")


def add_listener(function):
    """FUNCTION(entry) for every later entry (see _listeners); returns FUNCTION (to remove it again)."""
    if function not in _listeners:
        _listeners.append(function)
    return function


def remove_listener(function):
    if function in _listeners:
        _listeners.remove(function)


def want_debug(on):
    """The log window shows debug entries (ON) or not: debug() is a no-op unless someone wants them."""
    global _debug_wanted
    _debug_wanted = bool(on)


def notify(level, where, message):
    """Hand one entry to the listeners; never fails (a log line must never end the app)."""
    if not _listeners:
        return
    entry = {"time": now(), "level": level, "where": where, "message": str(message)}
    for function in list(_listeners):
        try:
            function(entry)
        except Exception:  # noqa: BLE001 - a listener that fails (a closed log window) never fails the entry
            pass


def to_terminal():
    """Debug lines go to a terminal (standard error a TTY) only with SANDBOX_AI_APP_DEBUG=all: in the terminal they
    drowned everything else (every background read of every page, twice a second). The log file and the log window
    always get them in debug mode."""
    if os.environ.get("SANDBOX_AI_APP_DEBUG") == "all":
        return True
    try:
        return not sys.stderr.isatty()
    except (AttributeError, ValueError, OSError):
        return True


LEVEL_NAMES = {"WARN": "WARNING", "ERR": "ERROR", "CRITICAL": "ERROR"}
REPEAT_WINDOW = 600.0  # seconds: the same entry again within them is counted, not written (see _repeated)
_repeat_lock = threading.Lock()
_repeat = {"key": None, "count": 0, "since": 0.0}  # the entry written last, and how often it came again since


def _repeated(level, where, message):
    """True when this entry is the one written last (same level, place and text) within REPEAT_WINDOW: it is counted
    instead of written - a background re-check that said the same every few seconds filled the log with one line.
    The count is written before the next other entry (or this one again once the window is over): "came N more
    times"."""
    key, moment = (level, where, str(message)), time.monotonic()
    with _repeat_lock:
        if key == _repeat["key"] and moment - _repeat["since"] < REPEAT_WINDOW:
            _repeat["count"] += 1
            return True
        previous, count, since = _repeat["key"], _repeat["count"], _repeat["since"]
        _repeat.update(key=key, count=0, since=moment)
    if previous is not None and count:
        first = previous[2].splitlines()[0][:160] if previous[2] else ""
        line = f"(the entry before came {count} more time{'s' if count != 1 else ''} in {moment - since:.0f} s: " \
               f"{first})"
        if previous[0] == "DEBUG":
            if debugging():
                write_debug(f"{header('DEBUG', previous[1])}\n  {line}\n")
        else:
            write(f"{header(previous[0], previous[1])}\n  {line}\n")
        notify(previous[0], previous[1], line)
    return False


def log(level, where, message):
    """One entry of LEVEL (DEBUG, INFO, WARNING, ERROR; WARN is WARNING) from WHERE (a component, e.g. "board"): into
    the log (standard error and the app's log file) and the log window. The same entry right after it again is
    counted, not written again (_repeated)."""
    level = str(level).upper()
    level = level if level in LEVELS else LEVEL_NAMES.get(level, "INFO")
    if level == "DEBUG" and not debugging() and not _debug_wanted:
        return
    message = backstop(message)
    if _repeated(level, where, message):
        return
    text = f"{header(level, where)}\n  " + "\n  ".join(str(message).split("\n")) + "\n"
    if level == "DEBUG":
        if debugging():
            write_debug(text)
    else:
        write(text)
    notify(level, where, message)


def write_debug(text):
    """A debug line: into app.log, and onto standard error only where that is no terminal (or --debug=all)."""
    if to_terminal():
        write(text)
    elif _file is not None:
        write(text, _file)


def write(text, stream=None):
    targets = [stream] if stream is not None else [sys.stderr, _file]
    for target in targets:
        if target is None:
            continue
        try:
            target.write(text)
            target.flush()
        except Exception:  # noqa: BLE001 - nowhere left to report it
            pass
    if _file is not None and (stream is None or stream is _file):
        keep_rotated()


def keep_rotated():
    """app.log rotated again once the file this app writes is larger than LOG_LIMIT, as at a start: an app that runs
    for weeks (in the tray; debug lines, an error repeated every second) never fills the disk with it. Each app
    rotates by the size of its own file, so a second app writing the same log is bounded too. Never raises."""
    global _file
    stream = _file
    try:
        if stream is None or _path is None or os.fstat(stream.fileno()).st_size <= LOG_LIMIT:
            return
    except (OSError, ValueError):
        return
    with _rotating:
        if _file is not stream:  # rotated by another thread meanwhile
            return
        try:
            rotate(_path, LOG_LIMIT, LOG_KEEP)
            fresh = open_log(_path)
        except Exception:  # noqa: BLE001 - a log must never end the app
            return
        if fresh is None:
            return
        _file = fresh
        if _installed:
            try:
                faulthandler.enable(file=fresh, all_threads=True)
            except (ValueError, OSError, AttributeError):
                pass
        try:
            stream.close()
        except Exception:  # noqa: BLE001 - the rotated file is closed as far as it can be
            pass


def set_debug(on):
    """Debug mode: page switches, theme changes, every background command with its time and outcome - into app.log
    and the log window. Also on with --debug or SANDBOX_AI_APP_DEBUG=1; SANDBOX_AI_APP_DEBUG=all (--debug=all) also
    on the terminal, with Qt's own debug messages and Chromium's."""
    global _debug
    _debug = bool(on)
    if on:
        os.environ.setdefault("SANDBOX_AI_APP_DEBUG", "1")
        # The commands of the app (and of its terminals) say their notes of what worked too: a risk you chose and
        # what it means, where to look, what was kept (launchlog.note) - shown in debug mode only (notes_shown).
        os.environ[NOTES_VARIABLE] = "1"
    else:
        os.environ.pop(NOTES_VARIABLE, None)


NOTES_VARIABLE = "SANDBOX_AI_NOTES"  # (launchlog.NOTES_VARIABLE: sandbox-ai's commands say their notes with it)


def debugging():
    return _debug or bool(os.environ.get("SANDBOX_AI_APP_DEBUG"))


def notes_shown():
    """Whether the launcher's notes of an action that worked (a risk you chose and what it means, where to look,
    what was kept) are shown: in debug mode only (user 2026-12-28: "nur noch wenn es fehler oder probleme gibt") -
    an older host says them always; they are left out then too. Errors, refusals, problems and questions are shown
    either way."""
    return debugging()


def debug_wanted():
    """True when a DEBUG entry goes anywhere (debug mode, or a log window showing debug entries): what is worked out
    only for one can be skipped otherwise."""
    return _debug_wanted or debugging()


def debug(event, **fields):
    """One DEBUG line (only in debug mode): EVENT and its FIELDS, the component that called it."""
    on = debugging()
    if not on and not _debug_wanted:
        return
    caller = sys._getframe(1)
    where = f"{os.path.splitext(os.path.basename(caller.f_code.co_filename))[0]}.{caller.f_code.co_name}"
    details = " ".join(f"{key}={value!r}" for key, value in fields.items())
    message = backstop(f"{event}{' ' + details if details else ''}")
    if on:
        write_debug(f"{header('DEBUG', where)}\n  {message}\n")
    notify("DEBUG", where, message)


# -- what a log line may say: never a secret --

# NAME=VALUE / NAME: VALUE of a credential, tokens of the usual forms, a password in a URL (as sandbox-ai's
# progress.py masks a build's output), a bearer token, and an option whose name says it carries one.
SECRET_SETTING = re.compile(r"(?i)\b([A-Za-z0-9_.-]*(?:token|secret|passw(?:or)?d|api[_-]?key|authorization|"
                            r"credential|private[_-]?key|cookie)[A-Za-z0-9_.-]*)(\s*[=:]\s*)"
                            r"(\"[^\"]*\"|'[^']*'|\S+)")
SECRET_TOKEN = re.compile(r"\b(?:hf_[A-Za-z0-9]{30,}|AIza[0-9A-Za-z_-]{35}|npm_[A-Za-z0-9]{36}|pypi-AgE[A-Za-z0-9_-]{50,}|[rs]k_live_[0-9A-Za-z]{20,}|"
                          r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{16,}|"
                          r"sk-[A-Za-z0-9_-]{16,}|xox[abprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|"
                          r"ya29\.[A-Za-z0-9_.-]{10,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,})")
URL_PASSWORD = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s/:@]+:)[^\s/@]+@")
BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}")
SECRET_OPTION = re.compile(r"(?i)^--?[A-Za-z0-9_.-]*(key|token|secret|passw|credential|auth|bearer|cookie)")
SECRET_RUN = re.compile(r"[A-Za-z0-9_\-+/=.]{32,}")
SECRET_PREFIXES = ("sk-", "ghp_", "gho_", "github_pat_", "glpat-", "xoxa-", "xoxb-", "xoxp-", "AKIA", "ya29.",
                   "hf_", "AIza", "npm_", "pypi-AgE", "sk_live_", "rk_live_")


def backstop(text):
    """TEXT with what is a credential by its shape masked (***): a token of the usual forms, a URL's password, a bearer
    or basic header. The writers of the log run it over every entry whatever the caller did - the second wall behind
    argv_text, tail and error_text (redact's NAME=VALUE rule is left to them: it would also mask "tokens: 5")."""
    text = str(text)
    text = URL_PASSWORD.sub(r"\1***@", text)
    text = BEARER.sub(lambda m: m[1] + " ***", text)
    return SECRET_TOKEN.sub("***", text)


def looks_secret(value):
    """A token by its look (as state.looks_secret): a well-known prefix, or a long run of letters and digits."""
    value = str(value)
    if value.startswith(SECRET_PREFIXES) and len(value) >= 12:
        return True
    return bool(SECRET_RUN.fullmatch(value)) and any(c.isdigit() for c in value) and \
        any(c.isalpha() for c in value) and not value.startswith("/")


def redact(text, secrets=()):
    """TEXT for a log line: every value of SECRETS and whatever looks like a credential masked (***), control
    characters escaped (line breaks and tabs kept)."""
    text = str(text)
    for secret in secrets or ():
        if secret and len(str(secret)) >= 4:
            text = text.replace(str(secret), "***")
    text = URL_PASSWORD.sub(r"\1***@", text)
    text = BEARER.sub(lambda m: m[1] + " ***", text)
    text = SECRET_SETTING.sub(lambda m: m[1] + m[2] + "***", text)
    text = SECRET_TOKEN.sub("***", text)
    if not text.replace("\n", "").replace("\t", "").isprintable():
        text = "".join(c if c in "\n\t" or c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256 else
                       f"\\u{ord(c):04x}" for c in text)
    return text


def argv_text(argv, limit=600):
    """A command line for a log line: the value of an option whose name says it is a secret (--token VALUE,
    --api-key=VALUE) and every argument that looks like a credential masked, the rest redact()ed; at most LIMIT
    characters (cut with "…")."""
    shown, skip = [], False
    for token in [str(t) for t in (argv or ())]:
        if skip:
            shown.append("***")
            skip = False
            continue
        name, equals, value = token.partition("=")
        if SECRET_OPTION.match(name):
            shown.append(f"{name}=***" if equals else token)
            skip = not equals
            continue
        if looks_secret(token):
            shown.append("***")
            continue
        if equals and looks_secret(value):
            shown.append(f"{name}=***")
            continue
        shown.append(token if token and not any(c in token for c in " \t'\"") else repr(token))
    text = redact(" ".join(shown))
    return text if len(text) <= limit else text[:limit - 1] + "…"


def tail(text, lines=6, limit=800):
    """The last LINES lines of TEXT (a command's error output) for a log line, redacted, at most LIMIT characters."""
    found = [line.rstrip() for line in str(text or "").strip().splitlines() if line.strip()]
    text = redact("\n".join(found[-lines:]))
    return text if len(text) <= limit else "…" + text[-(limit - 1):]


def error_text(exc, limit=500):
    """An exception (or a message) for a log line: its type and message, redacted, at most LIMIT characters."""
    text = redact(f"{type(exc).__name__}: {exc}" if isinstance(exc, BaseException) else exc)
    return text if len(text) <= limit else text[:limit - 1] + "…"


def swallowed(where, what, exc, level="DEBUG"):
    """An error the app goes on after (an `except` that returns a default): WHAT failed and the exception, at LEVEL
    (DEBUG; WARNING when the human's action fails because of it). Never raises."""
    try:
        log(level, where, f"{what}: {error_text(exc)}")
    except Exception:  # noqa: BLE001 - a log line must never fail
        pass


_changes = {}  # changed(): {key: the message logged last}
_changes_lock = threading.Lock()


def changed(key, level, where, message, quiet=None, same=None):
    """MESSAGE at LEVEL once per change of what KEY says (a session's state, a prerequisite present or missing, a
    host reachable): the same MESSAGE (or the same SAME, when given: what is compared, without a time that differs
    each time) for KEY again is written only at QUIET (e.g. "DEBUG"; None: not at all). True when it was a change."""
    compared = message if same is None else same
    with _changes_lock:
        new = _changes.get(key) != compared
        _changes[key] = compared
        if len(_changes) > 5000:  # (keys of sessions and hosts long gone)
            _changes.clear()
            _changes[key] = message
    if new:
        log(level, where, message)
    elif quiet:
        log(quiet, where, message)
    return new


_context = threading.local()  # .work: the background call running on this thread is a human's action (widgets)


def set_work(work):
    """The calls of this thread from now on belong to a human's action (WORK True: an install, a start, a stop) or a
    read (False, None): a command it runs is logged at INFO then, not at DEBUG (in_work)."""
    _context.work = work


def in_work():
    return bool(getattr(_context, "work", False))


def last_change(key):
    """What changed() compared for KEY last (None: nothing yet)."""
    with _changes_lock:
        return _changes.get(key)


def seconds(value):
    """A duration for a log line: "0.42 s", "12 s", "3 min 5 s"."""
    if value < 10:
        return f"{value:.2f} s"
    if value < 120:
        return f"{value:.0f} s"
    return f"{int(value // 60)} min {int(value % 60)} s"


def delivered_by():
    """Where Qt delivered a slot's exception: the sender's class and object name, when there is one."""
    try:
        from PySide6.QtCore import QObject  # noqa: F401
        from PySide6.QtWidgets import QApplication
        widget = QApplication.focusWidget() if QApplication.instance() else None
        if widget is not None:
            window = widget.window()
            page = next((w for w in _parents(widget) if type(w).__name__.endswith(("Page", "Dialog"))), None)
            return " / ".join(part for part in (type(window).__name__, type(page).__name__ if page else None,
                                                 type(widget).__name__) if part)
    except Exception:  # noqa: BLE001 - no focus known: the place is left out
        pass
    return None


def _parents(widget):
    while widget is not None:
        yield widget
        widget = widget.parentWidget()


def excepthook(exc_type, exc, tb):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc, tb)
        return
    text = entry(exc_type, exc, tb, delivered=delivered_by())
    write(text)
    notify("ERROR", component(tb)[0], text.split("\n", 1)[1] if "\n" in text else text)


def thread_excepthook(args):
    if args.exc_type is SystemExit:
        return
    text = entry(args.exc_type, args.exc_value, args.exc_traceback, delivered="a thread",
                 thread=args.thread.name if args.thread else None)
    write(text)
    notify("ERROR", component(args.exc_traceback)[0], text.split("\n", 1)[1] if "\n" in text else text)


def unraisable_hook(unraisable):
    try:
        where = getattr(unraisable, "object", None)
        text = entry(unraisable.exc_type, unraisable.exc_value, unraisable.exc_traceback,
                     delivered=f"no caller ({unraisable.err_msg or 'unraisable'}: {where!r:.80})")
        write(text)
        notify("ERROR", "unraisable", text.split("\n", 1)[1] if "\n" in text else text)
    except Exception:  # noqa: BLE001 - nowhere left to report it
        pass


QT_LEVELS = {"QtDebugMsg": "DEBUG", "QtInfoMsg": "INFO", "QtWarningMsg": "WARNING", "QtCriticalMsg": "ERROR",
             "QtFatalMsg": "FATAL"}


def qt_message(mode, context, message):
    level = QT_LEVELS.get(getattr(mode, "name", str(mode)).split(".")[-1], "WARNING")
    if level == "DEBUG" and os.environ.get("SANDBOX_AI_APP_DEBUG") != "all":
        return  # Qt's own debug messages only with SANDBOX_AI_APP_DEBUG=all (--debug=all): they flooded the log
    category = getattr(context, "category", None) or "qt"
    where = f"{category}" + (f" {context.file}:{context.line}" if getattr(context, "file", None) else "")
    message = backstop(message)
    text = f"{header(level, where)}\n  {message}\n"
    write_debug(text) if level == "DEBUG" else write(text)
    notify(level, where, message)


def install(debug_mode=False):
    """Take over the app's error output: exceptions of slots and threads, Qt's messages, a crash of the process
    itself (faulthandler: the Python stack of every thread on a segfault), and a first line; into the app's own
    log as well when standard error is not it (a start from the desktop menu had no log at all)."""
    global _installed, _file, _path
    if _installed:
        return
    _installed = True
    if debug_mode:
        set_debug(True)
    _file = open_log()
    _path = log_path() if _file is not None else None
    try:
        faulthandler.enable(file=_file if _file is not None else sys.stderr, all_threads=True)
    except (ValueError, OSError, AttributeError):
        pass
    try:
        # Chromium (QtWebEngine, in this process) ends it on a failed check with a trap instruction: SIGTRAP, which
        # enable() does not watch - the app was gone without a line. The stacks are written, then it ends as before.
        import signal
        faulthandler.register(signal.SIGTRAP, file=_file if _file is not None else sys.stderr, all_threads=True,
                              chain=True)
    except (ValueError, OSError, AttributeError, RuntimeError):
        pass
    usr1 = False
    try:
        # `kill -USR1 PID` (user 2026-12-13): every thread's Python stack into the log, and the app runs on - also
        # while its main thread hangs (written from the signal itself, not by Python code that would wait for it).
        # Without this, SIGUSR1's default ended the app.
        import signal
        faulthandler.register(signal.SIGUSR1, file=_file if _file is not None else sys.stderr, all_threads=True,
                              chain=False)
        usr1 = True
    except (ValueError, OSError, AttributeError, RuntimeError):
        pass
    sys.excepthook = excepthook
    threading.excepthook = thread_excepthook
    sys.unraisablehook = unraisable_hook  # an exception in a destructor or a callback Qt could not raise
    try:
        from PySide6.QtCore import qInstallMessageHandler
        qInstallMessageHandler(qt_message)
    except Exception:  # noqa: BLE001 - no Qt: its own warnings go to standard error as before
        pass
    write(f"{header('INFO', 'start')}, {platform.platform()}, argv {backstop(sys.argv[1:])}, log {log_path()}"
          f"{', debug mode' if debugging() else ''}"
          + (f"; every thread's stack into this log, the app running on: kill -USR1 {os.getpid()}" if usr1 else "")
          + "\n")
