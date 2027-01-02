#!/usr/bin/env python3
"""A run's supervisor's life signs, and what proves how it ended when it wrote no end (user report 2026-12-29: "its
supervisor ended without a word: a SIGKILL or a crash - that is no clear why").

While a run goes, its supervisor (the launcher) keeps in its start's directory (~/.local/state, which a logout keeps):
  crash.log       faulthandler's tracebacks of every thread at a fatal signal (SIGSEGV, SIGBUS, SIGABRT, SIGFPE, SIGILL)
                  and the traceback of an error that ended it or one of its threads (CrashCapture)
  crash-end.json  {"run", "by": "crash", "error", "where"} of an error nobody caught that ended it
  heartbeat.json  every BEAT seconds: when it was last alive, its memory, the host's memory and memory pressure
And every kill sandbox-ai itself sends to a supervisor or a terminal's processes (stop, its escalation, a unit's
kill, the web's and the app's terminals) goes into ~/.local/state/sandbox-ai/kills.jsonl (record_kill).

When a supervisor ended without a word, diagnose() checks - and says each as found, ruled out or not checkable -
its crash.log, the kernel's OOM killer (its PID; its cgroup's and its parent's memory.events), systemd-oomd, earlyoom
and nohang, the systemd unit it ran in being stopped, a logout, a suspend, a coredump, sandbox-ai's own kills; on a
Mac its crash reports and the kernel's memorystatus kills (`log show`). Never a guess stated as a fact.

Standard library only.
"""
import contextlib
import faulthandler
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import threading
import time
import traceback

CRASH_LOG = "crash.log"
CRASH_END = "crash-end.json"
HEARTBEAT = "heartbeat.json"
KILLS_LOG = "kills.jsonl"
CAPTURE_ENV = "SANDBOX_AI_CRASH_CAPTURE"  # "0": no crash.log and no heartbeat (the tests' default: conftest.py)
BEAT = 15.0  # seconds between two heartbeats
CRASH_READ = 64 << 10  # bytes of crash.log read
KILLS_LIMIT = 256 << 10  # bytes kills.jsonl may grow to before its older half goes
KILLS_READ = 512 << 10
JOURNAL_LINES = "3000"
JOURNAL_TIMEOUT = 20
JOURNAL_GROUPS = ("systemd-journal", "adm", "wheel")  # (the groups whose members read the system journal)
REPORTS = Path("~/Library/Logs/DiagnosticReports")  # a Mac's crash reports
UNIT_NAME = re.compile(r"[A-Za-z0-9_.@:\\-]{1,250}\.(?:scope|service|slice)")
FATAL = re.compile(r"^Fatal Python error: (.+)$", re.M)
FILE_LINE = re.compile(r'^\s+File "([^"]{1,500})", line (\d+) in (\S{1,200})', re.M)


def state_root(environ=None):
    environ = os.environ if environ is None else environ
    return Path(environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"


def stamp(seconds=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if seconds is None else seconds))


def clock(seconds):
    return time.strftime("%H:%M:%S", time.localtime(seconds))


def printable(text, limit=300):
    text = str(text)[:limit]
    return "".join(c if c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256 else f"\\u{ord(c):04x}" for c in text)


def write_json(directory, name, entry):
    """ENTRY as NAME in DIRECTORY: all or nothing (a file beside it, renamed over it), never through a link."""
    if not directory:
        return False
    path = Path(directory) / name
    temporary = path.with_name(f".{name}.{os.getpid()}-{threading.get_ident()}")
    try:
        if not Path(directory).is_dir() or Path(directory).is_symlink():
            return False
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps(entry))
        os.replace(temporary, path)
        return True
    except (OSError, ValueError, TypeError):
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        return False


