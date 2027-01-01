# Part 8 of 9 of sandbox/agent_sandbox.py: not a module. agent_sandbox.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of agent_sandbox.py.
def tmp_mount_size(a):
    """",size=N" for /tmp and /var/tmp: --tmp-size, else half the memory limit (tmpfs_size); with --memory none a
    quarter of this host's memory each (the kernel's default, half of it each, would let both take all of it)."""
    if getattr(a, "tmp_size", None):
        return f",size={size_bytes(a.tmp_size)}"
    if "memory" not in resource_limits(a):
        ceiling = tmp_ceiling(a)[0]
        return f",size={ceiling}" if ceiling else ""
    return tmpfs_size(enforced_limits(a)[0])


_procinfo = None


def procinfo():
    """procinfo.py: start times, command lines, owners and children of this host's processes (/proc on Linux,
    sysctl on macOS)."""
    global _procinfo
    if _procinfo is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_procinfo", HERE / "procinfo.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _procinfo is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _procinfo = loaded
    return _procinfo


def process_start(pid, proc=Path("/proc")):
    """Start time of PID (Linux: clock ticks after boot, field 22 of /proc/PID/stat; macOS: from sysctl), or None
    if it is gone. Recorded with a supervisor's PID, so a later check can tell a reused PID apart."""
    return procinfo().start_time(pid, proc)


def process_cmdline(pid, start, proc=Path("/proc")):
    """Arguments of the process recorded as PID with start time START; [] when it is gone or the PID
    now belongs to another process. The caller still matches the arguments: records of older
    versions have no START (None) and rely on that check alone."""
    if not pid:
        return []
    cmdline = procinfo().cmdline(pid, proc)
    if cmdline is None:
        return []
    # Compared after reading the arguments: a match means they belonged to the recorded process.
    if start is not None and process_start(pid, proc) != start:
        return []
    return cmdline


def pod_owner(a):
    """Label value of a named session or MCP pod: its private socket directory, unique per state root."""
    directory = a.tmux_socket_dir or a.mcp_socket_dir
    return str(directory.expanduser().resolve()) if a.pod_name and directory else None


