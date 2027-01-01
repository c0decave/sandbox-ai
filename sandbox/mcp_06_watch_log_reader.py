#!/usr/bin/env python3
# Part 6 of sandbox/mcp.py, and a program of its own. As a part (mcp.py runs it in its own namespace, after the part
# before it: the names are the ones of mcp.py - tests patch them there) it gives mcp.py the log reader and each
# connection's watch. Run as a program - `python -I runcached.py mcp_06_watch_log_reader.py --internal-log DIR` (each
# running server's log reader) and `... --internal-watch DIR INSTANCE TMP MEMORY PIDS -- COMMAND` (each connection) -
# it is all that process loads: mcp.py with its other parts (25000 lines) held 6 MiB more in every one of them
# (performance 0.2.92: the log reader 26 -> 20 MiB, a connection's watch 14.5 -> 10.5 MiB). mcp.py --internal-log
# and --internal-watch run the same code.
import contextlib
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import threading
import time

if "McpParts" not in globals():  # (a program of its own: what it needs of mcp.py, the same - a test keeps them so)
    HERE = Path(__file__).resolve().parent
    LOADING = threading.RLock()
    PROC = Path("/proc")

    def shown_text(text):
        """mcp.shown_text."""
        return "".join(c if c in "\n\t" or c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256
                       else f"\\u{ord(c):04x}" for c in str(text))

    def server_of(instance):
        """mcp.server_of."""
        return instance.split(".", 1)[0]

    def size_mib(text):
        """mcp.size_mib."""
        match = re.fullmatch(r"([0-9]+)([mg])", str(text).strip().lower())
        return int(match[1]) * (1024 if match[2] == "g" else 1) if match else None


# --- the log reader of a running server (mcp.py --internal-log DIR) ---------------------------------------------------