def read_json(directory, name, run=None, limit=16 << 10):
    """The JSON object NAME in DIRECTORY (never through a link, at most LIMIT bytes), only RUN's when given; None."""
    if not directory:
        return None
    try:
        fd = os.open(Path(directory) / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except (OSError, ValueError):
        return None
    try:
        raw = os.read(fd, limit)
    except OSError:
        return None
    finally:
        os.close(fd)
    try:
        found = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(found, dict) or run is not None and found.get("run") != run:
        return None
    return found


def read_text(path, limit):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except (OSError, ValueError):
        return None
    try:
        return os.read(fd, limit).decode(errors="replace")
    except OSError:
        return None
    finally:
        os.close(fd)


# --- crash capture ----------------------------------------------------------------------------------------------------

def where_of(tb):
    """"FILE:LINE in FUNCTION" of the innermost frame of the traceback TB, or ""."""
    frames = traceback.extract_tb(tb) if tb is not None else []
    if not frames:
        return ""
    last = frames[-1]
    return f"{Path(last.filename).name}:{last.lineno} in {last.name}"


def error_text(exc):
    return printable(f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__, 300)


class CrashCapture:
    """For the run RUN, while its supervisor lives: faulthandler writes the tracebacks of all threads into DIRECTORY's
    crash.log at a fatal signal; an error nobody caught - in the main thread (it ends the supervisor: also CRASH_END)
    or in a thread - goes there with its traceback, and to standard error (a session's supervisor.log) as before."""

    def __init__(self, directory, run):
        self.directory, self.run, self.stream = Path(directory), run, None
        self.before, self.thread_before = None, None

    def start(self):
        try:
            fd = os.open(self.directory / CRASH_LOG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
                         | os.O_CLOEXEC, 0o600)
        except OSError:
            return self
        self.stream = os.fdopen(fd, "w", buffering=1)
        self.stream.write(f"sandbox-ai supervisor: run {self.run}, PID {os.getpid()}, started {stamp()}\n")
        faulthandler.enable(file=self.stream, all_threads=True)
        self.before, self.thread_before = sys.excepthook, threading.excepthook
        sys.excepthook, threading.excepthook = self.main_error, self.thread_error
        return self

    def write(self, text):
        with contextlib.suppress(Exception):  # noqa: BLE001 - a crash log that cannot be written loses that only
            self.stream.write(text)
            self.stream.flush()

    def main_error(self, kind, value, tb):
        if not issubclass(kind, (SystemExit, KeyboardInterrupt)):
            self.write(f"\n{stamp()} the supervisor ended by an error nobody caught:\n"
                       + "".join(traceback.format_exception(kind, value, tb)))
            write_json(self.directory, CRASH_END, {"run": self.run, "time": stamp(), "by": "crash", "pid": os.getpid(),
                                                   "error": error_text(value), "where": where_of(tb)})
        (self.before or sys.__excepthook__)(kind, value, tb)

    def thread_error(self, args):
        if args.exc_type is not SystemExit:
            name = args.thread.name if args.thread is not None else "?"
            self.write(f"\n{stamp()} its thread {name} ended by an error:\n"
                       + "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))
        (self.thread_before or threading.__excepthook__)(args)

    def stop(self, clean=True):
        """The run ended (CLEAN: through its clean-up): said in crash.log; faulthandler and the hooks are let go."""
        if self.stream is None:
            return
        if clean:
            self.write(f"{stamp()} the run ended through its clean-up\n")
        with contextlib.suppress(Exception):  # noqa: BLE001 - the end of the watch never fails
            faulthandler.disable()
            if sys.excepthook == self.main_error:
                sys.excepthook = self.before or sys.__excepthook__
            if threading.excepthook == self.thread_error:
                threading.excepthook = self.thread_before or threading.__excepthook__
            self.stream.close()
        self.stream = None


def crash_found(directory, run, pid=None):
    """What crash.log (and crash-end.json) of the run RUN say of how its supervisor ended: {"kind": "fatal" (a
    faulthandler dump: SIGSEGV, ...) | "error" (an error nobody caught) | "thread" (a thread's error only: context),
    "text", "where", "clean": True when the run ended through its clean-up} or None (no crash.log of that run)."""
    text = read_text(Path(directory) / CRASH_LOG, CRASH_READ) if directory else None
    if not text:
        return None
    head = text.split("\n", 1)[0]
    if f"run {run}," not in head or pid is not None and f"PID {pid}," not in head:
        return None
    clean = "the run ended through its clean-up" in text
    fatal = FATAL.search(text)
    if fatal:
        block = text[fatal.end():]
        current = block.find("Current thread")
        frames = FILE_LINE.findall(block[current:] if current >= 0 else block)
        where = f"{Path(frames[0][0]).name}:{frames[0][1]} in {frames[0][2]}" if frames else ""
        return {"kind": "fatal", "text": printable(fatal.group(1).strip(), 120), "where": printable(where, 200),
                "clean": clean}
    ended = read_json(directory, CRASH_END, run=run)
    if ended and ended.get("by") == "crash":
        return {"kind": "error", "text": printable(ended.get("error") or "an error", 300),
                "where": printable(ended.get("where") or "", 200), "clean": clean}
    thread = re.search(r"its thread (\S{1,100}) ended by an error:\n(?:.*\n)*?(\w[\w.]*(?:Error|Exception)[^\n]*)",
                       text)
    if thread:
        return {"kind": "thread", "text": printable(f"its thread {thread.group(1)} ended by {thread.group(2)}", 300),
                "where": "", "clean": clean}
    return {"kind": None, "text": "", "where": "", "clean": clean}


# --- the heartbeat ----------------------------------------------------------------------------------------------------

def meminfo(proc=Path("/proc")):
    found = {}
    try:
        for line in (Path(proc) / "meminfo").read_text().splitlines():
            key, _, value = line.partition(":")
            if key in ("MemTotal", "MemAvailable"):
                found[key] = int(value.split()[0])
    except (OSError, ValueError, IndexError):
        pass
    return found


def pressure(proc=Path("/proc")):
    """{"some": avg10, "full": avg10} of /proc/pressure/memory, or {}."""
    found = {}
    try:
        for line in (Path(proc) / "pressure" / "memory").read_text().splitlines():
            parts = line.split()
            if parts and parts[0] in ("some", "full"):
                found[parts[0]] = float(dict(part.split("=", 1) for part in parts[1:])["avg10"])
    except (OSError, ValueError, IndexError, KeyError):
        pass
    return found


def own_rss(pid, proc=Path("/proc")):
    try:
        for line in (Path(proc) / str(pid) / "status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


def mac_numbers(pid, runner=subprocess.run):
    """{"rss_kb", "mem_total_kb", "mem_available_kb", "pressure_level"} on a Mac (ps, sysctl), what answered."""
    found = {}

    def ask(*command):
        try:
            done = runner(list(command), capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL)
            return (done.stdout or "").strip() if done.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError, ValueError):
            return ""
    rss = ask("ps", "-o", "rss=", "-p", str(pid))
    if rss.isdigit():
        found["rss_kb"] = int(rss)
    total = ask("sysctl", "-n", "hw.memsize")
    if total.isdigit():
        found["mem_total_kb"] = int(total) // 1024
        level = ask("sysctl", "-n", "kern.memorystatus_level")  # (the share of memory free, in percent)
        if level.isdigit():
            found["mem_available_kb"] = found["mem_total_kb"] * int(level) // 100
    level = ask("sysctl", "-n", "kern.memorystatus_vm_pressure_level")  # (1 normal, 2 warning, 4 critical)
    if level.isdigit():
        found["pressure_level"] = int(level)
    return found


def life_sign(run, pid=None, proc=Path("/proc"), platform=None, runner=subprocess.run, now=None):
    """The heartbeat of the run RUN's supervisor PID now: {"run", "pid", "time", "at", "rss_kb", "mem_total_kb",
    "mem_available_kb", "psi_some", "psi_full" (Linux) | "pressure_level" (a Mac)}: what could be read."""
    pid = os.getpid() if pid is None else pid
    platform = sys.platform if platform is None else platform
    at = time.time() if now is None else now
    sign = {"run": run, "pid": pid, "time": stamp(at), "at": round(at, 1)}
    if str(platform).startswith("linux"):
        memory = meminfo(proc)
        waited = pressure(proc)
        sign.update({"rss_kb": own_rss(pid, proc), "mem_total_kb": memory.get("MemTotal"),
                     "mem_available_kb": memory.get("MemAvailable"), "psi_some": waited.get("some"),
                     "psi_full": waited.get("full")})
    elif platform == "darwin":
        sign.update(mac_numbers(pid, runner))
    return {key: value for key, value in sign.items() if value is not None}


class Heartbeat:
    """Every INTERVAL seconds, while the run RUN goes: its life sign (life_sign) in DIRECTORY's heartbeat.json."""

    def __init__(self, directory, run, interval=BEAT, sign=None):
        self.directory, self.run, self.interval = Path(directory), run, interval
        self.sign = sign or (lambda: life_sign(run))
        self.stopping, self.thread = threading.Event(), None

    def beat(self):
        with contextlib.suppress(Exception):  # noqa: BLE001 - a heartbeat that fails says nothing, it never stops the run
            return write_json(self.directory, HEARTBEAT, self.sign())
        return False

    def run_beats(self):
        while not self.stopping.is_set():
            self.beat()
            self.stopping.wait(self.interval)

    def start(self):
        self.thread = threading.Thread(target=self.run_beats, daemon=True, name="heartbeat")
        self.thread.start()
        return self

    def stop(self, wait=2.0):
        """No more beats; a beat being written is waited for (up to WAIT s): once stopped, its temporary file is gone
        too - the run's end that removes its folder, a look right after (CI #267: ".heartbeat.json.PID-TID" found)."""
        self.stopping.set()
        thread = self.thread
        if wait and thread is not None and thread is not threading.current_thread():
            thread.join(wait)


def alive_line(sign, interval=BEAT, paused=False):
    """"last seen alive HH:MM:SS (N MB; host memory X % used, memory pressure some A %, full B %); it ended between
    HH:MM:SS and HH:MM:SS" of the heartbeat SIGN, or None."""
    at = sign.get("at") if isinstance(sign, dict) else None
    if not isinstance(at, (int, float)) or isinstance(at, bool):
        return None
    parts = []
    if isinstance(sign.get("rss_kb"), int):
        parts.append(f"{round(sign['rss_kb'] / 1024)} MB")
    total, free = sign.get("mem_total_kb"), sign.get("mem_available_kb")
    if isinstance(total, int) and total > 0 and isinstance(free, int):
        host = f"host memory {round(100 - free * 100 / total)} % used"
        if isinstance(sign.get("psi_some"), (int, float)):
            host += f", memory pressure some {sign['psi_some']:.0f} %"
            if isinstance(sign.get("psi_full"), (int, float)):
                host += f", full {sign['psi_full']:.0f} %"
        elif sign.get("pressure_level") in (2, 4):
            host += ", memory pressure " + ("warning" if sign["pressure_level"] == 2 else "critical")
        parts.append(host)
    said = f"last seen alive {clock(at)}" + (f" ({'; '.join(parts)})" if parts else "")
    if paused:  # (a paused start's supervisor is frozen: its heartbeat stops while it lives)
        return said + "; it was paused after that (frozen: no heartbeat), so it ended later"
    return said + f"; it ended between {clock(at)} and {clock(at + interval + 5)} (a heartbeat every {int(interval)} s)"


# --- sandbox-ai's own kills -------------------------------------------------------------------------------------------

def kills_path(environ=None):
    return state_root(environ) / KILLS_LOG


def record_kill(pid, sig, who, why, group=False, path=None):
    """Keep that sandbox-ai (WHO: "sandbox-ai stop", "the web interface", ...) sends SIG to PID (GROUP: its process
    group) and WHY, in kills.jsonl. Never raises; the older half goes once it is KILLS_LIMIT bytes."""
    path = Path(path) if path else kills_path()
    try:
        name = signal.Signals(int(sig)).name
    except (ValueError, TypeError):
        name = f"signal {sig}"
    entry = {"time": stamp(), "at": round(time.time(), 1), "pid": int(pid), "group": bool(group), "signal": name,
             "who": printable(who, 80), "by_pid": os.getpid(), "why": printable(why, 300)}
    with contextlib.suppress(Exception):  # noqa: BLE001 - a kill is never held up by its record
        path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            if path.stat().st_size > KILLS_LIMIT:  # (its newer half kept)
                kept = read_text(path, KILLS_READ) or ""
                kept = kept[len(kept) // 2:].split("\n", 1)[-1]
                newer = path.with_name(f".{KILLS_LOG}.{os.getpid()}")
                fd = os.open(newer, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
                with os.fdopen(fd, "w") as stream:
                    stream.write(kept)
                os.replace(newer, path)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, "a") as stream:
            stream.write(json.dumps(entry) + "\n")
    return entry


def kill_sent(pid, sig, who, why, group=False):
    """os.kill (GROUP: os.killpg) of PID with SIG, recorded first (record_kill); raises as they do."""
    record_kill(pid, sig, who, why, group)
    (os.killpg if group else os.kill)(pid, sig)


def kills_of(pid, since=None, groups=(), path=None):
    """The entries of kills.jsonl that sent a signal to PID (or to one of the process GROUPS) at SINCE or later."""
    text = read_text(Path(path) if path else kills_path(), KILLS_READ) or ""
    found = []
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(entry, dict) or not isinstance(entry.get("pid"), int):
            continue
        if isinstance(since, (int, float)) and not (isinstance(entry.get("at"), (int, float)) and entry["at"] >= since):
            continue
        if entry["pid"] == pid and not entry.get("group") or entry.get("group") and entry["pid"] in groups:
            found.append(entry)
    return found


# --- the journal ------------------------------------------------------------------------------------------------------

def journal_access(uid=None, groups=None, names=None):
    """"all": this user reads the system journal (root, a member of JOURNAL_GROUPS), else "own" (only its own user
    journal). NAMES(gid) -> group name (grp)."""
    uid = os.getuid() if uid is None else uid
    if uid == 0:
        return "all"
    if names is None:
        import grp

        def names(gid):
            try:
                return grp.getgrgid(gid).gr_name
            except KeyError:
                return None
    groups = os.getgroups() if groups is None else groups
    return "all" if any(names(gid) in JOURNAL_GROUPS for gid in groups) else "own"


def user_name():
    with contextlib.suppress(Exception):  # noqa: BLE001 - no user name: none named
        import pwd
        return pwd.getpwuid(os.getuid()).pw_name
    return os.environ.get("USER") or str(os.getuid())


def listed_in_group(user, group="systemd-journal"):
    """USER is a member of GROUP in /etc/group (since a usermod: this login's processes do not have it yet)."""
    with contextlib.suppress(Exception):  # noqa: BLE001 - no group: not in it
        import grp
        return user in grp.getgrnam(group).gr_mem
    return False


def journal_entries(matches, since, until, user=False, runner=subprocess.run, through_group=None):
    """The journal's entries (system journal, USER: your user journal) between SINCE and UNTIL that match MATCHES
    (journalctl's FIELD=VALUE and "+", or -u/-t options): [{"at", "id", "message", "unit", "pid", ...}], or None when
    it cannot be read (no journalctl, refused, no journal files). THROUGH_GROUP: run it as `sg GROUP` (a member since
    a usermod whose login does not have the group yet)."""
    command = ["journalctl", *(["--user"] if user else []), "-q", "--no-pager", "-o", "json", "-S", f"@{int(since)}",
               "-U", f"@{int(until) + 1}", "-n", JOURNAL_LINES, *matches]
    if through_group:
        import shlex
        command = ["sg", through_group, "-c", shlex.join(command)]
    try:
        done = runner(command, capture_output=True, text=True, timeout=JOURNAL_TIMEOUT, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return None
    out, err = done.stdout or "", (done.stderr or "").lower()
    if done.returncode != 0 or not out.strip() and ("no journal files" in err or "permission" in err
                                                    or "insufficient" in err):
        return None
    found = []
    for line in out.splitlines():
        try:
            raw = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(raw, dict):
            continue
        message = raw.get("MESSAGE")
        if isinstance(message, list):  # (a message that is no text: its bytes)
            message = bytes(value for value in message if isinstance(value, int) and 0 <= value < 256).decode(
                errors="replace")
        try:
            at = int(raw.get("__REALTIME_TIMESTAMP")) / 1e6
        except (TypeError, ValueError):
            at = None
        found.append({"at": at, "id": str(raw.get("SYSLOG_IDENTIFIER") or raw.get("_COMM") or ""),
                      "transport": str(raw.get("_TRANSPORT") or ""), "message": printable(message or "", 400),
                      "unit": str(raw.get("UNIT") or raw.get("USER_UNIT") or raw.get("_SYSTEMD_USER_UNIT")
                                  or raw.get("_SYSTEMD_UNIT") or ""),
                      **{key.lower(): str(raw[key]) for key in ("COREDUMP_PID", "COREDUMP_SIGNAL_NAME",
                                                                 "COREDUMP_COMM", "COREDUMP_EXE", "COREDUMP_SIGNAL")
                         if raw.get(key) is not None}})
    return found


def journal_keeps(since, until, user=False, runner=subprocess.run, through_group=None):
    """Whether the journal (USER: your user journal) keeps any entry at all between SINCE and UNTIL: one that keeps
    none (no journald, a volatile journal after a restart, a container's) rules nothing out."""
    return bool(journal_entries([], since, until, user=user, runner=runner, through_group=through_group))


def unit_of(cgroup):
    """The unit a cgroup path ends in (its last part: app-...scope, session-3.scope, x.service), or None."""
    if not isinstance(cgroup, str):
        return None
    last = cgroup.rstrip("/").rsplit("/", 1)[-1]
    return last if UNIT_NAME.fullmatch(last) else None


def unit_words(unit, own=None):
    """What the unit UNIT is, in words."""
    if own and unit == own:
        return f"its own unit {unit}"
    if unit.startswith("sandbox-ai-supervisor-"):
        return f"its own unit {unit}"
    if re.fullmatch(r"session-\w+\.scope", unit):
        return f"your login session's unit {unit} (a logout or loginctl terminate-session ends it)"
    if unit.startswith("app-"):
        return f"the unit {unit} of the app or terminal window it was started from (closing that window ends it)"
    if unit.startswith("tmux-spawn-"):
        return f"the tmux window's unit {unit}"
    if unit.endswith(".service"):
        return f"the service {unit} (its stop or restart ends it)"
    return f"the unit {unit}"


ENDED_UNIT = re.compile(r"(?:Stopping|Stopped|Failed with result '([\w-]+)'|Deactivated successfully|Killing process)")


def finding(check, state, text, cause=None, at=None):
    return {"check": check, "state": state, "text": text, **({"cause": cause} if cause else {}),
            **({"at": round(at, 1)} if isinstance(at, (int, float)) else {})}


RULED_OUT = {"crash-log": "a crash (crash.log)", "kernel-oom": "the kernel's OOM killer",
             "oom-daemons": "systemd-oomd, earlyoom and nohang", "coredump": "a coredump", "logout": "a logout",
             "own-kills": "a kill by sandbox-ai itself", "unit": "its unit being stopped",
             "cgroup-oom": "OOM kills in its cgroup", "mac-memorystatus": "a memory kill by macOS (memorystatus)",
             "mac-crash-report": "a crash report (DiagnosticReports)"}


def journal_findings(facts, since, until, access, runner=subprocess.run, through_group=None):
    """The system journal's word on the supervisor of FACTS between SINCE and UNTIL: the kernel's OOM kill or
    segfault of its PID, systemd-oomd's kill of its cgroup (or one above it), earlyoom's and nohang's of its PID, its
    coredump, the logout of the login session it was started from, its user manager's end, a suspend."""
    pid, cgroup = facts.get("pid"), facts.get("cgroup") if isinstance(facts.get("cgroup"), str) else ""
    starter = unit_of(facts.get("starter_cgroup")) or unit_of(cgroup)
    uid = facts.get("uid") if isinstance(facts.get("uid"), int) else os.getuid()
    matches = ["_TRANSPORT=kernel", "+", "SYSLOG_IDENTIFIER=systemd-oomd", "+", "SYSLOG_IDENTIFIER=earlyoom", "+",
               "SYSLOG_IDENTIFIER=nohang", "+", "SYSLOG_IDENTIFIER=systemd-coredump", "+",
               "SYSLOG_IDENTIFIER=systemd-logind", "+", "SYSLOG_IDENTIFIER=systemd-sleep", "+",
               f"UNIT=user@{uid}.service"]
    if starter and starter.startswith("session-"):
        matches += ["+", f"UNIT={starter}"]
    entries = journal_entries(matches, since, until, runner=runner, through_group=through_group)
    if entries is None:
        return None
    if not entries and not journal_keeps(since, until, runner=runner, through_group=through_group):
        return "empty"  # (a journal that keeps nothing of that time rules nothing out)
    found, said = [], set()
    own_kill = re.compile(rf"Killed process {pid}\b")
    for entry in entries:
        text, at, ident = entry["message"], entry["at"], entry["id"]
        if entry["transport"] == "kernel" or ident == "kernel":
            if own_kill.search(text) and "kernel-oom" not in said:
                said.add("kernel-oom")
                limit = "its memory cgroup's limit" if "Memory cgroup out of memory" in text else "the host's memory"
                found.append(finding("kernel-oom", "found", f"the kernel's OOM killer killed it at {clock(at)} "
                                     f"({limit} ran out: {text[:200]})", "oom", at))
            elif re.search(rf"\[{pid}\]:? .*(?:segfault|general protection|trap)", text) and "kernel-trap" not in said:
                said.add("kernel-trap")
                found.append(finding("coredump", "found", f"it crashed at {clock(at)} (the kernel: {text[:200]})",
                                     "crash", at))
        elif ident == "systemd-oomd":
            killed = re.search(r"Killed (\S+) due to (memory pressure|swap)", text)
            if killed and cgroup and (cgroup == killed.group(1) or cgroup.startswith(killed.group(1).rstrip("/") + "/")):
                said.add("oom-daemons")
                found.append(finding("oom-daemons", "found", f"systemd-oomd killed {killed.group(1)} at {clock(at)} "
                                     f"for {killed.group(2)}" + (" (its own cgroup)" if cgroup == killed.group(1)
                                                                 else " (a cgroup it ran in)"), "oom", at))
        elif ident in ("earlyoom", "nohang"):
            if re.search(rf"(?:process|pid|PID)[: ]+{pid}\b", text) and "oom-daemons" not in said:
                said.add("oom-daemons")
                found.append(finding("oom-daemons", "found", f"{ident} killed it at {clock(at)} for low memory "
                                     f"({text[:200]})", "oom", at))
        elif ident == "systemd-coredump":
            if entry.get("coredump_pid") == str(pid) or re.search(rf"Process {pid} \(", text):
                said.add("coredump")
                name = entry.get("coredump_signal_name") or (re.search(r"\b(SIG[A-Z]+)\b", text) or [None, None])[1] \
                    or "a fatal signal"
                comm = entry.get("coredump_comm") or "python"
                found.append(finding("coredump", "found", f"it crashed at {clock(at)}: {name} in {comm} (coredump "
                                     f"kept: coredumpctl info {pid})", "crash", at))
        elif ident == "systemd-logind":
            session = re.match(r"session-(\w+)\.scope", starter or "")
            if session and re.search(rf"(?:Removed session|Session) {re.escape(session.group(1))}\b", text):
                said.add("logout")
                found.append(finding("logout", "found", f"you logged out: logind ended login session "
                                     f"{session.group(1)} it was started from at {clock(at)} ({text[:120]})",
                                     "user-session-ended", at))
        elif ident == "systemd-sleep":
            found.append(finding("suspend", "found", f"the machine slept around then ({clock(at)}: {text[:120]})",
                                 None, at))
        elif entry["unit"] == f"user@{uid}.service" and re.search(r"Stopping|Stopped", text) and "logout" not in said:
            said.add("logout")
            found.append(finding("logout", "found", f"your user manager stopped at {clock(at)} (the last logout "
                                 "without linger ends it, and everything you run: loginctl enable-linger)",
                                 "user-session-ended", at))
    for check in ("kernel-oom", "oom-daemons", "coredump", "logout"):
        if check not in said and not any(item["check"] == check for item in found):
            found.append(finding(check, "none", RULED_OUT[check]))
    return found


def unit_findings(facts, since, until, gone, runner=subprocess.run):
    """Its unit's word (the user journal: Stopping/Stopped/Failed with result ...) of the units the supervisor of
    FACTS ran in - its own and the one it was started from; GONE: the unit of its cgroup is gone (every process in it
    ended). None when the user journal cannot be read and nothing is gone."""
    own = facts.get("unit") if isinstance(facts.get("unit"), str) else None
    units = [unit for unit in dict.fromkeys([own, unit_of(facts.get("cgroup")), unit_of(facts.get("starter_cgroup"))])
             if unit and not unit.startswith("session-")]
    if not units:
        return []
    manager = [] if facts.get("uid") == 0 else ["user"]
    matches = [part for unit in units for part in ("-u", unit)]
    entries = journal_entries(matches, since, until, user=bool(manager), runner=runner)
    unit = unit_of(facts.get("cgroup")) or units[0]
    if entries is not None and not entries and not journal_keeps(since, until, user=bool(manager), runner=runner):
        entries = None  # (nothing of that time kept: no word, which is no "not stopped")
    if entries is None:
        if gone:
            return [finding("unit", "found", f"{unit_words(gone, own)} is gone: every process in it ended at once "
                            "(the user journal does not say who stopped it)", "signal")]
        return None
    ended = [entry for entry in entries if ENDED_UNIT.search(entry["message"])]
    if ended:
        last = next((entry for entry in reversed(ended) if "Failed with result" in entry["message"]), ended[-1])
        result = ENDED_UNIT.search(last["message"]).group(1)
        name = last["unit"] if UNIT_NAME.fullmatch(last["unit"] or "") else unit
        cause = "oom" if result == "oom-kill" else "signal"
        what = (f"{unit_words(name, own)} was killed by the kernel's OOM killer at {clock(last['at'])} "
                "(Failed with result 'oom-kill')" if result == "oom-kill" else
                f"{unit_words(name, own)} was stopped at {clock(last['at'])} ({last['message'][:120]})")
        return [finding("unit", "found", what, cause, last["at"])]
    if gone:
        return [finding("unit", "found", f"{unit_words(gone, own)} is gone: every process in it ended at once "
                        "(its journal says nothing of it)", "signal")]
    return [finding("unit", "none", f"{RULED_OUT['unit']} ({unit})")]


def mac_findings(facts, since, until, runner=subprocess.run, reports=REPORTS):
    """On a Mac: a crash report of its PID (~/Library/Logs/DiagnosticReports *.ips since SINCE) and the kernel's
    memorystatus kill of it (`log show`, between SINCE and UNTIL)."""
    pid, found = facts.get("pid"), []
    folder = Path(os.path.expanduser(str(reports)))
    report = None
    with contextlib.suppress(OSError):
        for path in sorted(folder.glob("*.ips"), key=lambda p: p.stat().st_mtime, reverse=True)[:200]:
            if path.stat().st_mtime < since - 5:
                continue
            text = read_text(path, 256 << 10) or ""
            if re.search(rf'"pid"\s*:\s*{pid}\b', text):
                named = re.search(r'"signal"\s*:\s*"(\w+)"', text)
                report = finding("mac-crash-report", "found", f"it crashed: {named.group(1) if named else 'a fatal signal'}"
                                 f" (its crash report: {printable(str(path), 200)})", "crash", path.stat().st_mtime)
                break
    found.append(report or finding("mac-crash-report", "none", RULED_OUT["mac-crash-report"]))
    start = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(since))
    end = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(until))
    try:
        done = runner(["log", "show", "--style", "compact", "--start", start, "--end", end, "--predicate",
                       'eventMessage CONTAINS "memorystatus"'], capture_output=True, text=True, timeout=60,
                      stdin=subprocess.DEVNULL)
        lines = (done.stdout or "").splitlines() if done.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        lines = None
    if lines is None:
        found.append(finding("mac-memorystatus", "unreadable", "macOS's log (log show) did not answer"))
    else:
        killed = next((line for line in lines if re.search(rf"(?:pid {pid}\b|\[{pid}\])", line)
                       and re.search(r"kill", line, re.I)), None)
        found.append(finding("mac-memorystatus", "found", f"macOS killed it for memory ({printable(killed, 200)})",
                             "oom") if killed else finding("mac-memorystatus", "none", RULED_OUT["mac-memorystatus"]))
    return found


def cgroup_gone(cgroup, root=Path("/sys/fs/cgroup")):
    """The unit of CGROUP when that cgroup is gone (every process in it ended), else None."""
    if not isinstance(cgroup, str) or ".." in cgroup.split("/") or not Path(root).is_dir():
        return None
    return None if (Path(root) / cgroup.lstrip("/")).exists() else unit_of(cgroup)


def oom_count(cgroup, root=Path("/sys/fs/cgroup")):
    if not isinstance(cgroup, str) or ".." in cgroup.split("/"):
        return None
    try:
        for line in (Path(root) / cgroup.lstrip("/") / "memory.events").read_text().splitlines():
            if line.startswith("oom_kill "):
                return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


def diagnose(facts, directory, platform=None, runner=subprocess.run, now=None, access=None, kills=None,
             cgroups=Path("/sys/fs/cgroup"), reports=REPORTS, user=None):
    """What proves how the supervisor of the run of FACTS (endcause.start_facts) ended without a word, from its
    start's DIRECTORY and this host: {"findings": [finding...] (found | none: ruled out | unreadable), "alive": its
    last heartbeat or None, "journal": "all" | "own" | None (not this host's kind), "user"}."""
    platform = sys.platform if platform is None else platform
    now = time.time() if now is None else now
    run, pid = facts.get("run"), facts.get("pid")
    started = facts.get("started") if isinstance(facts.get("started"), (int, float)) else now - 86400
    sign = read_json(directory, HEARTBEAT, run=run) if directory else None
    sign = sign if sign and sign.get("pid") in (None, pid) else None
    last = sign.get("at") if sign and isinstance(sign.get("at"), (int, float)) else None
    since = max(started - 5, (last - 120) if last else started - 5)
    until = now
    findings = []
    crash = crash_found(directory, run, pid) if directory else None
    if crash and crash["kind"] in ("fatal", "error"):
        where = f" at {crash['where']}" if crash["where"] else ""
        findings.append(finding("crash-log", "found", (f"it crashed: {crash['text']}{where} (the tracebacks of all its "
                                                       f"threads: {Path(directory) / CRASH_LOG})" if crash["kind"] ==
                                                       "fatal" else f"a Python crash: {crash['text']}{where} (its "
                                                       f"traceback: {Path(directory) / CRASH_LOG})"), "crash"))
    elif crash is not None:
        findings.append(finding("crash-log", "none", RULED_OUT["crash-log"]))
        if crash["kind"] == "thread":
            findings.append(finding("thread", "found", f"{crash['text']} (crash.log)"))
    groups = [value for value in (facts.get("pgid"), facts.get("sid")) if isinstance(value, int) and value > 1]
    sent = kills_of(pid, since=started, groups=groups, path=kills) if isinstance(pid, int) else []
    if sent:
        entry = sent[-1]
        aim = ("it" if not entry.get("group") else "its process group" if entry["pid"] == facts.get("pgid")
               else "the processes of the terminal it ran in")
        findings.append(finding("own-kills", "found", f"sandbox-ai itself sent {entry.get('signal')} to {aim} at "
                                f"{clock(entry['at'])}: {entry.get('who')} ({entry.get('why')})",
                                "stop" if "stop" in str(entry.get("who")) else "signal", entry["at"]))
    else:
        findings.append(finding("own-kills", "none", RULED_OUT["own-kills"]))
    journal = None
    if str(platform).startswith("linux"):
        cgroup = facts.get("cgroup")
        counted = [(path, oom_count(path, cgroups)) for path in dict.fromkeys(
            [cgroup, cgroup.rstrip("/").rsplit("/", 1)[0] if isinstance(cgroup, str) and "/" in cgroup.strip("/")
             else None]) if path]
        counted = [(path, count) for path, count in counted if count]
        if counted:
            path, count = counted[0]
            findings.append(finding("cgroup-oom", "found", f"the kernel's OOM killer counts {count} kills in "
                                    f"{'its cgroup' if path == cgroup else 'the cgroup above it'} {path} "
                                    "(memory.events) - one of them most likely it", "oom"))
        access = journal_access() if access is None else access
        journal = access
        user = user or user_name()
        through = "systemd-journal" if access == "own" and listed_in_group(user) else None
        system = journal_findings(facts, since, until, access, runner=runner, through_group=through) \
            if access == "all" or through else None
        if system is None or system == "empty":
            findings += [finding(check, "unreadable", RULED_OUT[check])
                         for check in ("kernel-oom", "oom-daemons", "coredump", "logout")]
            journal = "empty" if system == "empty" else journal
        else:
            journal = "all"
            findings += system
        units = unit_findings(facts, since, until, cgroup_gone(cgroup, cgroups), runner=runner)
        findings += units if units is not None else [finding("unit", "unreadable", RULED_OUT["unit"])]
    elif platform == "darwin":
        findings += mac_findings(facts, since, until if last is None else min(until, last + 600), runner=runner,
                                 reports=reports)
    paused = bool(directory) and (Path(directory) / "paused").exists()  # (frozen: no heartbeat while it is paused)
    return {"findings": findings, "alive": sign, "alive_text": alive_line(sign, paused=paused) if sign else None,
            "journal": journal, "user": user}


def journal_fix(user):
    """The fix that lets USER read the system journal (one question; sudo asks for the password itself)."""
    return {"id": "journal:group", "kind": "journal", "name": "systemd-journal",
            "missing": f"the system journal is not readable for {user}",
            "title": f"let {user} read the system journal (group systemd-journal)",
            "commands": [["sudo", "usermod", "-aG", "systemd-journal", user]], "duration": "", "unsigned": False,
            "security": "your user reads every system log message (not the user journals of others)",
            "network": False, "terminal": True, "needed": True, "verdict": "manual", "options": None, "choice": "",
            "start": "", "terms": "", "why": "it needs root: on a terminal sandbox-ai asks first, then runs it "
            "(sudo asks for the password itself)", "check": "System journal"}