def leftover_pod_fixes(a, pod, why, running_ok=False):
    """[the fix that removes POD] (podman pod rm --force, offered: asked once on a terminal, --fix: done) for a pod
    in the way of this start (WHY); [] when it runs and RUNNING_OK is not given (another start's, maybe) or Podman
    does not say."""
    if not running_ok:
        try:
            state = subprocess.run(podman_command(a, "pod", "inspect", "--format", "{{.State}}", pod),
                                   capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return []
        if state.returncode != 0 or state.stdout.strip().lower() in ("", "running", "degraded"):
            return []
    return [FIXES.fix("pod", pod, f"the Podman pod {pod} is in the way ({why})", f"remove the pod {pod}",
                      [podman_command(a, "pod", "rm", "--force", pod)])]


def remove_stale_pod(a, pod, owner, reused=True):
    """Remove POD left behind by a supervisor that died without cleanup; True if one was removed. REUSED false: the
    next run's pod has another name (a session's), so a pod that cannot be removed but runs nothing is left to gc.

    Only a pod labelled with OWNER is removed: one of the same name under another state root
    (or from an older version without the label) may still be in use."""
    try:
        found = subprocess.run(podman_command(a, "pod", "inspect", "--format", "{{json .Labels}}", pod),
                               capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        LOG.warning("pod", f"could not ask Podman about a pod {pod} left behind (starting the pod reports it)", exc)
        return False  # Podman unusable: starting the pod reports it
    if found.returncode != 0:
        LOG.debug("pod", f"no pod {pod} left behind")
        return False  # no such pod
    try:
        labels = json.loads(found.stdout.strip() or "null") or {}
    except (ValueError, RecursionError):
        labels = {}
    if not isinstance(labels, dict) or labels.get(SESSION_LABEL) != str(owner):
        LOG.warning("pod", f"the pod {pod} exists and is not this session's (its owner label: "
                           f"{labels.get(SESSION_LABEL) if isinstance(labels, dict) else None}): the start is refused")
        error = ValueError(f"A Podman pod named {pod} already exists and was not created here. "
                           f"If it is left over from an earlier run, remove it with: podman pod rm --force {pod}")
        # (one that does not run: its removal offered, asked once, then the start goes on - r8 C8-9, a line to type;
        # one that runs may be another start's: never offered)
        error.fixes = leftover_pod_fixes(a, pod, "it exists and was not created by this start")
        raise error
    # Removed with all of it, whatever Podman refuses on the way (liveness.remove_pod; hotfix 0.2.90: "remove it
    # yourself with: podman pod rm --force POD" kept an orphaned session from ever starting again). A session's next run
    # has a pod of its own name: a pod left that runs nothing is no reason to refuse its start (gc removes it later).
    # One deadline for all of it (liveness.STOP_DEADLINE), and no second stop after remove_pod tried: its `pod rm
    # --force` ends what runs in it as far as Podman lets it (0.2.90 review: a busy Podman held a resume ~13 min).
    liveness = load_starts_module().module("liveness")
    said, deadline = [], liveness.deadline_of()
    if liveness.remove_pod(pod, a.podman_url, said, deadline):
        LOG.info("pod", f"removed the pod {pod} that an earlier supervisor of this session left behind")
        return True
    words = "; ".join(said)
    if liveness.disk_full(words):  # (its own fix block: sandbox-ai gc - stop_refused)
        raise ValueError(liveness.stop_refused(f"The pod {pod} an earlier run left behind", pod, words))
    live = None if liveness.no_answer(words) else liveness.pod_live(
        pod, a.podman_url, fresh=True, limit=min(liveness.PODMAN_TIMEOUT, max(1.0, deadline.left())))
    if live is None or live or reused:
        if live is None:  # (never "it still runs": Podman did not say)
            text = (f"Podman did not remove the pod {pod} an earlier run of this start left behind ({words[-400:]}), "
                    "and it does not answer whether anything of it is still running, so nothing was started: Podman is "
                    "busy or hangs - try it again in a moment (the fix removes the pod again)")
        elif live:
            text = liveness.stop_refused(f"The last run of this start ({pod})", pod, words) + \
                " - it still runs, so nothing was started"
        else:  # (this start's pod takes the same name: Podman would refuse it)
            text = f"Podman did not remove the pod {pod} an earlier run of this start left behind ({words[-400:]})"
        error = ValueError(text)
        error.fixes = leftover_pod_fixes(a, pod, "an earlier run of this start left it behind", running_ok=True)
        raise error
    LOG.warning("pod", f"the pod {pod} of an earlier run is left (Podman: {words[-300:]}); nothing of it "
                       "runs - this run has a pod of its own, gc removes that one later")
    return False


# --- resource watch (memory, CPU, processes) ------------------------------------------------------------------
#
# The kernel enforces --memory: when the sandbox's cgroup is full, its OOM killer ends a process, and if that is the
# supervisor (PID 1 of the sandbox) the whole run ends. The launcher watches the cgroup from the host (the sandbox
# cannot see it): at MEMORY_WARN it tells the human and the agent (the session directory's memory.json, which the
# agent reads), at MEMORY_ACT it ends the largest process that is neither sandbox-ai's nor the agent's (a test run,
# a build), before the kernel picks one. Files in the sandbox's /tmp and HOME (tmpfs) count as memory too.
# Beside memory it watches the CPU (cpu.stat: the CPUs used, and how often --cpus held the sandbox back) and the
# processes (pids.current against --pids): a sandbox held at its CPU limit for CPU_THROTTLE_SUSTAIN, or near its
# process limit, is told about the same way (nothing is ended for that). The session directory's resources.json
# gives the agent all three; the log directory's memory.jsonl keeps the events and a sample a minute.

MEMORY_WARN, MEMORY_ACT, MEMORY_INTERVAL, MEMORY_GRACE = 0.85, 0.95, 2.0, 3.0
# memory.high, set by the watch at this share of the limit: above it the kernel reclaims and slows the sandbox's
# allocations down instead of letting it reach memory.max, where its OOM killer ends a process (a burst between two
# looks of the watch). A sandbox held there stalls rather than dies, so the watch also relieves it when its
# processes are stalled by memory (memory.pressure "full avg10", in percent) at MEMORY_STALL or more.
MEMORY_HIGH, MEMORY_STALL = 0.92, 10.0
MEMORY_STALL_PAUSE = 10.0  # seconds after a relief before a stall alone ends another process
MEMORY_EVENTS = 200  # records kept in memory for the summary after the run (memory.jsonl keeps all)
# The supervisor itself (named kthreadd for Firejail): its resident memory recorded from SUPERVISOR_RECORD (then at
# each doubling), the human told once at SUPERVISOR_WARN; its own records (runtime.py MemoryGuard) are in the run's
# control directory and are copied to the memory log when the run ends.
SUPERVISOR_NAME, SUPERVISOR_RECORD, SUPERVISOR_WARN = "kthreadd", 512 << 20, 1 << 30
# CPU: held back (throttled) in at least CPU_THROTTLE_RATIO of the scheduler's periods for CPU_THROTTLE_SUSTAIN
# seconds is told (again at most every CPU_RENOTIFY seconds; calm again below CPU_THROTTLE_CALM); processes: at
# PIDS_WARN of --pids (cleared below PIDS_CLEAR). A sample of all three goes to the log every RESOURCE_SAMPLE
# seconds, the shared files are written every RESOURCE_SHARE seconds (and at once when a warning comes or goes).
CPU_THROTTLE_RATIO, CPU_THROTTLE_CALM, CPU_THROTTLE_SUSTAIN, CPU_RENOTIFY = 0.5, 0.2, 60.0, 600.0
PIDS_WARN, PIDS_CLEAR = 0.9, 0.8
RESOURCE_SAMPLE, RESOURCE_SHARE = 60.0, 10.0
CGROUP_ROOT = Path("/sys/fs/cgroup")
# Never ended by the watch: sandbox-ai's own processes (their command lines name an --internal- entry point too).
MEMORY_PROTECTED = {"kthreadd", "firejail", "tmux: server", "tmux: client", "conmon", "catatonit", "pasta",
                    "pasta.avx2", "slirp4netns", "bwrap", "Xvfb", "x11vnc"}
AGENT_PROGRAMS = {"claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode"}


def cgroup_limited(directory):
    """True if the cgroup DIRECTORY carries a limit of its own: memory.max, cpu.max (a quota) or pids.max."""
    for name in ("memory.max", "cpu.max", "pids.max"):
        try:
            value = (Path(directory) / name).read_text().split()
        except OSError:
            continue
        if value and value[0] != "max":
            return True
    return False


def cgroup_dir(pid, proc=Path("/proc"), root=CGROUP_ROOT):
    """The cgroup v2 directory of PID that carries a limit (memory, CPU or processes: its own, or its parent's when
    the process sits in a leaf without one), or None (no cgroup v2, no limit, gone)."""
    try:
        text = (Path(proc) / str(int(pid)) / "cgroup").read_text()
    except (OSError, ValueError):
        return None
    line = next((entry for entry in text.splitlines() if entry.startswith("0::")), None)
    if line is None:
        return None
    path = Path(root) / line[3:].strip().lstrip("/")
    top = MemoryWatch.sandbox_top(path)
    for candidate in (path, path.parent) if path != top else (path,):  # never above the sandbox's own cgroup
        if cgroup_limited(candidate):
            return candidate
    return None


def cgroup_pairs(path):
    """{key: int} of a cgroup file of "key value" lines (memory.stat, cpu.stat, ...); {} if it cannot be read."""
    found = {}
    try:
        text = Path(path).read_text()
    except OSError:
        return found
    for line in text.splitlines():
        key, _, value = line.partition(" ")
        if value.strip().isdigit():
            found[key] = int(value)
    return found


def memory_state(cgroup, top=None):
    """{"current", "usage", "limit", "oom_kill", "anon", "shmem"} (bytes, kills) of CGROUP: current is what is in use
    (usage, memory.current, without the page cache the kernel can drop); shmem is what tmpfs files hold.
    The limit is the smallest memory.max on the path from CGROUP up to the sandbox's own top cgroup TOP (default:
    MemoryWatch.sandbox_top; one set on a parent, a pod's, holds CGROUP as well), never above it, with that
    cgroup's use as "current"; read again at every look. Without a limit on the path (a run limited only in CPUs or
    processes, or `sandbox-ai limits --memory none`): limit 0 and CGROUP's own use. ValueError when CGROUP's use
    cannot be read (it went)."""
    cgroup = Path(cgroup)
    top = Path(top) if top is not None else MemoryWatch.sandbox_top(cgroup)
    if cgroup != top and top not in cgroup.parents:
        top = cgroup  # (a TOP that does not hold CGROUP: CGROUP alone)
    levels, directory = [], cgroup
    for _ in range(64):
        try:  # the root of the cgroup tree has no memory.max: the walk ends there
            value = (directory / "memory.max").read_text().strip()
        except OSError:
            break
        if value != "max":
            try:
                current = int((directory / "memory.current").read_text().strip())
            except OSError:
                if directory == cgroup:
                    raise
                current = None
            if current is not None:
                levels.append((current, int(value)))
        if directory == top or directory.parent == directory:
            break
        directory = directory.parent
    if levels:
        current, limit = min(levels, key=lambda level: level[1])  # the smallest; of equal ones the nearest
    else:
        try:
            current, limit = int((cgroup / "memory.current").read_text().strip()), 0
        except OSError:
            raise ValueError(f"the memory use of {cgroup} cannot be read") from None
    stat, events = cgroup_pairs(cgroup / "memory.stat"), cgroup_pairs(cgroup / "memory.events")
    # In use: memory.current without the page cache the kernel drops before anything runs short (inactive_file, as
    # the kubelet's working set). memory.current counts every file read or written (logs, builds, checkpoints): a
    # sandbox with half a GiB in processes was "78 %", its watch ended processes for cache (the user, 2026-12-27).
    usage = current
    current = max(0, current - max(0, stat.get("inactive_file", 0)))
    # Swap beside it (cgroup v2 counts it apart: memory.current holds none, so the share above is memory alone): what
    # CGROUP has swapped out (memory.swap.current, None without swap accounting) and the smallest memory.swap.max up
    # to TOP (None: no limit; 0: no swap allowed).
    swap = swap_limit = None
    with contextlib.suppress(OSError, ValueError):
        swap = int((cgroup / "memory.swap.current").read_text().strip())
    directory = cgroup
    for _ in range(64):
        with contextlib.suppress(OSError):
            value = (directory / "memory.swap.max").read_text().strip()
            if value.isdigit() and (swap_limit is None or int(value) < swap_limit):
                swap_limit = int(value)
        if directory == top or directory.parent == directory:
            break
        directory = directory.parent
    return {"current": current, "usage": usage, "limit": limit, "oom_kill": events.get("oom_kill", 0),
            "anon": stat.get("anon", 0), "shmem": stat.get("shmem", 0), "swap": swap, "swap_limit": swap_limit}


def cpu_state(cgroup):
    """{"usage_usec", "nr_periods", "nr_throttled", "throttled_usec", "limit"} of CGROUP (cpu.stat, cpu.max);
    limit: the CPUs its quota allows (0.0: none). None without cpu.stat."""
    stat = cgroup_pairs(Path(cgroup) / "cpu.stat")
    if "usage_usec" not in stat:
        return None
    limit = 0.0
    with contextlib.suppress(OSError, ValueError, ZeroDivisionError):
        quota, period = (Path(cgroup) / "cpu.max").read_text().split()[:2]
        limit = 0.0 if quota == "max" else round(int(quota) / int(period), 2)
    return {"usage_usec": stat["usage_usec"], "nr_periods": stat.get("nr_periods", 0),
            "nr_throttled": stat.get("nr_throttled", 0), "throttled_usec": stat.get("throttled_usec", 0),
            "limit": limit}


def pids_state(cgroup):
    """{"current", "limit"} of CGROUP (pids.current, pids.max; limit 0: none), or None without them."""
    try:
        current = int((Path(cgroup) / "pids.current").read_text().strip())
    except (OSError, ValueError):
        return None
    limit = 0
    with contextlib.suppress(OSError, ValueError):
        text = (Path(cgroup) / "pids.max").read_text().strip()
        limit = 0 if text == "max" else int(text)
    return {"current": current, "limit": limit}


def cpu_usage(before, after, seconds, host_cpus=None):
    """{"cpus", "percent", "limit", "host_cpus", "throttled_percent", "throttled_usec"} between two cpu_state()s
    SECONDS apart: the CPUs used, as a percentage of the limit (or of the host's CPUs without one), and the share of
    the scheduler's periods in which the limit held the sandbox back. None without both."""
    if not before or not after or seconds <= 0:
        return None
    host_cpus = host_cpus or os.cpu_count() or 1
    cpus = max(0, after["usage_usec"] - before["usage_usec"]) / (seconds * 1e6)
    periods = after["nr_periods"] - before["nr_periods"]
    throttled = after["nr_throttled"] - before["nr_throttled"]
    of = after["limit"] or host_cpus
    return {"cpus": round(cpus, 2), "percent": round(100 * cpus / of, 1), "limit": after["limit"],
            "host_cpus": host_cpus, "throttled_percent": round(100 * throttled / periods, 1) if periods > 0 else 0.0,
            "throttled_usec": after["throttled_usec"]}


def memory_stall(cgroup):
    """The share of the last 10 s in which all of CGROUP's processes were stalled waiting for memory
    (memory.pressure "full avg10", percent), or None without pressure information (no PSI)."""
    try:
        text = (Path(cgroup) / "memory.pressure").read_text()
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith("full "):
            fields = dict(part.split("=", 1) for part in line.split()[1:] if "=" in part)
            try:
                return float(fields.get("avg10", ""))
            except ValueError:
                return None
    return None


def cgroup_processes(cgroup):
    """The PIDs of CGROUP and every cgroup below it."""
    pids = []
    for directory, _, _ in os.walk(cgroup):
        try:
            pids += [int(line) for line in (Path(directory) / "cgroup.procs").read_text().split() if line.isdigit()]
        except OSError:
            continue
    return pids


def memory_victim(pids, proc=Path("/proc"), protected=()):
    """(pid, name, rss bytes) of the process to end when the sandbox is about to run out of memory: the one with the
    most resident memory among PIDS that is not sandbox-ai's own (PROTECTED pids, MEMORY_PROTECTED names, an
    --internal- entry point) nor the agent itself; None if there is none."""
    best = None
    for pid in pids:
        if pid in protected:
            continue
        try:
            status = (Path(proc) / str(pid) / "status").read_text()
            argv = (Path(proc) / str(pid) / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        fields = dict(line.split(":", 1) for line in status.splitlines() if ":" in line)
        name = fields.get("Name", "").strip()
        rss = int(fields.get("VmRSS", "0 kB").split()[0]) * 1024 if fields.get("VmRSS") else 0
        programs = {os.path.basename(part.decode("utf-8", "replace")) for part in argv[:2] if part}
        if name in MEMORY_PROTECTED or any(b"--internal-" in part for part in argv) or programs & AGENT_PROGRAMS:
            continue
        if rss and (best is None or rss > best[2]):
            best = (pid, name, rss)
    return best


def gib(value):
    return f"{value / (1 << 30):.1f} GiB"


class ResourceWatch:
    """Watches the sandbox's memory, CPU and processes from the host while it runs (see above). LOCATE() gives
    (cgroup, protected pids) once the sandbox's processes exist, or None; SESSION is the session directory
    (memory.json and resources.json for the agent), LOG a file for memory.jsonl records (or None), NOTIFY(title,
    text) tells the human; HOST_CPUS: the engine's CPUs (the measure of the CPU use without a limit)."""

    @staticmethod
    def sandbox_top(cgroup):
        """The sandbox's own top cgroup for CGROUP (one of its processes' or the one with its limit): with Podman
        the pod's (the parent of the container's libpod-<id>[.scope], when that parent is a pod's:
        *libpod_pod_<id>.slice), else the container's own; with Bubblewrap the run's systemd-run scope (run-*.scope)
        it lies in; else CGROUP itself. Nothing above it is the sandbox's: the user's slice holds the desktop
        session, whose use is not the sandbox's to report (memory.json) or to act on (cgroup_dir, memory_state)."""
        path = Path(cgroup)
        for candidate in (path, *path.parents):
            if candidate.name.startswith("libpod-") and not candidate.name.startswith("libpod-conmon-"):
                return candidate.parent if "libpod_pod_" in candidate.parent.name else candidate
        for candidate in (path, *path.parents):
            if candidate.name.startswith("run-") and candidate.name.endswith(".scope"):
                return candidate
        return path

    def __init__(self, locate, name, session=None, log=None, notify=None, warn=MEMORY_WARN, act=MEMORY_ACT,
                 interval=MEMORY_INTERVAL, grace=MEMORY_GRACE, clock=time.monotonic, kill=os.kill, proc=Path("/proc"),
                 control=None, safeguard=None, host_cpus=None):
        self.locate, self.name, self.session, self.log, self.notify = locate, name, session, log, notify
        # SAFEGUARD(kind, what, why, fix, process=...): the run's safeguard records (safeguards.py Watch.report).
        self.safeguard, self.oom_told = safeguard, None
        # CONTROL() gives the run's control directory (or None), where the supervisor writes its own records.
        self.control = control or (lambda: None)
        self.supervisor, self.supervisor_peak, self.supervisor_next, self.supervisor_warned = None, 0, \
            SUPERVISOR_RECORD, False
        self.warn, self.act, self.interval, self.grace, self.clock, self.kill, self.proc = \
            warn, act, interval, grace, clock, kill, Path(proc)
        self.cgroup, self.protected, self.first_oom = None, set(), None
        self.high_for = None  # the limit memory.high was set for (it follows `sandbox-ai limits --memory`)
        self.high_set = False  # memory.high was written for high_for (else the write failed, recorded once)
        self.ended_at = None  # when the watch last ended a process
        self.warned, self.peak, self.ended, self.ending, self.events = False, 0, [], {}, []
        self.stopping, self.thread, self.written = threading.Event(), None, None
        # CPU and processes: the last cpu.stat (and when), what was measured since, since when the limit holds the
        # sandbox back, whether and when that was told; the processes' state and whether that was told.
        self.host_cpus = host_cpus or os.cpu_count() or 1
        self.cpu_last, self.cpu, self.throttled_since, self.cpu_warned, self.cpu_told = None, None, None, False, None
        self.cpu_peak, self.pids, self.pids_warned, self.pids_peak, self.sampled = 0.0, None, False, 0, None

    def record(self, event, **fields):
        entry = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event, "run": self.name, **fields}
        self.events.append(entry)
        if len(self.events) > MEMORY_EVENTS:  # a long run under pressure: the first and the latest are told
            del self.events[MEMORY_EVENTS // 2]
        if self.log is not None:
            with contextlib.suppress(OSError):
                with open(self.log, "a", encoding="utf-8") as stream:
                    stream.write(json.dumps(entry) + "\n")

    def inform(self, title, text):
        """A desktop notification to the human (NOTIFY), never an error of the watch."""
        if self.notify is not None:
            with contextlib.suppress(Exception):
                self.notify(title, text)

    def resources(self, state, warning):
        """What resources.json holds: memory, CPU and processes, the warnings and what to do (no names, no PIDs)."""
        warnings, advice = [], []
        if warning:
            warnings.append("memory")
            advice.append("memory is nearly full: run fewer things at once (tests, builds), remove large files from "
                          "/tmp and HOME (they count as memory)")
        if self.cpu_warned:
            warnings.append("cpu")
            advice.append("the CPU limit holds the sandbox back: run fewer jobs in parallel (make -j, test workers), "
                          "or ask the human for more CPUs (sandbox-ai limits RUN --cpus N)")
        if self.pids_warned:
            warnings.append("pids")
            advice.append("processes and threads are nearly at the limit, new ones will fail: end idle ones, use "
                          "fewer workers")
        cpu, pids = self.cpu or {}, self.pids or {}
        return {"memory": {"used_bytes": state["current"], "limit_bytes": state["limit"] or None,
                           "percent": round(100 * state["current"] / state["limit"], 1) if state["limit"] else None,
                           "tmpfs_bytes": state["shmem"],
                           # swapped out (not in used_bytes) and the swap allowed (null: no limit; 0: none)
                           "swap_bytes": state.get("swap"), "swap_limit_bytes": state.get("swap_limit")},
                "cpu": {"used_cpus": cpu.get("cpus"), "limit_cpus": cpu.get("limit") or None,
                        "host_cpus": self.host_cpus, "percent": cpu.get("percent"),
                        "throttled_percent": cpu.get("throttled_percent")},
                "pids": {"current": pids.get("current"), "limit": pids.get("limit") or None,
                         "percent": round(100 * pids["current"] / pids["limit"], 1) if pids.get("limit") else None},
                # the CPU limit as the whole CPUs to use (make -j, test workers): its tools are told the same
                # (OMP_NUM_THREADS, nproc ...: cpu_count.py); null without a limit
                "cpus": max(1, int(-(-float(cpu["limit"]) // 1))) if cpu.get("limit") else None,
                "warnings": warnings, "advice": advice,
                "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

    def share(self, state, warning):
        """The session directory's memory.json (memory alone, as before; only with a memory limit) and
        resources.json (memory, CPU, processes): what the agent can read about its resources (no names, no PIDs)."""
        if self.session is None:
            return
        files = {"resources.json": self.resources(state, warning)}
        if state["limit"]:
            files["memory.json"] = {
                "used_bytes": state["current"], "limit_bytes": state["limit"],
                "percent": round(100 * state["current"] / state["limit"], 1), "tmpfs_bytes": state["shmem"],
                "warning": warning, "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "advice": ("memory is nearly full: run fewer things at once (tests, builds), remove large files from "
                           "/tmp and HOME (they count as memory)") if warning else ""}
        for name, data in files.items():
            with contextlib.suppress(OSError):
                target = Path(self.session) / name
                temporary = target.with_name(f".{name}.{os.getpid()}")
                temporary.write_text(json.dumps(data))
                os.replace(temporary, target)

    def watch_cpu(self, now):
        """One look at the CPU: what was used since the last look, and whether the limit holds the sandbox back for
        long (told once per such stretch, at most every CPU_RENOTIFY). True if what the agent reads changed."""
        sample = cpu_state(self.cgroup)
        if sample is None:
            return False
        last, self.cpu_last = self.cpu_last, (now, sample)
        usage = cpu_usage(last[1], sample, now - last[0], self.host_cpus) if last else None
        if usage is None:
            return False
        self.cpu = usage
        self.cpu_peak = max(self.cpu_peak, usage["cpus"])
        ratio = usage["throttled_percent"] / 100
        if ratio >= CPU_THROTTLE_RATIO and usage["limit"]:
            self.throttled_since = now if self.throttled_since is None else self.throttled_since
            held = now - self.throttled_since
            if held >= CPU_THROTTLE_SUSTAIN and not self.cpu_warned:
                self.cpu_warned = True
                self.record("cpu-throttled", cpus=usage["cpus"], limit=usage["limit"],
                            throttled_percent=usage["throttled_percent"], seconds=round(held))
                if self.cpu_told is None or now - self.cpu_told >= CPU_RENOTIFY:
                    self.cpu_told = now
                    self.inform("sandbox-ai: CPU limit reached",
                                f"{self.name} has been held at its CPU limit ({usage['limit']:g} CPUs) for "
                                f"{round(held)} s: it runs slower. More CPUs: sandbox-ai limits {self.name} --cpus N")
                return True
        elif ratio < CPU_THROTTLE_CALM:
            self.throttled_since = None
            if self.cpu_warned:
                self.cpu_warned = False
                return True
        return False

    def watch_pids(self):
        """One look at the processes against --pids (told once, again after it fell below PIDS_CLEAR). True if
        what the agent reads changed."""
        self.pids = pids_state(self.cgroup)
        if not self.pids:
            return False
        self.pids_peak = max(self.pids_peak, self.pids["current"])
        if not self.pids["limit"]:
            return False
        ratio = self.pids["current"] / self.pids["limit"]
        if ratio >= PIDS_WARN and not self.pids_warned:
            self.pids_warned = True
            self.record("pids-warning", current=self.pids["current"], limit=self.pids["limit"])
            self.inform("sandbox-ai: processes nearly at the limit",
                        f"{self.name} has {self.pids['current']} of {self.pids['limit']} processes and threads: at "
                        f"the limit new ones fail. More: sandbox-ai limits {self.name} --pids N")
            return True
        if ratio < PIDS_CLEAR and self.pids_warned:
            self.pids_warned = False
            return True
        return False

    def sample(self, state, now):
        """A record of memory, CPU and processes every RESOURCE_SAMPLE seconds (from the first look on)."""
        if self.sampled is None:
            self.sampled = now
            return
        if now - self.sampled < RESOURCE_SAMPLE:
            return
        self.sampled = now
        cpu, pids = self.cpu or {}, self.pids or {}
        self.record("sample", used=state["current"], limit=state["limit"], tmpfs=state["shmem"],
                    cpus=cpu.get("cpus"), cpu_limit=cpu.get("limit"), throttled_percent=cpu.get("throttled_percent"),
                    pids=pids.get("current"), pids_limit=pids.get("limit"))

    def tick(self):
        """One look at the cgroup; returns its memory state (or None before the sandbox's processes exist)."""
        if self.cgroup is None:
            found = self.locate()
            if not found:
                return None
            self.cgroup, self.protected = Path(found[0]), set(found[1])
        try:
            state = memory_state(self.cgroup)
        except (OSError, ValueError):
            self.unthrottle()  # the cgroup went
            return None
        now = self.clock()
        if not state["limit"]:
            self.unthrottle()  # no memory limit any more (`sandbox-ai limits --memory none`)
        if self.first_oom is None:
            self.first_oom = self.oom_told = state["oom_kill"]
        elif state["oom_kill"] > (self.oom_told or 0):
            self.tell_oom(state["oom_kill"])
        self.peak = max(self.peak, state["current"])
        ratio = state["current"] / state["limit"] if state["limit"] else 0
        changed = False
        if ratio >= self.warn and not self.warned:
            self.warned = changed = True
            text = (f"{self.name} uses {ratio:.0%} of its memory ({gib(state['current'])} of {gib(state['limit'])}, "
                    f"files in its /tmp and HOME: {gib(state['shmem'])})")
            self.record("memory-warning", used=state["current"], limit=state["limit"], tmpfs=state["shmem"])
            self.inform("sandbox-ai: memory nearly full", text)
        elif ratio < self.warn - 0.05 and self.warned:
            self.warned, changed = False, True
        with contextlib.suppress(OSError, ValueError):
            changed = self.watch_cpu(now) or changed
        with contextlib.suppress(OSError, ValueError):
            changed = self.watch_pids() or changed
        if changed:
            self.share(state, self.warned)
        elif self.written is None or self.clock() - self.written >= RESOURCE_SHARE:
            self.share(state, self.warned)
            self.written = self.clock()
            self.watch_supervisor(state)
        self.sample(state, now)
        self.throttle(state)
        stall = memory_stall(self.cgroup) if ratio >= MEMORY_HIGH - 0.02 else None
        # PSI's avg10 decays over ten seconds: after a relief, a stall alone does not end the next process yet.
        recent = self.ended_at is not None and self.clock() - self.ended_at < MEMORY_STALL_PAUSE
        if ratio >= self.act or (stall is not None and stall >= MEMORY_STALL and not recent):
            if ratio < self.act:
                self.record("memory-stall", used=state["current"], limit=state["limit"], stall=stall)
            self.relieve(state)
        return state

    def tell(self, kind, what, why, fix, process=None):
        if self.safeguard is not None:
            with contextlib.suppress(Exception):
                self.safeguard(kind, what, why, fix, process=process, target=kind)

    def tell_oom(self, count):
        """The kernel's out-of-memory killer ended processes since the last look (COUNT: its total)."""
        ended, self.oom_told = count - (self.oom_told or 0), count
        self.tell("oom", f"the kernel ended {ended} process{'es' if ended != 1 else ''} of {self.name}",
                  f"the sandbox ran out of memory (peak {gib(self.peak)})",
                  f"start with a larger --memory (e.g. --memory 16g), or now: sandbox-ai limits {self.name} --memory "
                  "16g; or run fewer things at once")
    def unthrottle(self):
        """The limit was lifted: memory.high goes with it (else the sandbox stayed slowed at 92 % of the old one)."""
        if self.high_for is None:
            return
        with contextlib.suppress(OSError):
            if (Path(self.cgroup) / "memory.max").read_text().strip() == "max":
                (Path(self.cgroup) / "memory.high").write_text("max\n")
                self.high_for, self.high_set = None, False

    def throttle(self, state):
        """memory.high at MEMORY_HIGH of the current limit (again when the limit changed, and when something set it
        back to max: systemd does, when it applies a unit's properties again); best effort: where the cgroup file
        cannot be written, the watch alone acts, as before."""
        if not state["limit"]:
            return
        if self.high_for == state["limit"]:
            if not self.high_set:
                return  # the write failed for this limit: recorded once
            try:  # read at every look (the kernel rounds what was written to pages: only "max" is a reset)
                if (Path(self.cgroup) / "memory.high").read_text().strip() != "max":
                    return
            except OSError:
                return
            self.record("memory-high-reset", limit=state["limit"])
        high = int(state["limit"] * MEMORY_HIGH)
        try:
            (Path(self.cgroup) / "memory.high").write_text(f"{high}\n")
            self.high_set = True
        except OSError as exc:  # recorded: then only the watch keeps the kernel's OOM killer away
            self.record("memory-high", error=exc.strerror or str(exc), limit=state["limit"])
            self.high_set = False
        self.high_for = state["limit"]

    def supervisor_rss(self):
        """(pid, rss bytes) of the sandbox's supervisor (the largest process named SUPERVISOR_NAME), or None."""
        best = None
        read, name = load_monitor_module().proc_bytes, SUPERVISOR_NAME.encode()  # (no pathlib: every process's comm)
        for pid in cgroup_processes(self.cgroup):
            try:
                if (read(f"{self.proc}/{pid}/comm", 64) or b"").strip() != name:
                    continue
                rss = next(int(line.split()[1]) * 1024 for line in (read(f"{self.proc}/{pid}/status", 1 << 16)
                                                                    or b"").splitlines() if line.startswith(b"VmRSS:"))
            except (OSError, ValueError, IndexError, StopIteration):
                continue
            if best is None or rss > best[1]:
                best = (pid, rss)
        return best

    def watch_supervisor(self, state):
        found = self.supervisor_rss()
        if found is None:
            return
        self.supervisor = found
        rss = found[1]
        self.supervisor_peak = max(self.supervisor_peak, rss)
        if rss >= self.supervisor_next:
            while self.supervisor_next <= rss:
                self.supervisor_next *= 2
            self.record("supervisor-memory", rss=rss, used=state["current"], limit=state["limit"])
        if rss >= SUPERVISOR_WARN and not self.supervisor_warned:
            self.supervisor_warned = True
            self.inform("sandbox-ai: supervisor memory",
                        f"sandbox-ai's supervisor of {self.name} holds {gib(rss)} (it should stay far below); "
                        "if the run ends by memory, its records are in memory.jsonl: please report them")

    def supervisor_records(self):
        """The supervisor's own records (runtime.py MemoryGuard) from the control directory, copied into the memory
        log; their number."""
        directory = self.control()
        if directory is None:
            return 0
        try:
            lines = (Path(directory) / "supervisor-memory.jsonl").read_text(encoding="utf-8").splitlines()[:50]
        except OSError:
            return 0
        count = 0
        for line in lines:
            try:
                data = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(data, dict):
                # Written by the supervisor, which runs beside the agent: only plain fields, the record's own kind.
                data.pop("event", None)
                data.pop("run", None)
                self.record("supervisor-detail", **{key: value for key, value in data.items()
                                                    if isinstance(key, str) and key.isidentifier() and key != "self"})
                count += 1
        return count

    def relieve(self, state):
        now = self.clock()
        for pid, (since, handle) in list(self.ending.items()):
            if now - since >= self.grace:
                # Through the pidfd opened at SIGTERM: a PID reused meanwhile (by any process of yours) is never hit.
                with contextlib.suppress(OSError):
                    if handle is not None:
                        signal.pidfd_send_signal(handle, signal.SIGKILL)
                    elif pid in cgroup_processes(self.cgroup):
                        self.kill(pid, signal.SIGKILL)  # no pidfd here: only while it is still the sandbox's
                if handle is not None:
                    with contextlib.suppress(OSError):
                        os.close(handle)
                del self.ending[pid]
        victim = memory_victim(cgroup_processes(self.cgroup), self.proc, self.protected | set(self.ending))
        if victim is None:
            return
        pid, name, rss = victim
        handle = None
        if self.kill is os.kill and hasattr(os, "pidfd_open"):
            with contextlib.suppress(OSError):
                handle = os.pidfd_open(pid)
            # Opened after the look at the cgroup: still the sandbox's process (not a PID given out again)?
            if handle is not None and pid not in cgroup_processes(self.cgroup):
                os.close(handle)
                return
        try:
            if handle is not None:
                signal.pidfd_send_signal(handle, signal.SIGTERM)
            else:
                self.kill(pid, signal.SIGTERM)
        except OSError:
            if handle is not None:
                os.close(handle)
            return
        self.ending[pid] = (now, handle)
        self.ended_at = now
        self.ended.append({"pid": pid, "name": name, "rss": rss})
        self.record("memory-relief", pid=pid, process=name, rss=rss, used=state["current"], limit=state["limit"])
        self.tell("memory", f"ended {name} (PID {pid}, {gib(rss)})",
                  f"{self.name} used {state['current'] / state['limit']:.0%} of its memory ({gib(state['current'])} of "
                  f"{gib(state['limit'])}; files in /tmp and HOME count too): the largest process was ended so that "
                  "the sandbox goes on", f"start with a larger --memory (e.g. --memory 16g), or now: sandbox-ai limits "
                  f"{self.name} --memory 16g; or run fewer things at once", process=f"{name} (pid {pid})")

    def watch_memory(self):
        while not self.stopping.wait(self.interval):
            with contextlib.suppress(Exception):  # a broken look never ends the launcher's watch of the run
                self.tick()

    def start(self):
        self.thread = threading.Thread(target=self.watch_memory, daemon=True)
        self.thread.start()
        return self

    def stop(self):
        """Stop watching; the lines that tell the human what happened (none when nothing did)."""
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(self.interval + 1)
        lines = []
        oom = 0
        if self.cgroup is not None:
            with contextlib.suppress(OSError, ValueError):
                total = memory_state(self.cgroup)["oom_kill"]
                oom = total - (self.first_oom or 0)
                if self.first_oom is not None and total > (self.oom_told or 0):
                    self.tell_oom(total)
        self.oom_counted = max(0, oom)  # (why the run ended: endcause.at_end)
        for entry in self.ended:
            lines.append(f"memory nearly full: ended {printable(entry['name'])} (PID {entry['pid']}, {gib(entry['rss'])}) "
                         "so that the sandbox could go on")
        details = self.supervisor_records()
        if oom > 0:
            lines.append(f"the sandbox ran out of memory: the kernel ended {oom} process{'es' if oom != 1 else ''} "
                         f"(peak {gib(self.peak)}); start with --memory 16g, or run fewer things at once")
        if self.supervisor_peak >= SUPERVISOR_RECORD:
            where = f" (details: {self.log})" if self.log is not None and details else ""
            lines.append(f"sandbox-ai's supervisor held up to {gib(self.supervisor_peak)}{where}; that is more than it "
                         "should: please report it")
        held = [entry for entry in self.events if entry["event"] == "cpu-throttled"]
        if held:
            lines.append(f"the CPU limit ({held[-1]['limit']:g} CPUs) held the sandbox back {len(held)} "
                         f"time{'s' if len(held) != 1 else ''} for a minute or more; start with a higher --cpus, or "
                         f"change it while it runs: sandbox-ai limits {self.name} --cpus N")
        if any(entry["event"] == "pids-warning" for entry in self.events):
            lines.append(f"processes and threads came near the limit (peak {self.pids_peak}); start with a higher "
                         "--pids if something failed to start a process")
        return lines


MemoryWatch = ResourceWatch  # its older name


def tmpfs_size(limits):
    """",size=N" for the sandbox's /tmp and /var/tmp: half the memory limit (files there are memory, and without a
    size a tmpfs may take half the host's RAM, more than the limit: the run would end by OOM instead of a full
    disk); "" without a limit."""
    memory = limits.get("memory")
    if not memory:
        return ""
    units = {"k": 1 << 10, "m": 1 << 20, "g": 1 << 30}
    size = int(memory[:-1]) * units[memory[-1]] if memory[-1] in units else int(memory)
    return f",size={max(size // 2, 64 << 20)}"


def podman_agent_pid(a, pod):
    """The host PID of the agent container's first process (the supervisor) in POD, or None while it starts."""
    try:
        listed = subprocess.run(podman_command(a, "ps", "--filter", f"pod={pod}", "--format",
                                               "{{.ID}} {{.IsInfra}} {{.Names}}"),
                                capture_output=True, text=True, timeout=10, check=False).stdout.split("\n")
        rows = [line.split() for line in listed if line.strip()]
        # Not the infra container, and not a service beside the agent (--service: POD-service-NAME).
        ids = [row[0] for row in rows if len(row) >= 2 and row[1] == "false"
               and not (len(row) > 2 and row[2].startswith(f"{pod}-service-"))]
        if not ids:
            return None
        pid = subprocess.run(podman_command(a, "inspect", "--format", "{{.State.Pid}}", ids[0]),
                             capture_output=True, text=True, timeout=10, check=False).stdout.strip()
        return int(pid) if pid.isdigit() and int(pid) > 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def start_memory_watch(a, session, safeguard=None):
    """The resource watch of this run, or None: only where the launcher sees the sandbox's cgroup (a local engine on
    Linux) and the run has a limit there (memory, CPUs or processes). SAFEGUARD: the safeguard watch's report
    (processes it ends, OOM kills)."""
    if not local_engine(a) or not set(enforced_limits(a)[0]) & {"memory", "cpus", "pids"}:
        return None

    def locate():
        pid = podman_agent_pid(a, pod_name(a)) if a.backend == "podman" else getattr(a, "sandbox_pid", None)
        cgroup = cgroup_dir(pid) if pid else None
        return (cgroup, {pid}) if cgroup else None
    log = Path(a.log_dir).expanduser() / "memory.jsonl" if a.log_dir else None

    def notify(title, text):  # the desktop alone: the phone gets only the 95 % warnings (start_monitor)
        load_approvals_module().desktop_notification(title, text)
    return ResourceWatch(locate, getattr(a, "run_id", None) or pod_name(a), session=session, log=log,
                         notify=notify, control=lambda: getattr(a, "control_dir", None), safeguard=safeguard,
                         host_cpus=engine_cpus(a)).start()


_monitor_module = None


def load_monitor_module():
    """monitor.py (the system monitor: the run's collector, `top`, `stats usage`), loaded once."""
    global _monitor_module
    if _monitor_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_monitor", HERE / "monitor.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _monitor_module = module
    return _monitor_module


_checkpoints_module = None


_updates_module = None


def load_updates_module():
    """updates.py (the update mode: off, notify, download, auto; its timer), loaded once."""
    global _updates_module
    if _updates_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_updates", HERE / "updates.py")
        with LOADING:
            if _updates_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _updates_module = loaded
    return _updates_module


def load_checkpoints_module():
    """checkpoints.py (the workspace checkpoints: taken at the start, every few minutes, restored), loaded once."""
    global _checkpoints_module
    if _checkpoints_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_checkpoints", HERE / "checkpoints.py")
        with LOADING:
            if _checkpoints_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                if run_net_module() is not None:  # (the run's net.py, not one of its own: 0.75 MiB)
                    loaded._modules.setdefault("net", run_net_module())
                _checkpoints_module = loaded
    return _checkpoints_module


def checkpoint_plan(a):
    """What this start's checkpoints hold, or None (none: --no-checkpoint without --checkpoint-every, a probe, an MCP
    server's or helper's sandbox, nothing writable): {"project", "roots": [{"host", "sandbox", "kind"}], "start":
    whether one is taken as it begins, "every": minutes (0: none), "exclude", "store": where they are kept - in
    sandbox-ai's own state, which no sandbox gets}. Remote folders (sshfs, NFS, SMB) are not held (named in
    "not_held")."""
    if a.probe or getattr(a, "mcp_socket_dir", None) or getattr(a, "helper_of", None):
        return None
    C = load_checkpoints_module()
    found = C.settings(getattr(a, "checkpoint_defaults", None) or {})
    every = a.checkpoint_every if a.checkpoint_every is not None else found["checkpoint_every"]
    at_start = found["checkpoint_start"] and not a.no_checkpoint
    if not at_start and not every:
        return None
    remote = {str(Path(entry["point"]).resolve()) for entry in getattr(a, "remote_mounts", None) or []
              if isinstance(entry, dict) and entry.get("point")}
    roots, not_held = [], []
    for index, (src, dest) in enumerate(workspace_targets(a)):
        host = str(Path(src).expanduser().resolve())
        if workspace_mode(a, index) != "rw":
            continue
        (not_held if host in remote else roots).append({"host": host, "sandbox": dest, "kind": "workspace"})
    mounts = a.checkpoint_mounts if a.checkpoint_mounts is not None else found["checkpoint_mounts"]
    for src, dest, mode in map(parse_mount, a.mount) if mounts else []:
        host = str(Path(src).expanduser().resolve())
        if mode == "rw":
            (not_held if host in remote else roots).append({"host": host, "sandbox": dest, "kind": "mount"})
    if not roots:
        return None
    project = str(Path(a.workspaces[0]).expanduser().resolve())
    return {"project": project, "roots": roots, "start": at_start, "every": every,
            "exclude": found["checkpoint_exclude"], "store": str(C.store_root() / C.project_key(project)),
            "not_held": [root["host"] for root in not_held]}


def start_checkpoint(a):
    """The start's checkpoint of its workspaces (checkpoint_plan), begun in the background while the start prepares
    everything else (checkpoint_ready waits for it before the agent runs). The pending checkpoint, or None."""
    a.checkpoint_plan = plan = checkpoint_plan(a)
    if plan is None or not plan["start"]:
        return None
    a.checkpoint_pending = load_checkpoints_module().Pending(
        plan["project"], plan["roots"], kind="start", run=a.run_id, start=checkpoint_key(a), name=run_name(a),
        agent=a.agent, exclude=plan["exclude"])
    return a.checkpoint_pending


def checkpoint_key(a):
    """The start the checkpoints of this run belong to: its kept start's id (a session's, a kept foreground start's),
    else the run's id."""
    return getattr(a, "start_key", None) or getattr(a, "start_id", None) or a.run_id


def checkpoint_ready(a, cleanup=None):
    """Before the agent can write (and before the canaries are planted): the start's checkpoint finished, the run's
    record kept (checkpoints.record_run: `checkpoint RUN`, `restore RUN`), the periodic checkpoints begun (stopped by
    CLEANUP). A checkpoint that failed is said and the start goes on without. Its record, or None."""
    plan = getattr(a, "checkpoint_plan", None)
    if plan is None:
        return None
    C = load_checkpoints_module()
    key, name = checkpoint_key(a), run_name(a)
    pending, meta = getattr(a, "checkpoint_pending", None), None
    if pending is not None:
        progress = getattr(a, "progress", None)
        if not pending.done() and progress is not None:
            progress.step("finishing the checkpoint of the workspaces (taken before the agent writes)")
        try:
            meta = pending.finish()
        except Exception as exc:  # noqa: BLE001 - the start goes on; what it means is said
            print(f"agent-sandbox: warning: no checkpoint of the workspaces at this start ({printable(exc)[:300]}): "
                  "sandbox-ai checkpoint restore cannot undo this run", file=sys.stderr)
        else:
            print(f"agent-sandbox: checkpoint {meta['id']} of the workspaces ({meta['files']} files, "
                  f"{meta['seconds']:.1f} s); undo what the agent does: sandbox-ai checkpoint restore "
                  f"{printable(name or key)}", file=sys.stderr)
    if meta is None and not plan["every"]:
        return None
    with contextlib.suppress(OSError, ValueError):
        C.record_run(key, {"run": a.run_id, "start": key, "name": name, "agent": a.agent,
                           "project": plan["project"], "roots": plan["roots"], "exclude": plan["exclude"],
                           "checkpoint": meta["id"] if meta else None, "every": plan["every"]})
    if plan["every"]:
        periodic = C.Periodic(plan["every"], plan["project"], plan["roots"], run=a.run_id, start=key, name=name,
                              agent=a.agent, exclude=plan["exclude"])
        a.checkpoint_periodic = periodic
        if cleanup is not None:
            cleanup.callback(periodic.stop)
    return meta


MONITOR_LOCATE_TRIES = 6  # looks for the run's cgroup before `podman stats` stands in (a cgroup this host cannot read)
# The memory watch's kinds: it tells them itself (its desktop notification, the OOM safeguard record); the monitor
# records them (its series, the run's activity) without a second notification.
MONITOR_WATCHED_KINDS = {"memory", "cpu", "pids", "oom"}


def start_monitor(a, safeguard=None, watched=False):
    """The system monitor's collector of this run (monitor.py Recorder), started; None for a probe or with recording
    off (monitor_interval 0). Where this host sees the run's cgroup (a local engine on Linux) it reads it (a
    Bubblewrap run without a scope of its own: its process tree); else, and when the cgroup is not found after
    MONITOR_LOCATE_TRIES looks, `podman stats` every monitor.REMOTE_INTERVAL seconds stands in (macOS: podman machine's
    VM; --podman-url). Its warnings go to SAFEGUARD (the run's safeguard records: the app's popups, a desktop
    notification) - those the memory watch tells itself not while it sees the run's cgroup (WATCHED: the run's
    ResourceWatch, None, or True/False) - and to the run's activity. Never fails the launch."""
    if a.probe:
        return None
    try:
        M = load_monitor_module()
        interval = M.interval_setting()
        if not interval:
            return None
        # The cgroups are read where this host has cgroup v2 (a v1 host: Podman's numbers instead).
        local = local_engine(a) and (M.CGROUP_ROOT / "cgroup.controllers").exists()
        pod = pod_name(a) if a.backend == "podman" else None
        state = {"located": None, "tries": 0, "stats_at": None, "pids": []}
        remote_every = max(interval, min(M.REMOTE_INTERVAL, 3 * interval))
        own = M.cgroup_of(os.getpid()) if local else None
        start_limits = {}
        with contextlib.suppress(Exception):  # (podman stats has no CPU limit: the start's, or what limits set since)
            start_limits = resource_limits(a)

        def locate():
            state["tries"] += 1
            pid = podman_agent_pid(a, pod) if pod else getattr(a, "sandbox_pid", None)
            if not pid:
                return None
            found = M.cgroup_of(pid)
            if found is not None and (own is None or found[0] != own[0]):
                return "cgroup", found, pid
            return ("tree", None, pid) if a.backend == "bwrap" else None

        def read():
            if local and state["located"] is None and state["tries"] < MONITOR_LOCATE_TRIES:
                state["located"] = locate()
            located = state["located"]
            if located is not None:
                kind, found, pid = located
                counters = M.cgroup_counters(found[0], found[1], pid) if kind == "cgroup" else M.tree_counters(pid)
                if counters is None:
                    state["located"] = None  # gone (its container made again?): looked for again, then podman stats
                    return None
                if a.gpu == "nvidia":
                    state["pids"] = M.descendants(pid) if kind == "tree" else cgroup_processes(found[0])
                return counters
            if pod is None or (local and state["tries"] < MONITOR_LOCATE_TRIES):
                return None
            now = time.time()
            if state["stats_at"] is not None and now - state["stats_at"] < remote_every - 0.5:
                return None
            state["stats_at"] = now
            return M.module("load_watch").fill_limits(M.stats_counters(M.podman_stats(podman_command(a)), f"{pod}-"),
                                                      start_limits, getattr(a, "control_dir", None))

        activity = {}

        def warn(warning, started):
            if not started:
                return
            # (a memory watch that has not found the run's cgroup tells nothing: the monitor's warning is the one)
            told = watched if isinstance(watched, bool) else getattr(watched, "cgroup", None) is not None
            if warning.get("phone"):  # working at 95 % of a limit (load_watch.py): the phone, once per episode
                with contextlib.suppress(Exception):  # (the phone unreachable: app, web and list still show it)
                    load_approvals_module().phone("limits", warning["title"], warning["text"], run=run_name(a))
            elif safeguard is not None and not (told and warning["kind"] in MONITOR_WATCHED_KINDS):
                fix = warning["advice"] + (f" (sandbox-ai {' '.join(warning['argv'])})" if warning.get("argv") else "")
                safeguard("resources", warning["text"], warning["title"], fix, target=warning["kind"])
            if a.log_dir:
                if "module" not in activity:
                    activity["module"] = load_activity_module()
                A = activity["module"]
                record = A.finalize(A.raw("resources", f"{warning['title']}: {warning['text']}", details={
                    "warning": warning["kind"], "level": warning["level"], "advice": warning["advice"],
                    "command": " ".join(["sandbox-ai", *warning["argv"]]) if warning.get("argv") else None,
                    "values": warning["values"]}), a.run_id, A.session_name(a), a.agent,
                    lambda text, limit=None: str(text)[:limit or 2000])
                A.append(Path(a.log_dir).expanduser() / A.ACTIVITY_FILE, [record])
        header = {"run": a.run_id, "name": run_name(a), "agent": a.agent, "backend": a.backend,
                  "workspace": a.workspaces[0] if a.workspaces else None,
                  "kind": "mcp" if a.mcp_socket_dir else "agent",
                  "mcp_name": a.mcp_socket_dir.expanduser().parent.name if a.mcp_socket_dir else None,
                  "mcp_servers": [] if a.mcp_socket_dir else list(dict.fromkeys(a.mcp)),
                  "helper_of": getattr(a, "helper_of", None),
                  "kept": getattr(a, "session", None) is not None,  # (the idle warning: stopped, it is kept)
                  "keeps": False,  # its kept start is started again: the load warnings suggest limits ... --keep
                  "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError, AttributeError):
            key, sessions = kept_start_key(a), load_sessions_module()
            header["keeps"] = bool(key) and not a.mcp_socket_dir and sessions.keeps_home(sessions.load(key))
        directory = Path(a.log_dir).expanduser() if a.log_dir else M.monitor_root() / "runs"
        host = M.host_counters if local_engine(a) else M.host_counters_mac if sys.platform == "darwin" and \
            not a.podman_url else None
        with contextlib.suppress(Exception):  # the runs without a log folder: bounded by age and size
            M.prune(days=load_starts_module().log_days_setting()[0])
        gpu = (lambda: M.gpu_counters(state["pids"])) if a.gpu == "nvidia" else None
        return M.Recorder(header, read, directory, interval=interval, warn=warn, host=host, gpu=gpu,
                          host_cpus=engine_cpus(a)).start()
    except Exception as exc:  # noqa: BLE001 - the run goes on without its monitor
        print(f"agent-sandbox: monitor: not recorded: {printable(str(exc))[:300]}", file=sys.stderr)
        return None


POD_REMOVE_SECONDS = 120  # the removal of a run's pod at its end, at most
AT_ONCE_SECONDS = 10  # a sandbox that fails within them ended "at once" (the agent did not start, a bad argument)


def engine_bind_note(a, engine):
    """What to say when ENGINE (Podman, Bubblewrap) failed at once while the start A gives the sandbox the kernel's or
    the devices' tree or a file system of the kernel's own (check_kernel_mounts: you chose it, it was given with a
    warning): the engine's own message (above it) says why, and such a tree cannot be given this way then - the one
    refusal there is, the engine's. None when no such tree was given."""
    given = [Path(os.path.expanduser(str(path))) for path in [*a.workspaces, *([a.state_dir] if a.state_dir else [])]]
    for value in a.mount:
        with contextlib.suppress(ValueError):
            given.append(Path(parse_mount(value)[0]))
    trees = []
    for path in given:
        with contextlib.suppress(OSError, RuntimeError):
            if check_kernel_mounts(path.resolve(), "", warn=lambda _text: None):
                trees.append(str(path))
    if not trees:
        return None
    return (f"{engine} failed at once, and this start gives the sandbox {', '.join(trees)}, the kernel's or the "
            f"devices' tree: when {engine}'s message above is about that mount, {engine} cannot bind it - it cannot "
            "be given to a sandbox this way (--device gives a single device)")


def sandbox_ended(name, status, seconds, by_supervisor=None):
    """(level, area, message) of the line saying that the sandbox NAME ended with STATUS after SECONDS: INFO when it
    ended well or by a signal (stop, Ctrl-C), else WARNING - and "at once" says where its reason is. BY_SUPERVISOR:
    whether its supervisor got the signal itself (True: a stop, the host; False: it got none - a SIGTERM or SIGHUP
    came from a process in the sandbox or one aimed at it, a WARNING; None: not known)."""
    text = f"the sandbox of {name} ended with exit status {status} after {seconds:.0f} s"
    if not isinstance(status, int):
        return "INFO", "pod", text
    signalled = status < 0 or status in (128 + signal.SIGINT, 128 + signal.SIGTERM, 128 + signal.SIGHUP)
    if status == 0:
        return "INFO", "pod", text
    if signalled:
        number = -status if status < 0 else status - 128
        with contextlib.suppress(ValueError):
            signame = signal.Signals(number).name
            if by_supervisor is False and number == signal.SIGKILL:  # (the OOM killer's, podman kill, kill -9)
                return "WARNING", "pod", (f"{text} (ended by {signame}; its supervisor got no signal: the kernel's "
                                          "OOM killer, a podman kill or a kill -9 in the sandbox - not known which; "
                                          f"sandbox-ai why {name})")
            if by_supervisor is False and number != signal.SIGINT:
                return "WARNING", "pod", (f"{text} (ended by {signame} from a process in the sandbox or one aimed at "
                                          "it - most likely not sandbox-ai's stop or the host: its supervisor got no signal; "
                                          f"the agent's last commands: sandbox-ai why {name})")
            if by_supervisor:
                return "INFO", "pod", f"{text} (ended by {signame}: the supervisor got it - stopped, Ctrl-C or the host)"
            return "INFO", "pod", f"{text} (ended by {signame}: stopped, Ctrl-C or the host)"
        return "INFO", "pod", text
    return "WARNING", "pod", text + (" - at once: the agent did not start or ended on its first step; its own "
                                     "message is on its terminal (a session's: supervisor.log)"
                                     if seconds < AT_ONCE_SECONDS else "")


def phone_run_end(a, status, seconds, error=None):
    """The end of this run to the phone channels of `sandbox-ai notify` (sent from the host): "run-ended" when it ended
    well or was stopped (a signal, Ctrl-C), "run-failed" for another exit status or an ERROR that ended it; what is
    held for a summary goes out now, and the messages get up to 5 seconds. Not for a probe, an MCP server's or a
    helper's sandbox, nor for a scheduled run (SANDBOX_AI_SCHEDULE: `sandbox-ai schedule` tells its end itself, with
    its summary). The event, or None (none sent); never an error."""
    if getattr(a, "probe", False) or getattr(a, "mcp_socket_dir", None) or getattr(a, "helper_of", None) or \
            os.environ.get("SANDBOX_AI_SCHEDULE"):
        return None
    try:
        approvals = load_approvals_module()
        if not hasattr(approvals, "phone"):
            return None
        if status is None:
            stopped = isinstance(error, (KeyboardInterrupt, SystemExit)) and \
                getattr(error, "code", 0) in (0, None, 130, 143)
            event = "run-ended" if stopped else "run-failed"
            what = "the run was stopped" if stopped else "the run failed"
        else:
            event = "run-ended" if sandbox_ended("", status, seconds)[0] == "INFO" else "run-failed"
            what = f"the run ended with exit status {status} after {round(seconds / 60)} min"
        approvals.phone(event, what, None, run=getattr(a, "start_name", None) or getattr(a, "run_id", None))
        approvals.phone_module().finish(5)
        return event
    except Exception as exc:  # noqa: BLE001 - the run's end goes on
        LOG.debug("notify", "the end of the run was not told to the phone channels", exc)
        return None


def pod_gone(a, name):
    """NAME when Podman says the pod POD is no more (`podman pod exists`: exit status 1) before this launcher removed
    it, else None (it is there, or Podman did not answer)."""
    try:
        done = subprocess.run(podman_command(a, "pod", "exists", name), capture_output=True, timeout=10,
                              stdin=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return name if getattr(done, "returncode", None) == 1 else None


def run_pod(a, session, home):
    name = pod_name(a)
    create, run = pod_commands(a, name, session, home)
    # Check local image first, before creating an owned pod. Never mutate a
    # pre-existing pod, use host networking, or implicitly fetch images.
    try:
        logged_run("pod", f"is the image {a.image} there", podman_command(a, "image", "exists", a.image), check=True)
    except subprocess.CalledProcessError as exc:
        # (an MCP server's sandbox, a probe: no image check before - only "exit status 1" was logged)
        LOG.warning("pod", f"the start is refused: the image {a.image} of {a.agent} is not on this host"
                    if exc.returncode == 1 else f"the start is refused: Podman could not say whether the image "
                                                f"{a.image} is there (exit status {exc.returncode})")
        # In words, not "Command '['podman', 'image', 'exists', ...]' returned non-zero exit status 1"
        # (with its fix: the image built or pulled, or the doctor - offered by the start, not a line to copy)
        raise FIXES.Missing(f"the image {a.image} is not on this host: {image_fix(a, a.agent, a.image)}"
                            if exc.returncode == 1 else f"Podman could not say whether the image {a.image} is there "
                            f"(podman image exists: exit status {exc.returncode}); {DOCTOR_HINT}",
                            [image_fix_item(a, a.agent, a.image) if exc.returncode == 1 else
                             doctor_fix("Podman could not say whether the image is there")]) from None
    # Owned unless podman itself refuses the creation (e.g. the name is taken by
    # someone else's pod). An interruption during or right after creation still
    # removes the pod, with no window between creating and owning it.
    owned = True
    try:
        try:
            if not getattr(a, "vpn_pod", None):  # vpn.py created it, with the tunnel in it
                # Its error output is taken (and said on standard error as before), so launcher.log has Podman's
                # reason too, not only "exit status 125".
                made = logged_run("pod", f"create the pod {name}", create, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.PIPE, text=True)
                said = getattr(made, "stderr", None)
                if isinstance(said, str) and said:
                    sys.stderr.write(said)
                    sys.stderr.flush()
                status = getattr(made, "returncode", 0)
                if isinstance(status, int) and status != 0:
                    raise subprocess.CalledProcessError(status, create, stderr=said)
        except subprocess.CalledProcessError as exc:
            # (its error output is in the line above; what helps, as the start's first Podman command says it)
            hint = podman_failure(a, exc).rpartition("-> ")[2]
            LOG.warning("pod", f"Podman did not create the pod {name} (exit status {exc.returncode}) -> {hint}")
            owned = False
            # In words, never Python's "Command '[...]' returned non-zero exit status 125" (Podman's own reason is
            # said just above, as it wrote it: not again here)
            said = any(line.strip() and not PODMAN_WARNING.match(line.strip())
                       for line in (exc.stderr or "").splitlines())
            raise ValueError(f"Podman did not create the pod {name} (exit status {exc.returncode}"
                             + ("; its reason is above" if said else "") + f")\n  -> {hint}") from None
        a.running_pod = name  # a canary's pause (canary.py) freezes the pod
        LOG.info("pod", f"the pod {name} is created; its sandbox starts")
        LOG.debug("pod", f"its command: {LOG.command_line(run)}")
        begun = time.monotonic()
        child = subprocess.Popen(run)
        LOG.debug("pod", f"podman run of {name} has PID {getattr(child, 'pid', None)}")
        if load_services_module().members(a) and not a.probe:
            # The services (and the browser) start once the supervisor's firewall and proxy are up (it says so in the
            # run's directory).
            threading.Thread(target=load_services_module().launch, daemon=True,
                             args=(a, name, session, lambda: child.poll() is None, launcher_namespace())).start()
            if getattr(a, "artex_container", None):
                # --artex: its console on this computer's 127.0.0.1 once it started, as long as the run lives.
                threading.Thread(target=load_artex_module().forward, daemon=True,
                                 args=(a, name, lambda: child.poll() is None, launcher_namespace())).start()
                # Its container watched: an end in the middle of the run is said, with its output kept.
                threading.Thread(target=load_artex_module().watch, daemon=True,
                                 args=(a, name, lambda: child.poll() is None, launcher_namespace())).start()
        status = wait_child(child, heard=say_last_words)
        LOG.log(*sandbox_ended(name, status, time.monotonic() - begun,
                               by_supervisor=bool(END_RECORD.get("said")) if END_RECORD.get("run") else None))
        if status != 0:
            a.pod_gone = pod_gone(a, name)  # removed from outside (podman pod rm, system reset or migrate)?
        note = engine_bind_note(a, "Podman") if status == 125 and time.monotonic() - begun < AT_ONCE_SECONDS \
            else None
        if note:  # (Podman's own message is above it)
            print(f"agent-sandbox: error: {printable(note)}", file=sys.stderr)
        return status
    finally:
        if owned and getattr(a, "artex_container", None) and not a.probe:
            # ARTEX stopped cleanly first (its runtime: ARTEX, then PostgreSQL's fast shutdown): the pod's removal
            # below kills at once (--time 0) - PostgreSQL's crash recovery at the next start, work in progress lost.
            with signals_deferred():
                try:
                    load_artex_module().stop_container(a, name, launcher_namespace())
                except Exception as exc:  # noqa: BLE001 - the pod is removed in any case
                    print(f"agent-sandbox: ARTEX could not be stopped cleanly: {printable(str(exc))}", file=sys.stderr)
        if owned and (load_services_module().members(a) or load_services_module().live_members(a)):
            try:  # their output, before the pod (and they) go
                for path in load_services_module().collect_logs(a, name, launcher_namespace()):
                    print(f"agent-sandbox: a service's output: {printable(str(path))}", file=sys.stderr)
            except Exception as exc:  # noqa: BLE001 - the pod is removed in any case
                print(f"agent-sandbox: the services' output could not be kept: {printable(str(exc))}", file=sys.stderr)
        if owned:
            # --time 0: the infra container's sleep ignores SIGTERM; waiting for it only costs 10 seconds.
            with signals_deferred():
                # With a time limit: Ctrl-C and SIGTERM are held here (and in podman, which inherits the mask), so a
                # podman that hangs (a stuck lock of its own) would hold the launcher until a kill -9.
                timed_out = []

                def remove(*extra):
                    try:
                        return subprocess.run(podman_command(a, "pod", "rm", "--force", *extra, name), check=False,
                                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                                              timeout=POD_REMOVE_SECONDS)
                    except subprocess.TimeoutExpired:
                        LOG.warning("pod", f"podman pod rm of {name} gave no answer within {POD_REMOVE_SECONDS} s")
                        print(f"agent-sandbox: podman did not remove the pod {name} within {POD_REMOVE_SECONDS} s; "
                              f"remove it with: podman pod rm --force {name}", file=sys.stderr)
                        timed_out.append(True)
                        return None
                removed = remove("--time", "0")
                said = str(getattr(removed, "stderr", "") or "").strip()
                LOG.info("pod", f"removed the pod {name}" if getattr(removed, "returncode", None) == 0 else
                         f"podman pod rm --force --time 0 {name}: exit status "
                         f"{getattr(removed, 'returncode', None)}: {LOG.tail(said)}")
                def failed(done):
                    return isinstance(getattr(done, "returncode", None), int) and done.returncode != 0
                if failed(removed) and "no such pod" not in said.lower():
                    # Once more without --time (Podman before 4.0 knows none); a pod still left is said, not hidden.
                    removed = remove()
                    said = str(getattr(removed, "stderr", "") or "").strip()
                    liveness = load_starts_module().module("liveness")
                    gone = set()
                    for _ in range(liveness.HELD_MOST):  # (Podman names one per pod rm: each goes, then the pod)
                        held = liveness.HELD.search(said) if failed(removed) else None
                        if not held or held.group(1) in gone:
                            break
                        gone.add(held.group(1))
                        # A container outside the pod depends on one of it (its network shared): every pod rm fails
                        # until it is gone - the user's run (2026-12-27) was left orphaned so. It goes first, with
                        # what depends on it, then the pod.
                        LOG.warning("pod", f"the pod {name} is held by a container that depends on its container "
                                           f"{held.group(1)}: removing that one with what depends on it, then the pod")
                        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                            subprocess.run(podman_command(a, "rm", "--force", "--depend", held.group(1)), check=False,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                                           timeout=POD_REMOVE_SECONDS)
                        removed = remove()
                        said = str(getattr(removed, "stderr", "") or "").strip()
                    if failed(removed) and liveness.disk_full(said):
                        # A full disk (Podman cannot write its state): room made once without Podman - the
                        # leftovers of its builds and pulls that ended - and the pod removed once more
                        with contextlib.suppress(Exception):  # (no room made: the pod's message below says so)
                            statedirs = load_starts_module().module("statedirs")
                            if statedirs.remove_podman_leftovers(statedirs.podman_leftovers())["removed"]:
                                removed = remove()
                                said = str(getattr(removed, "stderr", "") or "").strip()
                    if failed(removed) and "no such pod" not in said.lower():
                        print(f"agent-sandbox: error: the disk is full - Podman cannot write its state, so the pod "
                              f"{name} could not be removed: free space (sandbox-ai gc --check shows what can be "
                              "freed), then sandbox-ai gc removes it" if liveness.disk_full(said) else
                              f"agent-sandbox: could not remove the pod {name} "
                              f"({printable(said.splitlines()[-1] if said else '?')}); remove it with: podman pod rm "
                              f"--force {name}", file=sys.stderr)
                if timed_out or (failed(removed) and "no such pod" not in said.lower()):
                    # Its sandbox may run on without this launcher: never without its kill switch (fail closed).
                    why = f"podman pod rm gave no answer within {POD_REMOVE_SECONDS} s" if timed_out and \
                        removed is None else said.splitlines()[-1] if said else \
                        f"podman pod rm failed with exit status {getattr(removed, 'returncode', None)}"
                    try:
                        sandbox_outlived(a, name, why)
                    except Exception as exc:  # noqa: BLE001 - never instead of the run's own end; said loud
                        LOG.error("pod", f"the pod {name} may run on without its supervisor ({why}); what to do "
                                         "about it failed", exc)
                        print(f"agent-sandbox: error: the pod {name} may run on without its supervisor "
                              f"({printable(why)}): end it now: podman pod rm --force {name}", file=sys.stderr)


OUTLIVED_CUT = "all"  # the kill switch's mode for a sandbox that outlives its launcher: nothing leaves it
OUTLIVED_BY = "supervisor-gone"  # on whose behalf (runtime.SUPERVISOR_GONE_BY: the sandbox's own watch cuts so too)
OUTLIVED_KILL_SECONDS = 30


def sandbox_outlived(a, pod, why):
    """Podman could not remove POD at the end of this run (WHY: what it said, a full disk say): its sandbox may run on
    while this launcher - its supervisor on the host - ends, and with it went the run's directory (its control socket:
    approvals, net allow, the kill switch) and every watch of the run. Fails closed instead: when Podman still lists a
    container of POD running (or does not answer), its network is cut through its control socket (the kill switch
    OUTLIVED_CUT, on behalf of OUTLIVED_BY); when that is not confirmed, the pod is killed. A sandbox that still runs
    then keeps its run directory and its folders (unless_outlived; liveness.discard removes them once it has ended),
    gets the reason recorded there (liveness.SUPERVISOR_END, which sandbox-ai list and doctor say), and the human is
    told: launcher.log, this terminal (a session's: supervisor.log) and a desktop notification. Its end is not
    recorded (it has not ended): list shows it orphaned. The record ({"why", "cut", ...}), or None when nothing of it
    runs any more."""
    starts = load_starts_module()
    live = starts.module("liveness")
    if live.pod_live(pod, a.podman_url, fresh=True) is False:
        return None
    directory = getattr(a, "control_dir", None)
    cut, error = None, None
    if directory is not None and (Path(directory) / "run.json").is_file():
        net = starts.module("net")
        try:
            record = {**json.loads((Path(directory) / "run.json").read_text()), "directory": str(directory)}
            cut = net.cut_label((net.cut_one(record, OUTLIVED_CUT, OUTLIVED_BY) or {}).get("cut")) or None
        except Exception as exc:  # noqa: BLE001 - whatever stops the cut: the pod is ended instead
            error = printable(str(exc))[:300] or type(exc).__name__
    else:
        error = "the run has no control directory"
    if cut is None:
        LOG.warning("pod", f"the pod {pod} runs on and its network could not be cut ({error}): kill it")
        try:
            subprocess.run(podman_command(a, "pod", "kill", pod), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           check=False, timeout=OUTLIVED_KILL_SECONDS)
        except (OSError, subprocess.TimeoutExpired) as exc:
            LOG.warning("pod", f"podman pod kill {pod}: {LOG.exception_text(exc)}")
        if live.pod_live(pod, a.podman_url, fresh=True) is False:
            LOG.warning("pod", f"killed the pod {pod}, which Podman could not remove ({why}); sandbox-ai gc removes it")
            print(f"agent-sandbox: warning: Podman could not remove the pod {pod} ({printable(why)}): it was killed "
                  "instead; sandbox-ai gc removes it", file=sys.stderr)
            return None
    name = printable(current_run_name(a) if directory is not None else a.run_id) or a.run_id
    reason = f"Podman could not remove its pod {pod} at the end of the run ({why})"
    a.sandbox_outlived = {"why": reason, "cut": cut, "cut_error": error, "pod": pod}
    if directory is not None:
        live.record_supervisor_end(directory, reason, "launcher", cut=cut, cut_error=error, pod=pod, run=a.run_id)
    state = (f"its network is cut (kill switch {cut}): nothing leaves it" if cut else
             f"its network could not be cut ({error}) and Podman did not end it either - " + (
                 "the disk is full: free space first (sandbox-ai gc --check shows what can be freed)"
                 if live.disk_full(why) else f"end it now: podman pod rm --force {pod}"))
    text = (f"the sandbox {name} runs on without its supervisor: {printable(reason)}; {state}. Save your work in it, "
            f"then: sandbox-ai stop {name}, then: sandbox-ai resume {name}")
    LOG.error("pod", text)
    print(f"agent-sandbox: error: {text}", file=sys.stderr)
    with contextlib.suppress(Exception):
        approvals = load_approvals_module()
        if hasattr(approvals, "phone"):  # the phone channels (sandbox-ai notify): an alarm
            approvals.phone("alarms", "the sandbox runs on without its supervisor",
                            "network cut" if cut else "its network could not be cut", run=name)
        approvals.desktop_notification(f"sandbox-ai: {name} runs without its supervisor", text, alarm=True)
    return a.sandbox_outlived


def unless_outlived(a, function, *args):
    """FUNCTION(*ARGS) - a step of the run's cleanup that removes what is bound into its sandbox - unless the sandbox
    outlives this launcher (sandbox_outlived): its agent still works in it, and its run directory is how `sandbox-ai
    stop` finds it. Left for liveness.discard, which removes them once the run has ended for certain."""
    if getattr(a, "sandbox_outlived", None):
        return None
    return function(*args)


def stop_unused_servers(a):
    """When the run A ends (or its start fails after its servers came up): the MCP servers it reached or was started for
    that no other start uses (a helper, a team's board, a server of --mcp ...) are ended with it, where it was the last
    to use them - read from the registry of the runs that live (mcp.stop_unused), not counted. A server started on its
    own (sandbox-ai mcp start) stays. Returns the names ended; never an error of the run's end."""
    if not getattr(a, "mcp", None) or getattr(a, "probe", False) or getattr(a, "mcp_socket_dir", None):
        return []
    try:
        mcp = load_mcp_module()
        reached = [mcp_instance(a, name) for name in dict.fromkeys(a.mcp)]
        return [item["instance"] for item in mcp.stop_unused(ending=a.run_id, reached=reached) if item["stopped"]]
    except Exception as exc:  # noqa: BLE001 - the run's end goes on; sandbox-ai gc ends what is left
        LOG.warning("mcp", "the MCP servers nobody uses any more were not ended with the run", exc)
        return []


def keep_ended_answers(a):
    """The questions this run asked and what was answered, written to the state directory (approvals.keep_ended) before
    its run directory goes: they stay in the Approvals page's Allowed, Refused and Timed out tabs and in `approvals list
    --state ...` for 30 days, marked ended (the user, 2026-12-02). Never an error of the run's end."""
    try:
        directory = getattr(a, "control_dir", None)
        if directory and (Path(directory) / "approvals").is_dir():
            load_approvals_module().keep_ended(directory)
    except Exception:  # noqa: BLE001 - the end of the run goes on; what was answered is in its logs too
        pass


def remove_tree(path):
    """Remove the folder PATH as tempfile.TemporaryDirectory does: also entries that were made read-only (a kit's
    files, the agent's own); what cannot be removed stays (never an error of the run's end). Only below PATH is a
    mode changed."""
    top = os.path.abspath(path)
    if not os.path.isdir(top) or os.path.islink(top):
        return

    def writable(function, failed, _info):
        with contextlib.suppress(OSError):
            for folder in (os.path.dirname(failed), failed):
                if (folder == top or folder.startswith(top + os.sep)) and os.path.isdir(folder) and \
                        not os.path.islink(folder):
                    os.chmod(folder, 0o700)
            if os.path.isdir(failed) and not os.path.islink(failed):
                shutil.rmtree(failed, ignore_errors=True)  # (once: a folder that cannot go never loops)
            else:
                function(failed)
    shutil.rmtree(top, onerror=writable)


def bwrap_command(a, session, home):
    cmd = ["bwrap", "--unshare-all", "--unshare-user", "--uid", "0", "--gid", "0", "--cap-add", "ALL",
           "--as-pid-1", "--die-with-parent", "--clearenv", "--hostname", "agent-sandbox",
           "--ro-bind", "/usr", "/usr"]
    for path in ("/bin", "/sbin", "/lib", "/lib64", "/lib32"):
        p = Path(path)
        if p.is_symlink():
            cmd += ["--symlink", os.readlink(p), path]
        elif p.exists():
            cmd += ["--ro-bind", path, path]
    cmd += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/run",
            "--tmpfs", "/var/tmp", "--dir", "/etc", "--tmpfs", WORKSPACES_DIR]  # (the root: read-only at the end)
    if a.gui or a.gui_wayland:
        cmd += ["--tmpfs", "/dev/shm"]
    for path in ("/etc/ssl", "/etc/pki", "/etc/ca-certificates", "/etc/firejail", "/etc/localtime", "/etc/ld.so.cache", "/etc/login.defs"):
        if Path(path).exists():
            cmd += ["--ro-bind", path, path]
    for name in ("hosts", "resolv.conf", "nsswitch.conf", "passwd", "group"):
        cmd += ["--ro-bind", str(session / name), "/etc/" + name]
    # /sandbox its own tmpfs, read-only once everything below it is mounted (--remount-ro at the end): in the sandbox's
    # writable root the agent could put files beside the runtime, such as a bytecode cache (__pycache__) its parts ran.
    cmd += ["--tmpfs", "/sandbox"]
    cmd += [arg for part in ("runtime.py", *RUNTIME.PARTS) for arg in ("--ro-bind", str(HERE / part), f"/sandbox/{part}")] + [
            "--ro-bind", str(HERE / "mcp_bridge.py"), MCP_BRIDGE_PATH,  # the agent's MCP bridge (runtime.py's, small)
            "--ro-bind", str(HERE / "agent_helpers.py"), AGENT_HELPERS_PATH,  # its hooks, Git helper ... (runtime.py's)
            "--ro-bind-try", str(HERE / "public_suffix_list.dat"), "/sandbox/public_suffix_list.dat",  # runtime.py's
            "--ro-bind-try", str(HERE / "host_kinds.json"), "/sandbox/host_kinds.json",  # (runtime.host_kind: labels)
            "--ro-bind", str(session), "/sandbox/session", "--bind", str(home), "/root"]
    for index, (src, dest) in enumerate(workspace_targets(a)):
        cmd += ["--ro-bind" if workspace_mode(a, index) == "ro" else "--bind", str(Path(src).expanduser().resolve()),
                dest]
    for src, dest, _ in hidden_mounts(a, session):  # --hide: over what it matches in the workspaces, after them
        cmd += ["--ro-bind", str(src), dest]
    for src, dest, _ in toolchain_mounts(a, session):  # /opt/toolchains and each --toolchain on it (nosuid, nodev)
        cmd += ["--ro-bind", str(src), dest]
    for src, dest, mode in exchange_mounts(a, session):  # /mcp (read-only), /mcp/SERVER: a server's /work, each its own mount
        cmd += ["--ro-bind" if mode == "ro" else "--bind", str(src), dest]
    for value in a.mount:
        src, dest, mode = parse_mount(value)
        cmd += ["--ro-bind" if mode == "ro" else "--bind", src, dest]
    for src, dest, mode in getattr(a, "kit_mounts", []):
        cmd += ["--ro-bind" if mode == "ro" else "--bind", str(src), dest]
    if a.log_dir:
        cmd += ["--bind", str(a.log_dir.expanduser().resolve()), str(LOG_DIR)]
    if a.gui_vnc:
        cmd += ["--bind", str(a.gui_vnc.expanduser().resolve()), str(VNC_DIR)]
    if a.tmux_socket_dir:
        cmd += ["--bind", str(a.tmux_socket_dir.expanduser().resolve()), TMUX_DIR]
    if a.mcp_socket_dir:
        cmd += ["--bind", str(a.mcp_socket_dir.expanduser().resolve()), MCP_SERVE_DIR]
    if a.mcp_approvals_dir:
        cmd += ["--ro-bind", str(a.mcp_approvals_dir.expanduser().resolve()), MCP_APPROVALS_DIR]
    for name in dict.fromkeys(a.mcp):  # reached through the supervisor's relay (MCP_AGENT_DIR), never directly
        cmd += ["--ro-bind", str(mcp_socket_dir(mcp_instance(a, name))), f"{MCP_UPSTREAM_DIR}/{name}"]
    if hook_mount(a, session):  # the agent's managed configuration: its hooks, which it cannot change
        source, target = hook_mount(a, session)
        cmd += ["--ro-bind", str(source), target]
    for source, target in companion_hook_mounts(a, session):
        cmd += ["--ro-bind", str(source), target]
    for source, target in companion_managed_mounts(a, session):  # Hermes', Qwen Code's ... --with: read-only too
        cmd += ["--ro-bind", str(source), target]
    for source, target in telemetry_guard_mounts(a, session):  # the agents' managed configuration (telemetry off)
        cmd += ["--ro-bind", str(source), target]
    if a.gui_wayland:
        runtime = str(PurePosixPath(WAYLAND_TARGET).parent)
        cmd += ["--perms", "0700", "--dir", runtime, "--bind", str(wayland_socket()), WAYLAND_TARGET]
    if getattr(a, "proxy_dir", None):
        cmd += ["--ro-bind", str(a.proxy_dir), str(PROXY_DIR)]
        if package_guard_mount(a):
            cmd += ["--ro-bind", str(package_guard_mount(a)), str(PACKAGES_DIR)]
    if dns_lists_mount(a):
        cmd += ["--ro-bind", str(dns_lists_mount(a)), str(DNS_LISTS_DIR)]
    if getattr(a, "control_dir", None):
        cmd += ["--bind", str(a.control_dir), str(CONTROL_DIR)]
    if getattr(a, "browser_dir", None):
        cmd += ["--ro-bind", str(a.browser_dir), str(BROWSER_DIR)]
    for path, kind in devices(a):
        if kind == "cdi":
            raise ValueError("CDI devices need the Podman backend")
        cmd += ["--dev-bind", path, path]
    for directory in a.runtime:
        path = Path(directory).expanduser().resolve(strict=True)
        if not path.is_dir() or not any(base in path.parents for base in
                                        map(Path, ("/usr", "/opt", "/home", "/mnt", "/srv"))):
            raise ValueError("Invalid --runtime directory")
        cmd += ["--ro-bind", str(path), str(path)]
    # The last mounts, once each mount point is made: /sandbox, then the root itself (its /etc, say: an ld.so.preload
    # there would load the agent's library into every process the supervisor starts later) - as Podman's --read-only.
    cmd += ["--remount-ro", "/sandbox", "--remount-ro", "/"]
    for key, value in base_env().items():
        cmd += ["--setenv", key, value]
    return cmd + ["--chdir", "/work"]


TIOCSTI_SYSCTL = Path("/proc/sys/dev/tty/legacy_tiocsti")


def has_controlling_terminal():
    """bwrap keeps the caller's controlling terminal (reachable as /dev/tty) even with 0, 1 and 2 redirected."""
    try:
        os.close(os.open("/dev/tty", os.O_RDONLY | os.O_NOCTTY))
        return True
    except OSError:
        return False


def check_tiocsti():
    """bwrap keeps the caller's terminal; TIOCSTI on it would type commands into the host shell."""
    try:
        enabled = TIOCSTI_SYSCTL.read_text().strip() != "0"
    except OSError:
        enabled = True  # Kernels before 6.2 always allow TIOCSTI.
    if enabled:
        raise ValueError("This kernel lets programs inject input into a terminal (TIOCSTI); with bwrap the agent "
                         "could type commands into your shell. Use --backend podman, or run "
                         "`sysctl dev.tty.legacy_tiocsti=0` (kernel 6.2 or newer)")


def read_ready(fd, process, timeout=15):
    deadline = time.monotonic() + timeout
    data = b""
    while time.monotonic() < deadline:
        if select.select([fd], [], [], 0.1)[0]:
            chunk = os.read(fd, 65536)
            if not chunk:
                raise RuntimeError(f"Sandbox setup exited early (status {process.poll()})")
            data += chunk
            try:
                return json.loads(data)
            except (json.JSONDecodeError, RecursionError):
                if data == b"1":
                    return True
        if process.poll() is not None:
            raise RuntimeError(f"Sandbox setup failed with status {process.returncode}")
    raise RuntimeError("Timed out waiting for namespace/network setup")


def subordinate_range(kind):
    username = pwd.getpwuid(os.getuid()).pw_name
    for line in Path("/etc/sub" + kind).read_text().splitlines():
        fields = line.split(":")
        if len(fields) != 3 or fields[0] not in (username, str(os.getuid())):
            continue
        start, count = int(fields[1]), int(fields[2])
        if start > 0 and count >= 65536:
            return start, count
    raise ValueError(f"Bubblewrap + Firejail needs a delegated range of at least 65536 IDs in /etc/sub{kind}")


def configure_user_maps(pid):
    # Unlike bwrap's single-ID self-mapping (which permanently denies
    # setgroups), newgidmap permits setgroups when a delegated subgid range
    # is included. Firejail's drop_privs() requires this even as namespace root.
    for kind, real in [("uid", os.getuid()), ("gid", os.getgid())]:
        start, count = subordinate_range(kind)
        subprocess.run(["new" + kind + "map", str(pid), "0", str(real), "1",
                        "1", str(start), str(count)], check=True)
    if Path(f"/proc/{pid}/setgroups").read_text().strip() != "allow":
        raise RuntimeError("User namespace denies setgroups, which Firejail requires")


def run_bwrap(a, session, home):
    cmd = bwrap_command(a, session, home)
    info_r = info_w = maps_r = maps_w = -1
    gate_r = gate_w = ready_r = ready_w = -1
    child = slirp = None
    try:
        # Allocation itself can fail. Keep every successfully allocated pipe
        # inside the cleanup scope, even before the first process exists.
        info_r, info_w = os.pipe()
        maps_r, maps_w = os.pipe()
        gate_r, gate_w = os.pipe()
        ready_r, ready_w = os.pipe()
        prefix = limits_prefix(a)
        child = subprocess.Popen(prefix + cmd + ["--info-fd", str(info_w), "--userns-block-fd", str(maps_r), "--block-fd", str(gate_r),
                                       "/usr/bin/python3", "-I", "/sandbox/runtime.py", "--internal-bootstrap"],
                                 pass_fds=(info_w, maps_r, gate_r), env=user_bus_environment() if prefix else None)
        a.sandbox_pid = child.pid  # the memory watch finds the run's cgroup (systemd-run's scope) through it
        os.close(info_w)
        info_w = -1
        os.close(gate_r)
        gate_r = -1
        os.close(maps_r)
        maps_r = -1
        try:
            pid = int(read_ready(info_r, child)["child-pid"])
        except RuntimeError as exc:  # Bubblewrap's own message is above it
            note = engine_bind_note(a, "Bubblewrap")
            if note:
                raise RuntimeError(f"{exc}; {note}") from None
            raise
        a.running_pid = child.pid  # a canary's pause (canary.py) freezes this process tree
        configure_user_maps(pid)
        os.write(maps_w, b"1")
        os.close(maps_w)
        maps_w = -1
        if not a.offline:
            slirp = subprocess.Popen(slirp_command(a, pid, ready_w), pass_fds=(ready_w,),
                                     stdout=subprocess.DEVNULL)
            a.slirp_pid = slirp.pid  # (endcause.EndWatch: the network helper that may go before the sandbox)
            os.close(ready_w)
            ready_w = -1
            read_ready(ready_r, slirp)
        os.write(gate_w, b"1")
        os.close(gate_w)
        gate_w = -1
        return wait_child(child, heard=say_last_words)
    finally:
        with signals_deferred():
            stop_process(child)
            stop_process(slirp)
            for fd in (info_r, info_w, maps_r, maps_w, gate_r, gate_w, ready_r, ready_w):
                if fd >= 0:
                    os.close(fd)


def load_sessions_module():
    def load():
        # Launchers run with -I, so the script directory is not on sys.path.
        spec = importlib.util.spec_from_file_location("sandbox_sessions", HERE / "sessions.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        # This launcher for it (a kept start's directory, sessions.begin): it loaded agent_sandbox.py and the runtime
        # a second time, about 25 ms of a start.
        module._launcher = RunningLauncher()
        if RUN_MODULES is not None:  # (the run's starts.py and services.py, not a copy of each of its own: 2.5 MiB)
            module._starts_source, module._services_source = load_starts_module, load_services_module
        return module
    return once_per_run("sessions", load)  # (a session's start ran its 4 files 18 times: 4 ms each)


def load_canary_module():
    def load():
        spec = importlib.util.spec_from_file_location("sandbox_canary", HERE / "canary.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return once_per_run("canary", load)


_safeguards_module = None


def load_safeguards_module():
    global _safeguards_module
    if _safeguards_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_safeguards", HERE / "safeguards.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if run_module("activity") is not None:  # (the run's timeline module, not a second one: 0.5 MiB)
            module._modules.setdefault("activity", run_module("activity"))
        _safeguards_module = module
    return _safeguards_module


def start_safeguards(a, connection_log, cfg):
    """The run's safeguard watch (safeguards.py), started: every safeguard that refuses or ends something becomes a
    record (safeguards.jsonl) and a desktop warning, grouped and rate-limited. The values of the agent's secret
    variables (--env, --secret-env, and names like the activity log's) are redacted wherever they appear. None for a
    probe; never fails the launch."""
    if a.probe:
        return None
    try:
        S = load_safeguards_module()
        env, names = cfg.get("env") or {}, set(cfg.get("secret_names") or [])
        secret_values = [value for name, value in env.items() if isinstance(value, str) and
                         (name in names or re.search(r"token|secret|passw|api_?key|apikey|auth|credential|private"
                                                     r"|cookie|session_?key", name, re.I))]
        return S.Watch(a.run_id, log_dir=a.log_dir, control_dir=getattr(a, "control_dir", None),
                       connection_log=connection_log, notify=S.desktop_sender(load_approvals_module()),
                       secrets=secret_values).start()
    except Exception as exc:  # noqa: BLE001 - the run goes on without its safeguard records
        print(f"agent-sandbox: safeguards: not recorded: {printable(str(exc))[:300]}", file=sys.stderr)
        return None


def plant_canaries(a, home, cleanup):
    """The run's canary files (canary.py), planted in HOME and the workspaces; removed (or kept with a kept HOME)
    when CLEANUP ends. None when the run has none."""
    plan = load_canary_module().plant(a, home, argparse.Namespace(**globals()))
    if plan is None:
        return None
    def finish():
        for note in plan.finish():
            print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    cleanup.callback(finish)
    for note in plan.notes:
        print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    return plan if plan.entries else None


def load_activity_module():
    """activity.py, once per run (once_per_run)."""
    def load():
        spec = importlib.util.spec_from_file_location("sandbox_activity", HERE / "activity.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        # This launcher and its runtime for it: the run's timeline loaded the runtime a second time to redact its
        # record. The run's canary.py too, when it has one (once_per_run).
        module._modules.update(runtime=RUNTIME, agent_sandbox=RunningLauncher())
        if run_module("canary") is not None:
            module._modules.setdefault("canary", run_module("canary"))
        return module
    return once_per_run("activity", load)


def canary_token_values(a):
    """The tokens of this run's canaries (canary.py: its record, written when they were planted): masked in the
    timeline whatever redact_activity says. [] without canaries; never fails."""
    try:
        canary = load_canary_module()
        record = canary.read_json(canary.run_state(a.run_id)) or {}
        return [token for entry in record.get("canaries", []) if isinstance(entry, dict)
                for token in (entry.get("tokens") or {}).values() if isinstance(token, str)]
    except Exception:  # noqa: BLE001 - the timeline goes on without them
        return []


def masked_values_for_config(a):
    """The canary tokens config.json carries: none. They are told to the supervisor in the run's folder (masked-values.json,
    0600, in the control directory the agent cannot look into): config.json is readable by every program of the sandbox,
    and a list of the decoys in its reach lets it take every secret but them (report NV39). Without such a folder (a probe,
    an MCP server's sandbox) or when it cannot be written, the tokens stay in config.json as before; never fails."""
    tokens = canary_token_values(a)
    control = getattr(a, "control_dir", None)
    if not tokens or not control or not Path(control).is_dir():
        return tokens
    try:
        load_canary_module().write_json(Path(control) / "masked-values.json", {"values": tokens})
    except Exception as exc:  # noqa: BLE001 - the tokens stay in the configuration: masked, as before
        LOG.info("start", f"the canary tokens are in the configuration, not in the run's folder: {printable(exc)}")
        return tokens
    return []


def start_activity(a, home, log_name, cfg):
    """The timeline of this run (activity.py) while the agent works, or None: for agent sandboxes with a log
    directory. Never fails the launch."""
    if not a.log_dir or not kits_apply(a):
        return None
    try:
        return load_activity_module().start(a, home, log_name, cfg["env"], cfg["secret_names"],
                                            [{"host": str(src), "sandbox": str(dest)}
                                             for src, dest in workspace_targets(a)],
                                            learn=LOG.secret,  # (a secret given as a variable while it runs)
                                            redact=redact_activity(a), masked=canary_token_values(a))
    except Exception as exc:  # noqa: BLE001 - the sandbox runs without a timeline
        print(f"agent-sandbox: activity: not recorded: {printable(exc)}", file=sys.stderr)
        return None


_devices_module = None


def load_devices_module():
    """devices.py (sysfs identity of devices, the run's device grants and their watcher), loaded once."""
    global _devices_module
    if _devices_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_devices", HERE / "devices.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _devices_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _devices_module = loaded
    return _devices_module


def start_devices(a):
    """The run's device grants in devices.json and its device rules in device-rules.json (both in the run's
    directory, for `sandbox-ai devices` and the watcher); the run record when a watcher is needed (a device on
    USB to follow through unplug and replug, or one held for a question), else None."""
    rules = [{"name": source["name"], "version": 1, **audit_mode(source),
              "defaults": {"devices": source["defaults"]["devices"]}, "devices": source["devices"]} for source in load_rulesets(a)
             if source["devices"] or source["defaults"]["devices"] != "allow"]
    path = a.control_dir / "device-rules.json"
    path.write_text(json.dumps(rules))
    path.chmod(0o600)
    grants = device_grants(a) if (a.device or a.gpu) and kits_apply(a) else []
    record = {**json.loads((a.control_dir / "run.json").read_text()), "directory": str(a.control_dir)}
    if not grants:
        return None
    module = load_devices_module()
    module.start_grants(record, grants)
    return record if any(g.get("track") or g["state"] == "held" for g in grants) else None


def start_mcp_servers(mcp, a, names, behind, progress):
    """Start the MCP servers NAMES of the start A (each behind the VPN BEHIND[name], if any): each begun in turn
    (mcp.begin_running: its sandbox or bridge started, its lock held), then waited for in the same order - their
    sandboxes come up side by side (a start with three command servers waited for three sandbox starts one after
    another). Each one begun is waited for, also when a later one fails to begin or an earlier one to come up (its
    lock let go, its network checked); then the first server's error in their order is raised."""
    waits, failed = [], None
    for number, name in enumerate(names):
        progress.step(f"starting the MCP server {printable(name)} (its image is pulled once, its sandbox started)"
                      + (f" behind the VPN {printable(behind[name])}" if behind.get(name) else ""))
        try:
            waits.append(mcp.begin_running(name, a, vpn=behind.get(name)))
        except Exception as exc:  # noqa: BLE001 - raised below, once those begun are waited for
            LOG.warning("mcp", f"the MCP server {name} could not be started for the start", exc)
            failed = (number, exc)
            break
    if len(waits) > 1:
        progress.step(f"waiting for the MCP servers {', '.join(printable(name) for name in names[:len(waits)])}")
    for number, wait in enumerate(waits):
        begun = time.monotonic()
        try:
            wait()
            LOG.info("mcp", f"the MCP server {names[number]} is up for the start (waited {time.monotonic() - begun:.1f} s)")
        except Exception as exc:  # noqa: BLE001 - the earliest server's error is raised
            if getattr(exc, "launch_logged", False):  # (mcp.py said why, in the line before)
                LOG.warning("mcp", f"the MCP server {names[number]} did not come up for the start "
                                   f"({type(exc).__name__}, said above)")
            else:
                LOG.warning("mcp", f"the MCP server {names[number]} did not come up for the start", exc)
            if failed is None or number < failed[0]:
                failed = (number, exc)
    if failed is not None:
        raise failed[1]


def load_mcp_module():
    def load():
        spec = importlib.util.spec_from_file_location("sandbox_mcp", HERE / "mcp.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module._launcher = RunningLauncher()  # (as load_sessions_module: every start asks it, for the agent's configuration)
        if RUN_MODULES is not None:  # (the run's team.py, its starts.py's: not a copy of its own)
            module._team_source = lambda: load_starts_module().module("team")
        return module
    return once_per_run("mcp", load)  # (a start with an MCP server asked for it six times: 30 ms)


def launcher_namespace():
    """This launcher as other modules see it (what a caller replaced in it included)."""
    return argparse.Namespace(**globals())


def load_vpn_module():
    """vpn.py, which sees this launcher as loaded (what a caller replaced in it included)."""
    def load():
        spec = importlib.util.spec_from_file_location("sandbox_vpn", HERE / "vpn.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.launcher = lambda: argparse.Namespace(**globals())
        return module
    return once_per_run("vpn", load)


# The run whose supervisor this launcher is, while its sandbox runs: {"dir": its start's directory (~/.local/state,
# which a logout keeps), "run": its run id} - where its last words go at SIGTERM or SIGHUP (endcause.last_words).
END_RECORD = {}


def terminate(signum, _frame):
    # SIGTERM/SIGHUP become a normal exit, so every cleanup in a finally block
    # runs (pod removal, temporary state, Claude write-back), even during startup.
    say_last_words(signum)
    raise SystemExit(128 + signum)


def say_last_words(signum):
    """The supervisor got SIGNUM (SIGTERM or SIGHUP; itself, or passed on to its sandbox by wait_child): once per
    run, its last words - the signal, its parent, whether the system or your user session is stopping - in its
    start's directory and on standard error (its supervisor.log)."""
    if END_RECORD.get("run") and signum in (signal.SIGTERM, signal.SIGHUP) and not END_RECORD.get("said"):
        END_RECORD["said"] = True
        try:
            line = load_endcause_module().last_words(signum, END_RECORD["run"], END_RECORD.get("dir"),
                                                     runtime_dir=END_RECORD.get("runtime"))
            print(f"agent-sandbox: {printable(line)}", file=sys.stderr, flush=True)
            LOG.warning("start", line)
        except Exception:  # noqa: BLE001 - nothing may keep the clean-up from running
            pass


def end_commands(a, cause):
    """[{"at", "command"}]: the agent's newest shell commands from its kept HOME (A's --state-dir: its transcripts)
    since the run started, secrets in them masked, when CAUSE (endcause.at_end) is a signal its supervisor did not get
    - a process in the sandbox (often the agent's own kill or pkill) or one aimed at it; [] for any other end
    (user report 2026-12-03: "the agent was ended by SIGTERM: from whom is not known")."""
    cause_module = load_endcause_module()
    if not isinstance(cause, dict) or cause.get("ended_by") != "signal" \
            or cause_module.AGENT_SIGNAL_TEXT not in str(cause.get("evidence") or ""):
        return []
    home = getattr(a, "state_dir", None)
    if not home:
        return []
    facts = getattr(a, "start_facts", None) or {}
    since = facts.get("started") if isinstance(facts.get("started"), (int, float)) else None
    try:
        found = cause_module.agent_commands(Path(home).expanduser(), since=since, width=4000)
    except (OSError, ValueError, RuntimeError):
        return []
    return [{"at": entry["at"], "command": printable(RUNTIME.redact_log_line(entry["command"]))[:300]}
            for entry in found]


def start_failure(exc, seconds, supervisor):
    """(level, text) of the launcher.log line of a start that failed with EXC after SECONDS: its terminal gone (EIO,
    the window closed) is said as that - a WARNING for a start that only waited on a session, which runs on (user
    report 2026-12-03: an ERROR "refused or failed after 80522.6 s: (5, 'Input/output error')"); SUPERVISOR: this
    launcher is the run's supervisor, whose terminal gone ends the run (an ERROR)."""
    if isinstance(exc, OSError) and exc.errno == errno.EIO:
        if supervisor:
            return "ERROR", f"its terminal went away after {seconds:.1f} s (input/output error): the run ends with it"
        return "WARNING", (f"its terminal went away after {seconds:.1f} s (input/output error, the window closed): a "
                           "session runs on without it (sandbox-ai attach NAME)")
    return "ERROR", f"refused or failed after {seconds:.1f} s"


def note_run_start(a, cleanup):
    """The run's facts at its start in its start's directory (endcause.END_FACTS: `sandbox-ai why` after an end that
    nobody recorded) and where its last words go (END_RECORD), until the run ends."""
    key = getattr(a, "start_key", None) or getattr(a, "start_id", None)
    try:
        directory = load_sessions_module().session_dir(key) if key else None
    except ValueError:
        directory = None
    if directory is None or not directory.is_dir() or directory.is_symlink():
        directory = None
    program = shutil.which("podman") if a.backend == "podman" and local_engine(a) else None
    a.start_facts = load_endcause_module().start_facts(a.run_id, program)
    # Where its connection log goes and its model API's hosts: the provider's side of its end (endcause.provider_of).
    a.start_facts.update(logs=str(Path(a.log_dir).expanduser()) if a.log_dir else None,
                         model_hosts=[*PROVIDERS.get(a.agent, ()), *(getattr(a, "llm_pins", None) or {})][:40])
    if directory is not None:
        load_endcause_module().write_record(directory, load_endcause_module().END_FACTS, a.start_facts)
    END_RECORD.clear()
    runtime = os.environ.get("XDG_RUNTIME_DIR")  # (its runtime folder gone at the signal: your user session ended)
    END_RECORD.update({"dir": str(directory) if directory else None, "run": a.run_id,
                       "runtime": runtime if runtime and os.path.isdir(runtime) else None})
    cleanup.callback(lambda run=a.run_id: END_RECORD.clear() if END_RECORD.get("run") == run else None)
    start_life_signs(a, cleanup, directory)


def start_life_signs(a, cleanup, directory, environ=None):
    """While the run goes, its supervisor's life signs in its start's DIRECTORY (lifesigns.py): faulthandler's and
    an uncaught error's tracebacks in crash.log (a fatal signal or a fault of its own is named with its place), and
    every lifesigns.BEAT seconds its heartbeat (when it was last alive, its memory, the host's) - what `sandbox-ai why`
    says of a supervisor that ended without a word. None without a directory or with SANDBOX_AI_CRASH_CAPTURE=0 (the
    tests); else (capture, heartbeat), stopped by CLEANUP."""
    environ = os.environ if environ is None else environ
    if directory is None or environ.get("SANDBOX_AI_CRASH_CAPTURE") == "0" or getattr(a, "dry_run", False):
        return None
    try:
        life = load_lifesigns_module()
        capture = life.CrashCapture(directory, a.run_id).start()
        beat = life.Heartbeat(directory, a.run_id).start()
    except Exception as exc:  # noqa: BLE001 - life signs are never in the way of a run
        LOG.debug("start", "its life signs (crash.log, heartbeat) could not be kept", exc)
        return None
    cleanup.callback(capture.stop)
    cleanup.callback(beat.stop)
    return capture, beat


_lifesigns_module = None


def load_lifesigns_module():
    """lifesigns.py: a supervisor's crash.log, heartbeat and the kills sandbox-ai sends."""
    global _lifesigns_module
    if _lifesigns_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_lifesigns", HERE / "lifesigns.py")
        with LOADING:
            if _lifesigns_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _lifesigns_module = loaded
    return _lifesigns_module


def start_end_watch(a, memory_watch=None):
    """The run's EndWatch (endcause.py: its network helper, pasta or slirp4netns, and whether it went before the
    sandbox), or None: only where this host's kernel runs the sandbox (local_engine)."""
    if not local_engine(a) or a.offline or getattr(a, "network", None) not in (None, "", "pasta"):
        return None

    def locate():
        if a.backend != "podman":
            return getattr(a, "sandbox_pid", None)
        known = [pid for pid in getattr(memory_watch, "protected", None) or () if pid]
        return known[0] if known else podman_agent_pid(a, pod_name(a))

    def gone(line):
        LOG.warning("start", line)
        if a.tmux_socket_dir:  # a session: its supervisor.log (a run in this terminal: the agent has the terminal)
            print(f"agent-sandbox: warning: {printable(line)}", file=sys.stderr, flush=True)
    return load_endcause_module().EndWatch(locate, helper=lambda: getattr(a, "slirp_pid", None), gone=gone).start()


CLEANUP_SIGNALS = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)


@contextlib.contextmanager
def signals_deferred():
    """Hold SIGTERM, SIGHUP and SIGINT while cleanup runs and deliver them afterwards: an interrupted
    `podman pod rm` or slirp4netns stop leaves the pod or the process behind.

    Commands run inside (podman pod rm) inherit the blocked mask (exec keeps it). That is intended:
    Ctrl-C and a terminal hangup reach the whole foreground process group, podman included, and podman
    must finish its job too; it exits when done, so nothing long-lived keeps the mask."""
    if threading.current_thread() is not threading.main_thread():
        # Python runs signal handlers in the main thread only; a mask set here would not hold them.
        yield
        return
    caught, previous = [], {}
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, CLEANUP_SIGNALS)
    try:
        for sig in CLEANUP_SIGNALS:
            if signal.getsignal(sig) not in (signal.SIG_IGN, None):
                # The mask covers this thread only: a signal sent to the process can still land on a
                # helper thread (approval notifications), and CPython then runs the handler here.
                previous[sig] = signal.signal(sig, lambda signum, _frame: caught.append(signum))
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)  # signals held by the mask arrive here
        for sig in dict.fromkeys(caught):
            signal.raise_signal(sig)


# Arguments that print something and exit instead of starting the agent's interface.
NON_INTERACTIVE_ARGS = {"-p", "--print", "--version", "-v", "-V", "--help", "-h"}


def interactive_args(agent, args):
    """True if the agent arguments start the agent's interactive interface: options (with their values)
    only. A subcommand or prompt (claude mcp list, codex exec, opencode run, a first message) or an
    option we do not know with a value may run something that exits, whose output tmux would hide."""
    sessions = load_sessions_module()
    # (an interactive session's first task - OpenCode's --prompt TEXT - takes a value as well)
    values = sessions.VALUE_OPTIONS[agent] | sessions.PROMPT_OPTIONS.get(agent, set())
    # One task and exit, also as NAME=VALUE (Hermes' --oneshot=TASK, Qwen Code's --prompt TASK: sessions.py's own).
    one_shot = {*NON_INTERACTIVE_ARGS, "-z", "--oneshot", *sessions.ONE_SHOT_OPTIONS.get(agent, ())}
    index = 0
    while index < len(args):
        arg = args[index]
        if not arg.startswith("-") or arg == "-" or arg in NON_INTERACTIVE_ARGS or arg.split("=", 1)[0] in one_shot:
            return False
        index += 2 if arg in values else 1
    return True


def resolve_keep(a):
    """Whether this start keeps its HOME (a.keep_home), and a note when an option is ignored: --session always
    does; else --keep/--no-keep or the project file's "keep" as chosen, by default yes. Never for a session's
    own supervisor or an MCP server (their HOME is chosen for them), probes or a HOME of your own (--state-dir,
    which stays anyway); the administrator's policy forbid_keep and the security mode paranoid discard every
    HOME (paranoid refuses --keep and --session, and a rebirth of a kept HOME)."""
    if a.tmux_socket_dir or a.mcp_socket_dir or a.probe:
        a.keep_home = False
        if getattr(a, "mode", None) == "paranoid" and kept_start_dir(a) is not None:
            # A rebirth of a kept start whose mode is paranoid now (its options, project file or defaults).
            raise ValueError("the security mode paranoid keeps no HOME beyond a run, so this start's kept HOME "
                             "cannot be used again; start anew (its HOME is discarded at the end), or choose a laxer "
                             "mode (--mode high keeps HOMEs)")
        return None
    if getattr(a, "mode", None) == "paranoid":
        a.keep_home = False  # every start discards its HOME (an explicit --keep was refused by modes.check)
        return None
    if a.state_dir:
        a.keep_home = False
        return "--keep has no effect with --state-dir: that HOME is yours and stays anyway" if a.keep else None
    if getattr(a, "forbid_keep", False):
        a.keep_home = False
        return ("the administrator's policy discards the HOME when the start ends (forbid_keep); --keep is ignored"
                if a.keep else None)
    if a.session is not None:
        a.keep_home = True
        return "--session keeps its HOME; --no-keep is ignored" if a.keep is False else None
    a.keep_home = a.keep is not False
    return None


def prefetch_new_key(a):
    """A new session (a detachable start without --session; not a dry run, not --fix-plan) asks Podman for the
    volumes of ARTEX's data once its checks are done (sessions.new_key): asked now in a thread of its own, while the
    checks run - sessions.artex_volume_keys waits for that answer. Only where this launcher runs as the program (its
    sessions.py is the one the start uses). True if asked."""
    if RUN_MODULES is None or not detachable(a) or a.dry_run or a.session is not None or getattr(a, "fix_plan", False):
        return False
    threading.Thread(target=load_sessions_module().artex_volume_keys, daemon=True).start()
    return True


def plan_kept_home(a):
    """A kept start in the foreground (a task, no terminal, --no-tmux) gets its start directory's home/ as
    --state-dir, chosen before the checks so that they cover it like any --state-dir (sessions.begin makes it)."""
    if not a.keep_home or detachable(a) or a.dry_run or a.state_dir:
        return False
    if not re.fullmatch(SESSION_NAME, a.start_name or ""):
        return False  # validate() refuses the name
    sessions = load_sessions_module()
    a.start_key = sessions.new_key(a.start_name)
    a.state_dir = sessions.session_dir(a.start_key) / "home"
    a.foreground_start = True
    return True


def expire_kept(a, defaults):
    """With "keep_days" in your defaults file: remove the stopped kept starts unused for longer (starts.gc);
    the names of those removed. Not for plans, probes and the starts of sessions and MCP servers."""
    days = defaults.get("keep_days")
    if not days or a.dry_run or a.probe or a.tmux_socket_dir or a.mcp_socket_dir:
        return []
    try:
        return [entry["name"] for entry in load_starts_module().gc(days, expired_only=True)["removed"]]
    except Exception as exc:  # noqa: BLE001 - an expiry that fails must not stop a start
        print(f"agent-sandbox: kept starts not expired: {printable(exc)}", file=sys.stderr)
        return []


def expiry_notice(a, defaults):
    """Without keep_days in your defaults: while the default expiry's grace runs (starts.expiry_notice), say once a day
    which kept starts sandbox-ai gc and its daily pass remove from when on, and how to keep them. Not for plans,
    probes and the starts of sessions and MCP servers; never fatal."""
    if "keep_days" in defaults or a.dry_run or a.probe or a.tmux_socket_dir or a.mcp_socket_dir:
        return None
    try:
        text = load_starts_module().expiry_notice()
    except Exception:  # noqa: BLE001 - a notice that fails must not stop a start
        return None
    if text:
        print(f"agent-sandbox: note: {printable(text)}", file=sys.stderr)
    return text


def log_days_notice(a, defaults):
    """Without log_days in your defaults: while the default age limit of the logs waits out its grace
    (starts.log_days_notice), say once a day from when sandbox-ai gc and its daily pass remove the logs older than 30
    days, and how to keep them. Not for plans, probes and the starts of sessions and MCP servers; never fatal."""
    if "log_days" in defaults or a.dry_run or a.probe or a.tmux_socket_dir or a.mcp_socket_dir:
        return None
    try:
        text = load_starts_module().log_days_notice()
    except Exception:  # noqa: BLE001 - a notice that fails must not stop a start
        return None
    if text:
        print(f"agent-sandbox: note: {printable(text)}", file=sys.stderr)
    return text


def kept_start_dir(a):
    """The directory of the start whose kept HOME this run uses (a session's or a task's), or None."""
    key = getattr(a, "start_key", None) or a.start_id
    if not key or not a.state_dir:
        return None
    directory = load_sessions_module().session_dir(key)
    try:
        same = Path(a.state_dir).expanduser().resolve() == (directory / "home").resolve()
    except OSError:
        return None
    return directory if same else None


_lint_module = None


def load_lint_module():
    """lint.py: the hidden-text checker (invisible and bidi characters, instruction phrasing aimed at the model)."""
    global _lint_module
    if _lint_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_lint", HERE / "lint.py")
        with LOADING:
            if _lint_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _lint_module = loaded
    return _lint_module


def check_instruction_files(a, report=None, say=None):
    """Before the agent reads them: the workspaces' agent instruction files (CLAUDE.md, AGENTS.md, .cursorrules,
    .github/copilot-instructions.md, .claude/skills ...) through the hidden-text checker (lint.py). Each workspace with
    findings: a warning (SAY, default: standard error) and a safeguard record of kind hidden-text (REPORT: the
    safeguard watch's report). Nothing is changed or refused: the human decides. The findings ([(sandbox path,
    finding)]); never fails the start."""
    if not kits_apply(a):
        return []
    say = say or (lambda line: print(f"agent-sandbox: {line}", file=sys.stderr))
    lint, found = load_lint_module(), []
    for source, target in workspace_targets(a):
        try:
            findings = lint.check_instructions(Path(source).expanduser())
        except Exception as exc:  # noqa: BLE001 - the start goes on; say that nothing was checked
            say(f"warning: the agent instruction files in {printable(target)} could not be checked: "
                f"{printable(str(exc))[:200]}")
            continue
        if not findings:
            continue
        found += [(target, item) for item in findings]
        files = sorted({item["file"] for item in findings})
        say(f"warning: hidden text in the agent instruction files of {printable(target)} "
            f"({lint.summary(findings)}): the agent reads these files on its own - look at them before you trust "
            f"what it does with them (the escapes show what is invisible):")
        for line in lint.lines(findings, limit=8):
            say(f"  {target}/{printable(line)}")
        if report is not None:
            with contextlib.suppress(Exception):
                report("hidden-text", f"{', '.join(files[:4])}{' ...' if len(files) > 4 else ''} in {target}",
                       f"{lint.summary(findings)}; first: {lint.line_of(findings[0])}",
                       f"look at the files in {source} (the record's details show the escapes); nothing was changed "
                       "and the start went on", target=target,
                       details={"findings": len(findings), "files": len(files), "first": lint.line_of(findings[0])})
    return found


_hide_module = None


def load_hide_module():
    """hide.py: --hide GLOB, the workspace files kept out of the agent's sight."""
    global _hide_module
    if _hide_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_hide", HERE / "hide.py")
        with LOADING:
            if _hide_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _hide_module = loaded
    return _hide_module


def hide_glob(value):
    """--hide VALUE checked (hide.check_glob), for argparse."""
    try:
        return load_hide_module().check_glob(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


HIDDEN_DIR = "hidden"  # in the session folder: the empty file and folder mounted over what --hide matches


def plan_hidden(a, session=None, say=None):
    """--hide: what the globs match in each workspace now (hide.plan; before the canaries are planted, so a canary
    .env is never hidden), said (SAY, default: standard error); with SESSION the empty read-only file and folder that
    are mounted over them are made there. Matches whose path a Podman bind cannot carry (a comma, a line break) are
    left out, said. Sets a.hide_plan; returns it ({"hidden", "notes"})."""
    say = say or (lambda line: print(f"agent-sandbox: {line}", file=sys.stderr))
    globs = list(dict.fromkeys(getattr(a, "hide", None) or []))
    if not globs or not kits_apply(a):
        a.hide_plan = {"hidden": [], "notes": []}
        return a.hide_plan
    module = load_hide_module()
    targets = [(Path(src).expanduser().resolve(), dest) for src, dest in workspace_targets(a)]
    plan = module.plan(targets, globs, module.memory_root())
    refuse = list(plan["refuse"])
    kept = []
    for item in plan["hidden"]:
        if any(c in item["sandbox"] for c in (",", "\n", "\r")):
            if item.get("remembered"):  # hidden before, now where a mount cannot carry it: the agent defeated --hide
                where = item.get("host_to") or str(Path(item["workspace"]) / item["path"])
                back = Path(item.get("host_from") or where)
                refuse.append(f"--hide {item['glob']}: {item.get('moved_from') or item['sandbox']} was hidden at an "
                              f"earlier start and now lies at {where}, a path with a comma or line break that a "
                              f"sandbox mount cannot carry, so it would be readable. Rename it back (mv "
                              f"{shlex.quote(where)} {shlex.quote(str(back))}), or drop --hide {item['glob']}")
            else:
                plan["notes"].append(f"{printable(item['sandbox'])}: not hidden (a comma or line break in its path)")
        else:
            kept.append(item)
    if refuse:
        raise ValueError("a file hidden by --hide is out of reach of its mount; the start is refused:\n  "
                         + "\n  ".join(printable(line) for line in refuse))
    plan["hidden"] = kept
    if session is not None and kept:
        directory = Path(session) / HIDDEN_DIR
        (directory / "dir").mkdir(mode=0o755, parents=True, exist_ok=True)
        (directory / "file").write_bytes(b"")
        (directory / "file").chmod(0o444)
        (directory / "dir").chmod(0o555)
    a.hide_plan = plan
    if session is not None:  # kept host side for the next start: the agent may move the folders (hide.py)
        module.remember(module.memory_root(), [host for host, _ in targets], kept)
    for line in plan["rehidden"]:
        say(f"re-hidden (--hide): {printable(line)}")
    if kept:
        shown = [item["sandbox"] for item in kept]
        say(f"hidden from the agent (--hide): {', '.join(printable(path) for path in shown[:10])}"
            + (f" and {len(shown) - 10} more" if len(shown) > 10 else "")
            + " (an empty read-only file or folder in their place; files made later are not hidden)")
    else:
        say(f"--hide {', '.join(printable(glob) for glob in globs)}: nothing matches in the workspaces now")
    for note in plan["notes"]:
        say(f"warning: {printable(note)}")
    return plan


def hidden_mounts(a, session):
    """[(source, target, "ro")]: the empty file or folder of SESSION over each path a.hide_plan hides, mounted after
    the workspaces (Podman and Bubblewrap alike)."""
    directory = Path(session) / HIDDEN_DIR
    return [(directory / ("dir" if item["kind"] == "dir" else "file"), item["sandbox"], "ro")
            for item in (getattr(a, "hide_plan", None) or {}).get("hidden", [])]


_workspace_review_module = None


def load_workspace_review_module():
    """workspace_review.py: what the agent changed in the workspaces that the host runs or trusts."""
    global _workspace_review_module
    if _workspace_review_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_workspace_review", HERE / "workspace_review.py")
        with LOADING:
            if _workspace_review_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                if RUN_MODULES is not None:  # (the run's lint.py, not a copy of its own: its patterns compiled once)
                    loaded._lint_source = load_lint_module
                _workspace_review_module = loaded
    return _workspace_review_module


def record_workspace_review(a):
    """Right before the agent runs: the files of each workspace the host runs or trusts (Git hooks and configuration,
    editor tasks, agent settings, build scripts, CI workflows, instruction files), recorded on the host
    (workspace_review.record); None for a probe or an MCP server's sandbox, or when it fails (said, never fatal)."""
    if not kits_apply(a):
        return None
    try:
        module = load_workspace_review_module()
        manifest = module.record([Path(src).expanduser().resolve() for src, _ in workspace_targets(a)])
        if getattr(a, "run_id", None):  # for a restart of the agent while it runs (kits_live.restart_agent)
            try:
                module.save_start(a.run_id, manifest)
            except (OSError, ValueError) as exc:
                print(f"agent-sandbox: warning: the workspace files were not kept for a restart's check "
                      f"({printable(str(exc))})", file=sys.stderr)
        return manifest
    except Exception as exc:  # noqa: BLE001 - the run goes on without a review
        print(f"agent-sandbox: warning: the workspace files the host trusts were not recorded ({printable(str(exc))}); "
              "there is no review of them after this run", file=sys.stderr)
        return None


def review_workspaces_after_run(a, manifest, report=None, say=None):
    """After the run: every change to the files record_workspace_review recorded, said with its diff (SAY, default:
    standard error), as one safeguard record of kind workspace-review (REPORT: the safeguard watch's) and a line of
    the log directory's workspace-review.jsonl (sandbox-ai workspace review). Nothing is reverted. The changes."""
    if getattr(a, "run_id", None):  # (the start's record for a restart's check: the run is over)
        load_workspace_review_module().drop_start(a.run_id)
    if not manifest:
        return []
    say = say or (lambda line: print(f"agent-sandbox: {line}", file=sys.stderr))
    module = load_workspace_review_module()
    mapping = {str(Path(src).expanduser().resolve()): dest for src, dest in workspace_targets(a)}
    try:
        changes = module.compare(manifest, mapping)
    except Exception as exc:  # noqa: BLE001 - said as a change would be: look yourself
        say(f"warning: the workspace files the host trusts could not be compared ({printable(str(exc))}); check "
            ".git/hooks, .git/config, .vscode, .claude and the like before you run anything from the workspace")
        return []
    if not changes:
        return []
    say(f"warning: the agent changed {len(changes)} file(s) of the workspace that your host runs or trusts - look "
        "at them before your next commit, IDE start or install (nothing was reverted):")
    for line in module.summary_lines(changes):
        say(f"  {printable(line)}")
    where = None
    if a.log_dir:
        try:
            where = module.save(Path(a.log_dir).expanduser(), a.run_id, changes)
        except OSError as exc:
            say(f"warning: the workspace review was not saved: {printable(str(exc))}")
    try:  # the before-state for Restore: in sandbox-ai's state folder, which no sandbox reaches (never the log folder)
        module.keep_before(Path(a.log_dir).expanduser() if a.log_dir else
                           default_log_dir(Path(workspace_targets(a)[0][0]).expanduser().resolve()), a.run_id, changes)
    except (OSError, ValueError, IndexError) as exc:
        say(f"warning: the files' state at the start was not kept: a restore needs the start's checkpoint "
            f"({printable(str(exc))})")
    if report is not None:
        paths = [f"{item['sandbox']}/{item['path']}" for item in changes]
        with contextlib.suppress(Exception):
            report("workspace-review", f"{', '.join(paths[:4])}{' ...' if len(paths) > 4 else ''}",
                   f"{len(changes)} file(s) the host runs or trusts changed during the run: {changes[0]['why']}",
                   "look at the diffs: sandbox-ai workspace review" + (f" --log-dir {where.parent}" if where else "")
                   + "; restore a file from the start's checkpoint: sandbox-ai checkpoint restore",
                   target=changes[0]["sandbox"], details={"changes": len(changes), "first": paths[0][:200]})
    return changes