def split_log(directory, stream):
    """The supervisor's output from STREAM into DIRECTORY: the relay's tool-call records to mcp-calls.jsonl,
    its questions to approvals/ID.json (and the outcome to ID.done once the call was decided), the rest to
    supervisor.log. The relay writes these lines, never the server: the server's own stderr reaches this
    stream only prefixed, and the relay is not dumpable, so the server cannot write to its stderr."""
    directory = Path(directory)
    approvals = directory / "approvals"
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
    # A write that fails (a full disk, a quota) loses that line only: the reader goes on reading, else the
    # supervisor's next line found its output closed and the server's relay failed every call from then on, also
    # once there was room again. What was lost is said in the file once a line can be written there again.
    lost = {"supervisor.log": 0, "mcp-calls.jsonl": 0}
    # Each log is rotated at MCP_LOG_PART (statedirs.rotate: renamed, compressed beside it, the oldest parts beyond
    # their limit dropped) - a server that runs for weeks wrote hundreds of MB. The lock, held shared while this runs,
    # tells gc to leave these logs to it.
    lock = None
    with contextlib.suppress(OSError):
        lock = os.open(directory / ".log.lock", os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        fcntl.flock(lock, fcntl.LOCK_SH)
    files, sizes = {}, {}

    def rotated(name):
        with contextlib.suppress(Exception):  # a log that cannot be rotated is written on
            module = statedirs_module()
            if module.rotate(directory / name, module.MCP_ARCHIVE_LIMIT, rotation_time()):
                return True
        return False

    def reopen(name):
        if files.get(name) is not None:
            files.pop(name).close()
        fd = os.open(directory / name, flags, 0o600)
        sizes[name] = os.fstat(fd).st_size
        files[name] = open(fd, "ab", buffering=0)

    def write(name, data):
        if lost[name]:
            why = "not written (the disk was full or not writable)"
            note = json.dumps({"event": "lost", "lines": lost[name], "server": directory.name, "reason": why}) + "\n" \
                if name.endswith(".jsonl") else f"sandbox-ai: {lost[name]} lines of this log were {why}\n"
            data = note.encode() + data
        try:
            if files.get(name) is None:
                reopen(name)
            view = memoryview(data)
            while view:  # (unbuffered: a write cut short by the full disk is finished, or fails, here)
                view = view[files[name].write(view):]
            lost[name] = 0
            sizes[name] += len(data)
            if sizes[name] > MCP_LOG_PART:
                files.pop(name).close()
                if not rotated(name):
                    sizes[name] = -(MCP_LOG_PART // 4)  # tried again after a quarter more
                    files[name] = open(os.open(directory / name, flags, 0o600), "ab", buffering=0)
                else:
                    reopen(name)
        except OSError:
            lost[name] += 1

    def private(path, data):
        with contextlib.suppress(OSError):  # an unwritten question is never answered: its call is refused
            write_private(path, data)

    for name in lost:
        with contextlib.suppress(OSError):
            if os.lstat(directory / name).st_size > MCP_LOG_PART:
                rotated(name)  # (grown before this version, or by a reader of an older one)
        with contextlib.suppress(OSError):
            reopen(name)
    try:
        for line in iter(lambda: stream.readline(1 << 20), b""):
            if len(line) >= 1 << 20 and not line.endswith(b"\n"):
                # A line longer than one read (the relay caps its records far below it: McpGateway.emit; this is the
                # server's own noise, or a relay of another version): its rest is read and dropped - cut into pieces, its
                # second piece was taken for a record of its own, its first one for a record that did not parse.
                size = len(line)
                while True:
                    more = stream.readline(1 << 20)
                    size += len(more)
                    if not more or more.endswith(b"\n"):
                        break
                line = line[:4096] + f"... (a line of {size} bytes, cut here)\n".encode()
            kind, _, rest = line.partition(b" ")
            record = None
            if kind in (b"sandbox-ai-mcp-call", b"sandbox-ai-mcp-ask"):
                try:
                    record = json.loads(rest)
                except (ValueError, RecursionError):
                    pass
            if not isinstance(record, dict):
                write("supervisor.log", line)
                continue
            record.setdefault("server", directory.name)
            if kind == b"sandbox-ai-mcp-ask":
                ident = str(record.get("id", ""))
                if re.fullmatch(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}", ident) and approvals.is_dir():
                    private(approvals / f"{ident}.json", record)  # (asked again: the same question, open once more)
                    with contextlib.suppress(OSError):
                        (approvals / f"{ident}.state").unlink(missing_ok=True)
                continue
            write("mcp-calls.jsonl", (json.dumps(record, ensure_ascii=False) + "\n").encode())
            ident = str(record.get("question", ""))
            if re.fullmatch(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}", ident) and (approvals / f"{ident}.json").exists():
                approval = record.get("approval") if isinstance(record.get("approval"), dict) else {}
                if str(approval.get("reason") or "").startswith(NOT_ANSWERED):
                    # Nobody answered in time: no decision - the question stays open ("timed out"), answerable.
                    private(approvals / f"{ident}.state", {"state": "timeout", "time": record.get("time")})
                else:
                    private(approvals / f"{ident}.done", {**approval, "id": ident})
    finally:
        for stream_ in files.values():
            with contextlib.suppress(OSError):
                stream_.close()
        if lock is not None:
            os.close(lock)


def mcp_log_part(value=None, warn=None):
    """(statedirs.mcp_log_part, the same) SANDBOX_AI_MCP_LOG_PART (VALUE: the variable's) as bytes, else 32 MiB: a value that is no positive number of
    bytes ("32M") is said (WARN, default stderr) and the default taken - it broke every command at import."""
    value = os.environ.get("SANDBOX_AI_MCP_LOG_PART", "") if value is None else value
    try:
        part = int(value.strip()) if value.strip() else None
    except ValueError:
        part = 0
    if part is not None and not 0 < part < 1 << 40:
        if warn is not None or not getattr(sys, "sandbox_ai_log_part_said", False):  # (once per process: two copies)
            sys.sandbox_ai_log_part_said = True
            (warn or (lambda text: print(text, file=sys.stderr)))(
                f"sandbox-ai: SANDBOX_AI_MCP_LOG_PART={value[:40]!r} is no number of bytes: 32 MiB used")
        part = None
    return part or 32 << 20


MCP_LOG_PART = mcp_log_part()  # statedirs.MCP_LOG_PART

NOT_ANSWERED = "not answered yet"  # the start of runtime.NOT_ANSWERED: a call refused while its question stays open
_statedirs = None


def rotation_time():
    """The time a rotated log's older part is named by (tests: their own)."""
    return time.time()


def statedirs_module():
    global _statedirs
    if _statedirs is None:
        spec = importlib.util.spec_from_file_location("statedirs_for_mcp", HERE / "statedirs.py")
        with LOADING:
            if _statedirs is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _statedirs = loaded
    return _statedirs


def write_private(path, data):
    """PATH as JSON DATA that only you can read, replaced in one step (readers never see half a file)."""
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as stream:
        json.dump(data, stream)
    os.replace(temporary, path)


def log_main(directory):
    """`mcp.py --internal-log DIR`: split the supervisor's output (stdin) until it ends; questions also show up
    as desktop notifications, as an agent's do (questions_watch)."""
    stop = threading.Event()
    with contextlib.suppress(Exception):  # notifications are a convenience; the log must be written regardless
        folder = Path(directory) / "approvals"
        if questions_in(folder):  # (open ones of before: told now, as ever)
            threading.Thread(target=approvals_module().watch, args=(folder, stop), daemon=True).start()
        else:
            threading.Thread(target=questions_watch, args=(folder, stop), daemon=True,
                             name="mcp-questions").start()
    try:
        split_log(directory, sys.stdin.buffer)
    finally:
        stop.set()
    return 0


# A server's questions (DIR/approvals: its relay's through split_log, its egress guard's - mcp_session_egress.Questions)
# are told by approvals.watch. approvals.py (7000 lines) is loaded once there is one: in each running server's log
# reader it held 12 MiB (23 -> 11 MiB) for questions most servers never ask (performance 0.2.92 p2).
QUESTION_FILES = (".json", ".lookup")  # what approvals.watch looks at (ID.json: a question; ID.lookup: a lookup)


def questions_in(folder):
    """Whether FOLDER holds a question or a lookup (QUESTION_FILES; a dot file is one being written)."""
    try:
        with os.scandir(folder) as entries:
            return any(entry.name.endswith(QUESTION_FILES) and not entry.name.startswith(".") for entry in entries)
    except OSError:
        return False


class LookNow:
    """approvals.watch's STOP (the Event STOP): its first wait ends at once - the question that started it is told
    now, not a second later - every other one waits as STOP.wait does."""

    def __init__(self, stop):
        self.stop, self.first = stop, True

    def wait(self, timeout=None):
        if self.first:
            self.first = False
            return self.stop.is_set()
        return self.stop.wait(timeout)

    def is_set(self):
        return self.stop.is_set()

    def set(self):
        self.stop.set()


def questions_watch(folder, stop, interval=1.0, load=None):
    """Until STOP: a look at FOLDER every INTERVAL seconds (as approvals.watch's own) - the first question or lookup
    there loads approvals.py (LOAD: approvals_module) and its watch tells them from then on."""
    while not questions_in(folder):
        if stop.wait(interval):
            return
    with contextlib.suppress(Exception):  # (as log_main: a convenience)
        (load or approvals_module)().watch(folder, LookNow(stop), interval=interval)


_approvals = None


def approvals_module():
    """approvals.py (its watch: the questions told on the desktop), loaded once."""
    global _approvals
    with LOADING:
        if _approvals is None:
            spec = importlib.util.spec_from_file_location("approvals_for_mcp", HERE / "approvals.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _approvals = loaded
    return _approvals


# --- what ended a server's process: its container's out-of-memory kills, its process limit, a full /tmp -------------
#
# Each connection's container (or Bubblewrap scope) runs under `mcp.py --internal-watch DIR INSTANCE TMP -- COMMAND`:
# the command with its stdin and stdout as they are (the MCP connection), and beside it a look at the container's
# cgroup every WATCH_INTERVAL seconds - memory.events (oom_kill), pids.events (max) and memory.stat (shmem: the files
# of its tmpfs /tmp and /dev/shm). What it sees, and an exit that was not asked for, becomes a safeguards record in the
# instance's state directory (DIR/safeguards.jsonl: `sandbox-ai safeguards --all`, `mcp list`, the app's MCP page),
# with the reason and the fix - instead of the agent seeing only "crashed". A renderer the kernel killed inside a
# browser's container is seen even while the server runs on.

WATCH_INTERVAL = 2.0
WATCH_FILE = "safeguards.jsonl"
WATCH_KIND = "mcp-server"
CGROUP_ROOT = Path("/sys/fs/cgroup")
_safeguards = None


def safeguards_module():
    global _safeguards
    if _safeguards is None:
        spec = importlib.util.spec_from_file_location("safeguards_for_mcp", HERE / "safeguards.py")
        with LOADING:
            if _safeguards is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _safeguards = loaded
    return _safeguards


def process_cgroup(pid, proc=None, root=None):
    """The cgroup (v2) directory of process PID, or None: its container's scope (libpod-ID.scope, or a systemd-run
    scope run-*.scope) when it lies in one, never one of this host's own slices."""
    proc, root = proc or PROC, root or CGROUP_ROOT
    try:
        text = (Path(proc) / str(pid) / "cgroup").read_text()
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith("0::/"):
            path = Path(root) / line[4:]
            for candidate in (path, *path.parents):
                if candidate.name.endswith(".scope") and candidate.name.startswith(("libpod-", "run-")):
                    return candidate
                if candidate == Path(root):
                    break
    return None


def cgroup_counters(directory):
    """{"oom_kill", "pids_max", "shmem", "peak"} of the cgroup DIRECTORY (what it has; {} when it is gone)."""
    found = {}
    for name, key, field in (("memory.events", "oom_kill", "oom_kill"), ("pids.events", "pids_max", "max"),
                             ("memory.stat", "shmem", "shmem")):
        try:
            for line in (Path(directory) / name).read_text().splitlines():
                word, _, value = line.partition(" ")
                if word == field and value.strip().isdigit():
                    found[key] = int(value)
        except OSError:
            continue
    try:
        found["peak"] = int((Path(directory) / "memory.peak").read_text().strip())
    except (OSError, ValueError):
        pass
    return found


def mib_text(count):
    return f"{count / (1 << 20):.0f} MiB"


class ContainerWatch:
    """What happens to one connection's container (or scope): see the module's notes above (--internal-watch)."""

    def __init__(self, directory, instance, tmp, limits=None, clock=time.monotonic):
        self.directory, self.instance, self.tmp = Path(directory), instance, tmp
        self.limits = limits or {}
        self.server = server_of(instance)
        self.seen, self.cgroup, self.tmp_said, self.records = {}, None, False, []
        self.clock = clock

    def record(self, what, why, fix, details=None):
        S = safeguards_module()
        entry = S.record(WATCH_KIND, what, why, fix, run=f"mcp-{self.instance}", target=self.server,
                         details={"instance": self.instance, **(details or {})})
        self.records.append(entry)
        with contextlib.suppress(OSError):
            S.append(self.directory / WATCH_FILE, [entry])
        return entry

    def fix(self, key, value):
        option = {"memory": "--memory", "pids": "--pids", "tmp": "--tmp"}[key]
        return (f"sandbox-ai mcp set {self.server} {option} {value} (every start; the catalog's: --recommended), or for "
                f"one start --mcp-limits {self.server}:{key}={value} (the board: its MCP node)")

    def look(self, counters):
        """Compare COUNTERS (cgroup_counters) with the last look: new kills, the process limit hit, /tmp nearly full."""
        memory, pids = self.limits.get("memory", "?"), self.limits.get("pids", "?")
        kills = counters.get("oom_kill", 0) - self.seen.get("oom_kill", 0)
        if kills > 0:
            bigger = f"{2 * size_mib(memory) // 1024 or 1}g" if size_mib(memory) else "2g"
            self.record(f"out of memory: the kernel ended {kills} process{'es' if kills > 1 else ''} of MCP server "
                        f"{self.instance}", f"its memory limit {memory} is used up (a browser's renderer is the first "
                        "to go: its page crashes, the server says it crashed)" + (
                            f"; its /tmp holds {mib_text(counters['shmem'])} of it" if counters.get("shmem") else ""),
                        self.fix("memory", bigger), {"oom_kills": counters.get("oom_kill", 0), "memory": memory})
        hits = counters.get("pids_max", 0) - self.seen.get("pids_max", 0)
        if hits > 0:
            self.record(f"process limit: MCP server {self.instance} could not start a process or thread",
                        f"its process limit {pids} is reached ({hits} refusal{'s' if hits > 1 else ''}): a program "
                        "that cannot start a thread fails or crashes", self.fix("pids", 512 if str(pids) != "512" else 1024),
                        {"pids_refused": counters.get("pids_max", 0), "pids": pids})
        tmp = size_mib(self.tmp)
        if tmp and not self.tmp_said and counters.get("shmem", 0) >= tmp * (1 << 20) * 0.9:
            self.tmp_said = True
            self.record(f"/tmp full: MCP server {self.instance}'s /tmp ({self.tmp}) is nearly full",
                        f"its /tmp and shared memory hold {mib_text(counters['shmem'])} of {self.tmp}: a program "
                        "writing there (a browser's profile, cache, shared memory, screenshots) fails or crashes",
                        self.fix("tmp", f"{max(256, tmp * 4)}m"), {"shmem": counters["shmem"], "tmp": self.tmp})
        self.seen = {**self.seen, **{k: v for k, v in counters.items() if k in ("oom_kill", "pids_max")}}

    def log_fix(self):
        """Where the server's own output is, as a path that is there: its supervisor.log, else the newest part of it
        rotated away (supervisor.log.TIME[.gz]); else that it has none and why (never a path that is not there: the
        user's `cat .../mcp/binwalk/supervisor.log` said No such file or directory)."""
        log = self.directory / "supervisor.log"
        if log.is_file():
            return f"read the server's log: {log}"
        parts = sorted(self.directory.glob("supervisor.log.*"))
        if parts:
            return f"read the server's log: {parts[-1]} (the newest part kept)"
        space = statedirs_module().space(self.directory)
        return (f"its log was never written in {self.directory} (" + (statedirs_module().space_text(space) if space
                                                                     else "that folder cannot be read")
                + "); the launcher's own log: "
                + str(Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"
                      / "launcher.log"))

    def ended(self, code, asked, said=""):
        """The command ended with CODE; ASKED: its end was asked for (the connection closed); SAID: the end of what it
        wrote to its error output (Podman's own error line). An end that was not asked for is recorded with what it
        means (137: SIGKILL, mostly the out-of-memory killer; 125: Podman did not start the container - its own line,
        and "no space left on device" named as a full file system)."""
        if asked or code == 0:
            return None
        killed = any(r["kind"] == WATCH_KIND and "out of memory" in r["what"] for r in self.records)
        lines = [line.strip() for line in str(said or "").splitlines() if line.strip()]
        line = next((x for x in reversed(lines) if x.lower().startswith("error")), lines[-1] if lines else "")
        line = shown_text(line)[-400:] if line else ""
        if code == 137:
            why = ("ended by SIGKILL (exit status 137): " + ("the kernel's out-of-memory killer (see above)" if killed
                   else f"most likely the out-of-memory killer, at its memory limit {self.limits.get('memory', '?')}"))
            fix = self.fix("memory", "2g")
        elif code == 125:
            full = "no space left on device" in line.lower() or "disk quota exceeded" in line.lower()
            why = ("podman could not start its container (exit status 125)" + (f": {line}" if line else "")
                   + ("; a file system Podman writes is full - its image store (podman info: GraphRoot) or its run "
                      "directory (RunRoot, under XDG_RUNTIME_DIR: a tmpfs mostly) - or out of inodes" if full else ""))
            fix = (("free space there (df -h and df -i on those folders; sandbox-ai gc --check shows what sandbox-ai "
                    "can free), then use the server again; ") if full else "") + self.log_fix()
        elif re.search(r"cgroup|cannot set limits|controller", line, re.IGNORECASE):
            # Podman (crun) refused a limit this host does not let it set: every connection ends so.
            why = f"podman could not start its container (exit status {code}): {line}"
            fix = ("this host does not let rootless Podman set that limit (sandbox-ai doctor shows the cgroup "
                   "delegation; `loginctl enable-linger` gives a systemd user session); sandbox-ai leaves out the "
                   "limits it knows are not enforced - check it with sandbox-ai mcp check " + self.server)
        else:
            why = f"it ended with exit status {code}" + (f": {line}" if line else "")
            fix = self.log_fix()
        return self.record(f"MCP server {self.instance}'s process ended while it was used", why, fix,
                           {"exit": code})


def container_pid(cidfile, run=None, wait=30.0, sleep=time.sleep):
    """The host PID of the container whose ID podman wrote into CIDFILE (podman inspect), or None."""
    run = run or (lambda command: subprocess.run(command, capture_output=True, text=True, timeout=30))
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        try:
            ident = Path(cidfile).read_text().strip()
        except OSError:
            ident = ""
        if re.fullmatch(r"[0-9a-f]{12,64}", ident):
            try:
                result = run(["podman", "inspect", "--format", "{{.State.Pid}}", ident])
            except (OSError, subprocess.SubprocessError):
                return None
            value = (result.stdout or "").strip()
            if result.returncode == 0 and value.isdigit() and int(value) > 0:
                return int(value)
        sleep(0.5)
    return None


def with_cidfile(command, cidfile):
    """(COMMAND with --cidfile=CIDFILE in its podman run line, CIDFILE), or (COMMAND, None) without one. The run line
    is the command itself, or behind a VPN the one vpn.py's guard runs (as podman create; the guard takes a --cidfile
    as it takes every option that chooses no network)."""
    at = next((index for index in range(len(command) - 1)
               if Path(command[index]).name == "podman" and command[index + 1] == "run"), None)
    if at is None:
        return list(command), None
    return [*command[:at + 2], f"--cidfile={cidfile}", *command[at + 2:]], cidfile


def watch_main(argv):
    """mcp.py --internal-watch DIR INSTANCE TMP MEMORY PIDS -- COMMAND: COMMAND (podman run ..., or the Bubblewrap
    scope's systemd-run) with this process's stdio, watched (ContainerWatch). Its exit status is COMMAND's."""
    if len(argv) < 7 or argv[5] != "--":
        print("usage: mcp.py --internal-watch DIR INSTANCE TMP MEMORY PIDS -- COMMAND", file=sys.stderr)
        return 2
    directory, instance, tmp, memory, pids, command = argv[0], argv[1], argv[2], argv[3], argv[4], argv[6:]
    watch = ContainerWatch(directory, instance, tmp, {"memory": memory, "pids": pids})
    folder = Path(directory) / "watch"
    command, cidfile = with_cidfile(command, folder / f"{os.getpid()}-{time.monotonic_ns()}.cid")
    if cidfile is not None:
        with contextlib.suppress(OSError):
            folder.mkdir(mode=0o700, exist_ok=True)
    # Its error output passed on as it comes (the server's log) and its end kept: Podman's own error line goes into
    # the record of an end that was not asked for (ContainerWatch.ended). Standard input and output stay the MCP
    # connection's.
    child = subprocess.Popen(command, stderr=subprocess.PIPE)
    tail = bytearray()

    def passing():
        while True:
            try:
                chunk = os.read(child.stderr.fileno(), 65536)
            except OSError:
                return
            if not chunk:
                return
            with contextlib.suppress(OSError):
                os.write(2, chunk)
            tail.extend(chunk)
            del tail[:-4096]
    passer = threading.Thread(target=passing, daemon=True, name="mcp-watch-stderr")
    passer.start()
    asked = []

    def forward(signum, _frame):
        asked.append(signum)
        with contextlib.suppress(OSError):
            child.send_signal(signum)
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, forward)

    def watching():
        pid = container_pid(cidfile) if cidfile else None
        own = process_cgroup(os.getpid())
        deadline = time.monotonic() + 10
        while child.poll() is None:
            if watch.cgroup is None and (pid or not cidfile):
                found = process_cgroup(pid or child.pid)
                if found is not None and found != own:
                    watch.cgroup = found
                    watch.seen = cgroup_counters(found)  # what was before it is not this connection's
                elif not cidfile and time.monotonic() > deadline:
                    return  # no scope of its own (no systemd): nothing to watch
            elif watch.cgroup is not None:
                counters = cgroup_counters(watch.cgroup)
                if counters:
                    watch.look(counters)
            time.sleep(WATCH_INTERVAL)
    threading.Thread(target=watching, daemon=True, name="mcp-watch").start()
    code = child.wait()
    passer.join(5)  # (what it wrote last; a process it left behind holding the pipe is not waited for)
    if watch.cgroup is not None:  # the last look, when it is still there
        counters = cgroup_counters(watch.cgroup)
        if counters:
            watch.look(counters)
    watch.ended(code if code >= 0 else 128 - code, bool(asked), bytes(tail).decode(errors="replace"))
    if cidfile is not None:
        with contextlib.suppress(OSError):
            cidfile.unlink()
    return code if code >= 0 else 128 - code


if __name__ == "__main__" and "McpParts" not in globals():
    if len(sys.argv) == 3 and sys.argv[1] == "--internal-log":
        sys.exit(log_main(sys.argv[2]))
    if len(sys.argv) > 2 and sys.argv[1] == "--internal-watch":
        sys.exit(watch_main(sys.argv[2:]))
    print("usage: mcp_06_watch_log_reader.py --internal-log DIR | --internal-watch DIR INSTANCE TMP MEMORY PIDS -- "
          "COMMAND", file=sys.stderr)
    sys.exit(2)
