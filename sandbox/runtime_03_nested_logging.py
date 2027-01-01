# Part 3 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
# --- nested containers (the launcher's --nested-containers) -------------------------------------------------------
#
# The agent becomes root of a user namespace of its own, made here before Firejail starts and entered by the guard
# after Firejail is verified (enter_nested_userns), with a mount namespace of that user namespace. Its root is the sandbox's root (the agent's own ID, your user on
# the host), its other IDs are the sandbox's subordinate IDs but RESERVED: the connection proxy's (the redirect to
# the proxy skips its connections), PulseAudio's and tor's (the kill switch lets tor's connections out). No process
# of the agent can take those on, its containers' included. Its capabilities count only in that namespace and in
# what is made in it: the sandbox's network namespace with the firewall, Firejail's mounts and every process outside
# belong to the sandbox's namespace, where it has none. Its containers share its network namespace (or reach the
# network through slirp4netns or pasta running there): what they send meets the firewall and the proxy like its
# own connections.
#
# The kernel mounts /proc (and /sys) for a new namespace only where one is already fully visible (mount_too_revealing),
# and Firejail's /proc has mounts over parts of it: a fresh one is mounted below NESTED_HIDDEN, under a tmpfs that
# hides it from the agent (in the agent's namespace that tmpfs is locked: it cannot be taken away).
NESTED_DIR = Path("/run/sandbox-nested")
NESTED_USERNS = NESTED_DIR / "userns"
NESTED_HIDDEN = NESTED_DIR / "hidden"
NESTED_TOP = 65534  # IDs above it ("nobody" is the highest images use) stand in for the reserved ones
CLONE_NEWUSER, CLONE_NEWNS, CLONE_NEWCGROUP, CLONE_NEWIPC = 0x10000000, 0x00020000, 0x02000000, 0x08000000
MS_RDONLY, MS_NOSUID, MS_NODEV, MS_NOEXEC, MS_REMOUNT, MS_BIND = 1, 2, 4, 8, 32, 4096
# Firejail's default filter, but what a container engine needs inside its own namespaces: mounting, pivot_root and
# chroot, a container's host name. They act only on namespaces the agent made (its capabilities count nowhere else);
# ptrace, keyctl, modules, bpf and the rest stay blocked.
NESTED_SECCOMP = "--seccomp=" + ",".join("!" + name for name in (
    "mount", "umount2", "pivot_root", "chroot", "sethostname", "setdomainname",
    "fsopen", "fsconfig", "fsmount", "fspick", "move_mount", "open_tree"))


def parse_id_map(text):
    """[(inside, outside, count)] of a /proc/PID/uid_map or gid_map."""
    found = []
    for line in text.splitlines():
        if line.strip():
            inside, outside, count = (int(value) for value in line.split())
            found.append((inside, outside, count))
    return found


def nested_id_map(own, reserved, top=NESTED_TOP):
    """[(inside, outside, count)]: the uid_map (gid_map) of the agent's user namespace, OUTSIDE being IDs of this
    namespace, whose own map is OWN (as /proc/self/uid_map lists it). 0 is 0 (the agent stays the owner of what it
    writes); every other ID of this namespace up to TOP is itself, but RESERVED, which nothing inside maps to; the
    reserved numbers inside take the IDs above TOP that are left, as many as there are (the rest stay unmapped)."""
    reserved = sorted({int(value) for value in reserved} - {0})
    ranges = sorted((inside, inside + count) for inside, _, count in own)
    if not any(start <= 0 < end for start, end in ranges):
        raise RuntimeError("the sandbox's user namespace maps no root")
    extents = []
    for start, end in ranges:
        low, high = start, min(end, top + 1)
        for skip in [r for r in reserved if low <= r < high] + [high]:
            if skip > low:
                extents.append([low, low, skip - low])
            low = skip + 1
    spare = [value for start, end in ranges for value in range(max(start, top + 1), end) if value not in reserved]
    for inside, outside in zip([r for r in reserved if r <= top], spare):
        extents.append([inside, outside, 1])
    extents.sort()
    merged = []
    for inside, outside, count in extents:
        if merged and merged[-1][0] + merged[-1][2] == inside and merged[-1][1] + merged[-1][2] == outside:
            merged[-1][2] += count
        else:
            merged.append([inside, outside, count])
    if len(merged) > 340:  # the kernel's limit of lines in a map
        raise RuntimeError("the agent's user namespace would need more than 340 ID ranges")
    return [tuple(extent) for extent in merged]


def id_map_text(extents):
    return "".join(f"{inside} {outside} {count}\n" for inside, outside, count in extents)


def mapped_outside(extents, value):
    """True if the map EXTENTS (as the namespace itself lists it) maps something to VALUE outside."""
    return any(outside <= value < outside + count for _, outside, count in extents)


def libc_mount(libc, source, target, fstype, flags, data=None):
    if libc.mount(os.fsencode(str(source)), os.fsencode(str(target)), fstype and fstype.encode(),
                  ctypes.c_ulong(flags), data and data.encode()) != 0:
        error = ctypes.get_errno()
        raise OSError(error, f"mount {fstype or 'bind'} on {target}: {os.strerror(error)}")


def nested_setup(reserved, libc=None, proc=Path("/proc")):
    """Make the agent's user namespace (NESTED_USERNS, kept by a bind mount) and the hidden /proc and /sys; before
    Firejail starts, while no thread runs. Fails the start (it is what the option asked for)."""
    libc = libc or ctypes.CDLL(None, use_errno=True)
    maps = {name: id_map_text(nested_id_map(parse_id_map((proc / "self" / name).read_text()), reserved))
            for name in ("uid_map", "gid_map")}
    NESTED_DIR.mkdir(mode=0o755, exist_ok=True)
    ready_r, ready_w = os.pipe()
    hold_r, hold_w = os.pipe()
    pid = os.fork()
    if pid == 0:  # the namespace's first process: it only has to exist until the maps are written and it is kept
        status = 1
        try:
            os.close(ready_r)
            os.close(hold_w)
            if libc.unshare(CLONE_NEWUSER) == 0:
                os.write(ready_w, b"1")
                os.read(hold_r, 1)
                status = 0
        finally:
            os._exit(status)
    os.close(ready_w)
    os.close(hold_r)
    try:
        if os.read(ready_r, 1) != b"1":
            raise RuntimeError("--nested-containers: the agent's user namespace could not be made (unshare)")
        for name, text in maps.items():  # root is mapped: needs CAP_SETFCAP here (the launcher adds it)
            with open(proc / str(pid) / name, "w") as handle:
                handle.write(text)
        NESTED_USERNS.touch(mode=0o444)
        libc_mount(libc, proc / str(pid) / "ns" / "user", NESTED_USERNS, None, MS_BIND)
    finally:
        os.close(hold_w)
        os.close(ready_r)
        os.waitpid(pid, 0)
    flags = MS_NOSUID | MS_NODEV | MS_NOEXEC
    (NESTED_HIDDEN / "proc").mkdir(mode=0o700, parents=True, exist_ok=True)
    (NESTED_HIDDEN / "sys").mkdir(mode=0o700, exist_ok=True)
    libc_mount(libc, "proc", NESTED_HIDDEN / "proc", "proc", flags)
    with contextlib.suppress(OSError):  # without it the engines bind /sys instead of mounting it
        libc_mount(libc, "sysfs", NESTED_HIDDEN / "sys", "sysfs", flags | MS_RDONLY)
    libc_mount(libc, "tmpfs", NESTED_HIDDEN, "tmpfs", flags | MS_RDONLY, "size=4k,mode=000")


# Podman as root keeps its run state there and only makes it when its runtime first starts: `podman import -`
# (stdin) writes its temporary file into /run/libpod before that, and in a sandbox's fresh /run failed with "no such
# file or directory" (CI). The guard makes them, as the agent's root.
NESTED_RUN_DIRS = ("/run/libpod", "/run/containers/storage")


def nested_sys(libc, root=Path("/sys")):
    """The agent's /sys, in its own mount namespace: inside Firejail the sandbox has none, and Podman's first step,
    statfs("/sys/fs/cgroup"), failed with a bare "no such file or directory" (CI) - before every command, `podman
    version` included. A small tmpfs with fs/cgroup in it, and there a cgroup2 file system of a cgroup namespace of
    the agent's own (it shows the sandbox's cgroup as its root, nothing above it), read-only. Returns "present" (it
    had one), "cgroup2" or "empty" (the folder alone, where cgroup2 cannot be mounted)."""
    if (root / "fs" / "cgroup").is_dir():
        return "present"
    flags = MS_NOSUID | MS_NODEV | MS_NOEXEC
    libc_mount(libc, "tmpfs", root, "tmpfs", flags, "mode=0755,size=64k")
    (root / "fs" / "cgroup").mkdir(mode=0o755, parents=True, exist_ok=True)
    how = "empty"
    if libc.unshare(CLONE_NEWCGROUP) == 0:
        with contextlib.suppress(OSError):
            libc_mount(libc, "cgroup2", root / "fs" / "cgroup", "cgroup2", flags | MS_RDONLY)
            how = "cgroup2"
    with contextlib.suppress(OSError):  # the tmpfs read-only too: nothing is written into the agent's /sys
        libc_mount(libc, "none", root, None, MS_REMOUNT | MS_BIND | MS_RDONLY | flags)
    return how


def nested_ipc(libc, mqueue=Path("/dev/mqueue")):
    """The agent's own IPC namespace, of its user namespace, and a fresh mqueue for it at MQUEUE (in its mount
    namespace). crun mounts mqueue for every container, and the kernel lets only a holder of CAP_SYS_ADMIN in the user
    namespace that owns the IPC namespace do that: the sandbox's is the pod's, where the agent's root is nobody (CI on
    GitHub's runner: "crun: mount `mqueue` to `dev/mqueue`: Operation not permitted"). Stricter, too: the agent shares
    no System V IPC with the supervisor's processes (Xvfb offers it no MIT-SHM then: gui_config). Neither is fatal:
    without them Podman says what it cannot do."""
    if libc.unshare(CLONE_NEWIPC) != 0:
        error = ctypes.get_errno()
        print(f"agent-sandbox: --nested-containers: no IPC namespace of its own ({os.strerror(error)}); containers "
              "may fail to mount mqueue", file=sys.stderr)
        return False
    if Path(mqueue).is_dir():
        try:
            libc_mount(libc, "mqueue", mqueue, "mqueue", MS_NOSUID | MS_NODEV | MS_NOEXEC)
        except OSError as exc:
            print(f"agent-sandbox: --nested-containers: no mqueue of its own at {mqueue}: {exc}", file=sys.stderr)
    return True


def enter_nested_userns(reserved, path=NESTED_USERNS, libc=None, proc=Path("/proc"), run_dirs=NESTED_RUN_DIRS,
                        sys_root=Path("/sys"), mqueue=Path("/dev/mqueue")):
    """The guard, verified inside Firejail: enter the agent's user namespace (its owner, the sandbox's root, may),
    check that none of RESERVED is mapped in it, then make a mount namespace of that user namespace - where a
    container engine as its root may mount (its storage, its containers' roots) - and an IPC namespace of it
    (nested_ipc: where it may mount mqueue). Every mount of Firejail's is copied into it locked: none can be taken
    away, a read-only one cannot become writable, and nothing mounted there reaches back (the copy receives, never
    sends)."""
    libc = libc or ctypes.CDLL(None, use_errno=True)
    descriptor = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    try:
        if libc.setns(descriptor, CLONE_NEWUSER) != 0:
            error = ctypes.get_errno()
            raise OSError(error, f"--nested-containers: cannot enter the agent's user namespace: {os.strerror(error)}")
    finally:
        os.close(descriptor)
    for name in ("uid_map", "gid_map"):
        extents = parse_id_map((proc / "self" / name).read_text())
        taken = [value for value in reserved if value and mapped_outside(extents, int(value))]
        if taken:
            raise RuntimeError(f"--nested-containers: the agent's {name} maps the reserved IDs {taken}; refusing")
    if libc.unshare(CLONE_NEWNS) != 0:
        error = ctypes.get_errno()
        raise OSError(error, f"--nested-containers: no mount namespace of the agent's own: {os.strerror(error)}")
    nested_ipc(libc, mqueue)
    for directory in run_dirs:
        with contextlib.suppress(OSError):  # Podman says it itself if it still cannot
            Path(directory).mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        nested_sys(libc, sys_root)
    except OSError as exc:  # Podman then says what it misses; the run goes on
        print(f"agent-sandbox: --nested-containers: no /sys for the containers: {exc}", file=sys.stderr)


GIVE_BACK_LIMIT = 2_000_000  # entries looked at in all: a give-back never holds the end of a run for long
GIVE_BACK_NAMED = 20  # how many of them the report names


def give_back(paths, since, lstat=os.lstat, lchown=os.lchown, chmod=os.chmod, limit=GIVE_BACK_LIMIT, owner=(0, 0)):
    """--nested-containers, at the end of the run: in the host folders PATHS (sandbox paths, the agent's writable
    ones) everything the run left owned by an ID other than OWNER, the sandbox's root (0:0 in the supervisor's user
    namespace: your user and group on the host, whatever their numbers there) - changed since SINCE (its ctime: what
    was there before stays as it was) - goes back to OWNER, and its
    setuid and setgid bits go. Nothing is followed: symbolic links are changed themselves, other file systems
    (mounts below) are not entered. An item of PATHS may also be (path, a SINCE of its own): a workspace added during
    the run (added_writable), whose path may name a single file. Returns {"count", "paths" (the first
    GIVE_BACK_NAMED), "failed", "complete"}."""
    found = {"count": 0, "paths": [], "failed": 0, "complete": True}
    seen = 0
    start = since
    for root in paths:
        root, since = root if isinstance(root, tuple) else (root, start)
        try:
            top = lstat(root)
        except OSError:
            continue
        if stat.S_ISLNK(top.st_mode):
            continue  # a root is a mount point, never a link (os.walk would follow it)
        device = top.st_dev
        # A single file (workspace add FILE): os.walk gives nothing for it, so it is looked at alone.
        walk = os.walk(root, followlinks=False) if stat.S_ISDIR(top.st_mode) else [(root, [], [])]
        for directory, folders, files in walk:
            for name in [*folders, *files, *([""] if directory == root else [])]:
                path = os.path.join(directory, name) if name else directory
                seen += 1
                if seen > limit:
                    found["complete"] = False
                    return found
                try:
                    info = lstat(path)
                except OSError:
                    continue
                if name in folders and info.st_dev != device:
                    folders.remove(name)  # another file system mounted here: not this folder's
                    continue
                if info.st_ctime < since or (info.st_uid, info.st_gid) == tuple(owner):
                    continue  # there before the run, or yours (a setuid file of your user gives nothing beyond it)
                special = stat.S_IMODE(info.st_mode) & (stat.S_ISUID | stat.S_ISGID)
                try:
                    lchown(path, *owner)
                    if special and not stat.S_ISLNK(info.st_mode):
                        chmod(path, stat.S_IMODE(info.st_mode) & ~(stat.S_ISUID | stat.S_ISGID))
                except OSError:
                    found["failed"] += 1
                    continue
                found["count"] += 1
                if len(found["paths"]) < GIVE_BACK_NAMED:
                    found["paths"].append(path)
    return found


def added_writable(registry=None, base=Path("/workspaces"), lstat=os.lstat, statvfs=os.statvfs):
    """--nested-containers: the writable workspaces `sandbox-ai workspace add` mounted during the run, as (sandbox
    path, when it was added) for give_back - nested_writable knows only the start's. They come from the run's
    registry (workspaces.json in the control directory, which the agent cannot see); each is taken only while
    /workspaces/NAME is still a mount point here (another file system than the tmpfs /workspaces: never a folder or
    link the agent made there) and writable. One taken away during the run cannot be reached any more."""
    registry = Path(registry or CONTROL_DIR / "workspaces.json")
    try:
        entries = json.loads(registry.read_text()).get("workspaces")
        holder = lstat(base).st_dev
    except (OSError, ValueError, AttributeError, RecursionError):
        return []
    found = []
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict) or entry.get("state") not in ("pending", "attached", "partial") \
                or entry.get("mode") != "rw":
            continue
        path, since = entry.get("sandbox"), entry.get("since")
        if not isinstance(path, str) or posixpath.dirname(path) != str(base) \
                or posixpath.basename(path) in ("", ".", "..") or isinstance(since, bool) \
                or not isinstance(since, (int, float)):
            continue
        try:
            info = lstat(path)
            if stat.S_ISLNK(info.st_mode) or info.st_dev == holder or statvfs(path).f_flag & os.ST_RDONLY:
                continue
        except OSError:
            continue
        found.append((path, float(since) - 2))  # the slack of the start's own SINCE
    return found


def report_given_back(found, log_dir=None):
    """What give_back did, on the supervisor's standard error and (with a log directory) in nested-owners.json."""
    if not found["count"] and not found["failed"] and found["complete"]:
        return
    names = ", ".join(found["paths"]) + (" ..." if found["count"] > len(found["paths"]) else "")
    print(f"agent-sandbox: --nested-containers: {found['count']} files and folders the run left owned by other IDs "
          f"of the sandbox were given back to you (setuid and setgid bits cleared): {names}"
          + (f"; {found['failed']} could not be (podman unshare chown -R 0:0 PATH)" if found["failed"] else "")
          + ("" if found["complete"] else "; not every file was looked at (too many)"), file=sys.stderr)
    if log_dir is not None and Path(log_dir).is_dir():
        with contextlib.suppress(OSError):
            (Path(log_dir) / "nested-owners.json").write_text(json.dumps(found) + "\n")


# The firewall the launcher wrote for this sandbox (inner_bootstrap loads it before anything of the agent runs).
FIREWALL_FILE = Path("/sandbox/session/firewall.nft")


# What ended the start in the sandbox, for the launcher outside (it reads it from the control directory): one sentence.
START_ERROR_FILE = "start-error.txt"
# What a socket's send buffer may be raised to without CAP_NET_ADMIN in the initial user namespace: the bound of an nft
# batch in a rootless container ("Message too long" above it), said with such a refusal.
WMEM_MAX_FILE = Path("/proc/sys/net/core/wmem_max")


def firewall_call_part(call):
    """What the firewall's call CALL (its text, firewall_calls) holds, in a few words: "the table" (and the elements
    that came with it), or the addresses of which sets."""
    lines = call.splitlines()
    elements = sum(line.count(",") + 1 for line in lines if line.startswith(("add element ", "delete element ")))
    if any(line.startswith("table ") for line in lines):
        return "the table" + (f" and {elements} elements" if elements else "")
    names = list(dict.fromkeys(line.split()[4] for line in lines if line.startswith("add element ")
                               and len(line.split()) > 4))
    return f"the addresses of {', '.join(names[:4])}{' ...' if len(names) > 4 else ''} ({elements} elements)" if names \
        else f"{len([line for line in lines if line.strip()])} lines"


def firewall_refused(exc):
    """The cause of a firewall that nft refused (EXC: its CalledProcessError, with nft's stderr): one sentence with
    nft's own message - its first "Error: ..." line without the file position. What a kernel without a module says
    ("No such file or directory", "Operation not supported") is told apart by the rule nft quotes below its error:
    one with `redirect` or a `type nat` chain - the hint to load the NAT modules -, one with a set, an element or a
    conntrack key (`@name`, `ct original`) - the kernel's nftables lacks set or conntrack support, which no NAT
    module helps -; with nothing quoted (an error nft cannot place) neither is said."""
    lines = [line.strip() for line in (exc.stderr if isinstance(exc.stderr, str) else "").splitlines() if line.strip()]
    found = next((number for number, line in enumerate(lines) if "Error:" in line), None)
    said = lines[found] if found is not None else lines[0] if lines else ""
    said = re.sub(r"^\S+?:\d+:\d+(?:-\d+)?: ", "", said)[:300]
    reason = ("the firewall could not be set up: nft refused its rules "
              f"({printable_text(said, 300) if said else 'status ' + str(exc.returncode)})")
    missing = "No such file or directory" in said or "Operation not supported" in said
    quoted = " ".join(lines[found + 1:found + 3]) if found is not None else ""  # (the rule: nft quotes it, then a ^^^^ line)
    if missing and re.search(r"\bredirect\b|\btype nat\b|\bnat\b", quoted):
        reason += ("; the connection proxy redirects with nftables NAT: load its modules on the host with `sudo "
                   "modprobe -a nft_chain_nat nft_redir`, or start with --no-proxy")
    elif missing and re.search(r"@\w|\bset\b|\belement\b|\bct\b|\bproto-dst\b", quoted):
        reason += ("; the kernel's nftables lacks what the allow-lists use (sets, conntrack): its modules (nf_tables, "
                   "nft_ct, nft_set_rbtree, nft_set_hash) must be loaded on the host, or its kernel is too old")
    # Which call of the firewall (load_firewall) and its size: where a firewall grew, said by the message itself.
    call = getattr(exc, "firewall_text", None)
    if isinstance(call, str):
        reason += (f"; call {getattr(exc, 'firewall_call', 0) + 1} of {getattr(exc, 'firewall_calls', 1)}: "
                   f"{firewall_call_part(call)}, {len(call.encode())} bytes")
    if "Message too long" in said:
        limit = ""
        with contextlib.suppress(OSError, ValueError):
            limit = f" (net.core.wmem_max {int(WMEM_MAX_FILE.read_text().split()[0])})"
        reason += (f"; nft's batch was larger than this container's netlink socket sends{limit} - a bug of "
                   "sandbox-ai: please report this message")
    return reason


def load_firewall(text):
    """Load the firewall file TEXT (firewall_text): each of its calls to nft in turn - the table first, the addresses of
    a long allow-list in calls after it, none above ELEMENTS_PER_CALL elements (an nft batch the container's netlink
    socket cannot send fails with "Message too long"). CalledProcessError when nft refuses one, its firewall_call the
    number of that call (0: the table's own); the table of the calls before it is deleted then, so that nothing is
    loaded - as when the file was one call - and a caller may try another text."""
    calls = firewall_calls(text)
    for number, call in enumerate(calls):
        try:
            subprocess.run(["nft", "-f", "-"], input=call, text=True, check=True, stderr=subprocess.PIPE)
        except subprocess.CalledProcessError as refused:
            # (which call, of how many, and its text: firewall_refused says what it held and its size)
            refused.firewall_call, refused.firewall_calls, refused.firewall_text = number, len(calls), call
            if number:
                subprocess.run(["nft", "delete", "table", "inet", "agent_sandbox"], capture_output=True)
            raise


def inner_bootstrap():
    # Firejail 0.9.80's check_kernel_procs() skips confinement when none of
    # /proc/{1..10}/comm begins with a kernel-worker name. In a fresh PID
    # namespace our PID-1 supervisor deliberately supplies this name. This only
    # bypasses that heuristic: the guard below verifies real confinement.
    if os.getpid() != 1:
        raise RuntimeError("Bootstrap must be PID 1 in a fresh outer PID namespace")
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(15, ctypes.c_char_p(b"kthreadd"), 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "Cannot name namespace supervisor")
    # The container's own system call filter, before anything else runs: every process of the run descends from
    # this one. In a strict mode nothing starts without it; elsewhere a kernel that refuses it is said.
    global RUN_ISOLATION
    isolation = RUN_ISOLATION = isolation_settings()
    try:
        container_filter = own_filter("container", isolation)
    except RuntimeError as exc:
        print(f"agent-sandbox: {exc}", file=sys.stderr)
        return 1
    try:
        try:
            load_firewall(FIREWALL_FILE.read_text())
        except subprocess.CalledProcessError as refused:
            # The rules that only record what the SYN gate refuses without questions (gate_record_rules) add to a set and
            # give no verdict: an nft that refuses them must not stop the sandbox - once more without them (nft -f
            # applies all or nothing), said; only a ruleset that still fails ends here. They are in the table's own
            # call (0): where nft took it and a later call failed (the elements), nft did not refuse them - kept.
            # The same for RAW_DIRECT (optional_less: P4-B2).
            less, said = None, []
            if getattr(refused, "firewall_call", 0) == 0:
                with contextlib.suppress(OSError):
                    less, said = optional_less(FIREWALL_FILE.read_text())
            if less is None:
                raise
            load_firewall(less)
            for warning in said:
                print(warning, file=sys.stderr)
    except subprocess.CalledProcessError as exc:
        # nft's own words (in the log too), and the cause as ONE short sentence: the human sees it first.
        if isinstance(exc.stderr, str) and exc.stderr.strip():
            print(exc.stderr.rstrip(), file=sys.stderr)
        reason = firewall_refused(exc)
        with contextlib.suppress(OSError):
            fd = os.open(CONTROL_DIR / START_ERROR_FILE,
                         os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            with os.fdopen(fd, "w") as stream:  # (the launcher outside says it first: agent_sandbox.relay_start_error)
                stream.write(reason)
        raise RuntimeError(reason) from None
    # Installation failure aborts before Firejail or the agent starts.
    subprocess.run(["nft", "list", "table", "inet", "agent_sandbox"], check=True, stdout=subprocess.DEVNULL)
    cfg = json.loads(SESSION_CONFIG.read_text()) if SESSION_CONFIG.exists() else {}
    pasta_rst_start(cfg)  # (pasta's refusals as refusals: before anything of the run connects)
    set_activity_redaction(cfg.get("redact_activity"))  # (the supervisor's records: processes, MCP calls)
    nested = cfg.get("nested") if isinstance(cfg.get("nested"), dict) else None
    if SANDBOX_PROCESS:
        # Firejail's folder in the HOME the agent writes: the sandbox's root's alone, before Firejail starts.
        isolation["sealed"] = seal_firejail_config() or True
    began = time.time() - 2  # what the run changed has a later ctime (a little slack for coarse clocks)
    if nested:  # first: no thread runs yet (a child is forked)
        nested_setup(nested.get("reserved", []))
    before = namespace_state()
    proxy_config = json.loads((PROXY_DIR / "proxy.json").read_text()) if cfg.get("proxy") else {}
    base = proxy_config.get("allow", {})
    policy = cfg.get("policy") or {}
    network = RuntimeNetwork(base, PROXY_RUN / "allow.json" if cfg.get("proxy") else None,
                             within=policy.get("allow_within"))
    network.gated = bool(cfg.get("gate")) and bool(cfg.get("proxy"))  # the firewall has the SYN gate (GATE_CHAINS)
    network.dial_first = cfg.get("dial_first", True) is not False  # (its chain "probe": not behind Tor)
    peek_setup(network, cfg, proxy_config)  # (its chain "peek": whose names the proxy reads first - net peek)
    # A strict security mode (the launcher's modes.py): it caps answers and refuses what `sandbox-ai net` would open.
    # (always a dict, changed in place when `sandbox-ai mode` changes the mode during the run: RunMode)
    mode = dict(cfg["mode"]) if isinstance(cfg.get("mode"), dict) else {}
    # (a start in the mode open: HTTP/3 goes out directly - the launcher's firewall says so already, every later change
    # of the NAT chain "udp_relay" keeps it: udp_relay_parts)
    network.quic_direct = (mode.get("name") or ((cfg.get("mode_base") or {}).get("mode")
                                                if isinstance(cfg.get("mode_base"), dict) else None)) == "open"
    if isinstance(cfg.get("mode_base"), dict):  # what the firewall's mode chain can narrow the start's own to
        try:
            network.start_base = mode_base(cfg["mode_base"])
        except ValueError as exc:  # never a failing start: this run's mode is changed by a restart only, and says so
            print(f"agent-sandbox: this run's security mode cannot be changed while it runs: {exc}", file=sys.stderr)
    scope = narrowest_scope(cfg.get("ask_max_scope", "always"), (mode or {}).get("approval_scope", "always"))
    timeout = cfg.get("ask_timeout")
    timeout = timeout if isinstance(timeout, int) and not isinstance(timeout, bool) and \
        ASK_TIMEOUT_RANGE[0] <= timeout <= ASK_TIMEOUT_RANGE[1] else APPROVAL_SECONDS
    broker = ApprovalBroker(CONTROL_DIR / "approvals", network, timeout=timeout, max_scope=scope,
                            blocked=cfg.get("ask_blocked"), no_inspect=proxy_config.get("no_inspect", []),
                            privacy_allowed=cfg.get("ask_privacy_allowed") or (),
                            push_allowed=cfg.get("ask_push_allowed") or ()) \
        if cfg.get("ask") and CONTROL_DIR.is_dir() else None
    if broker is not None and isinstance(proxy_config.get("claude_connectors"), dict):
        broker.connectors = ClaudeConnectors(proxy_config["claude_connectors"])  # (G-05: not asked about while off)
    # The names that follow their addresses (NameFollow; this host's lookups only where the launcher watches: a run
    # that asks), before the DNS stub answers its first lookup.
    follow = NameFollow.from_config(cfg, network, mode=mode, lookup=HostLookups(CONTROL_DIR / "approvals")
                                    if broker is not None else None, broker=broker)
    with contextlib.suppress(RuntimeError):
        threading.Thread(target=follow.watch, args=(threading.Event(),), name="follow", daemon=True).start()
    if broker is not None:  # who caps an answer's scope, for the safeguard record of a capped answer
        broker.capped_by = ("policy" if narrowest_scope(cfg.get("ask_max_scope", "always")) == scope else "mode",
                            (mode or {}).get("name"))
    # Which process a connection, lookup or dropped packet belongs to: read here, where /proc shows them all.
    env = cfg.get("env", {})
    who = Attribution(sandbox=cfg.get("sandbox"), debug=bool(cfg.get("log_debug")),
                      secret_values=masked_values(cfg, env),
                      artex_uid=(proxy_config.get("artex") or {}).get("uid")
                      if isinstance(proxy_config.get("artex"), dict) else None)
    canaries = Canaries.load(who=who) if CONTROL_DIR.is_dir() else None  # decoy files of the run (canary.py)
    started_mode = (cfg.get("mode_base") or {}).get("mode") if isinstance(cfg.get("mode_base"), dict) else None
    # (the mode open, at the start or since `sandbox-ai mode`/`pentest`: the DNS stub forwards what it cannot read)
    loggers = start_loggers(broker, cfg.get("ask_quiet", []), who, canaries, network,
                            opened=lambda: (mode.get("name") or started_mode) == "open") if LOG_DIR.is_dir() else None
    network.dns_stub = loggers is not None  # `sandbox-ai net allow --dns` needs it (resolv.conf names it)
    # `sandbox-ai net allow --allow-host-port`: the host relays listen in the control directory; with the proxy
    # the relayed ports go through it (the relay chain of the firewall).
    network.relay_dir = CONTROL_DIR if CONTROL_DIR.is_dir() else None
    network.proxied = bool(cfg.get("proxy"))
    # Without the proxy a revoke ends the open TCP flows to what it took back itself (runtime.end_tcp_flows).
    network.end_flows = None if network.proxied else end_tcp_flows
    machine = cfg.get("machine") if isinstance(cfg.get("machine"), dict) else None
    own = cfg.get("this_host") if isinstance(cfg.get("this_host"), dict) else {}
    if broker is not None and own:  # the host computer itself: said so in its questions (r4 M4)
        broker.this_host(own.get("addresses") if isinstance(own.get("addresses"), list) else (),
                         own.get("web_ports") if isinstance(own.get("web_ports"), list) else ())
    host_relays = []
    if machine:  # macOS (see VM_CONTROL_DIR): the control socket in the VM's own /run, the Mac's ports by its address
        VM_CONTROL_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        network.upstream_host = str(ipaddress.ip_address(machine["host"]))
        # pasta's -T would reach the VM's loopback, not the Mac's: the ports of the start are relayed here instead.
        host_relays = [PortRelay(port, CONTROL_DIR, upstream=(network.upstream_host, int(port)))
                       for port in base.get("loopback", [])]
    # The kill switch (sandbox-ai net cut): what it needs to know of the run; the firewall has its cut chain.
    if isinstance(cfg.get("killswitch"), dict):
        try:
            network.cut_settings = cut_settings(cfg["killswitch"])
        except ValueError as exc:  # never a failing start: this run has no kill switch then, and says so
            print(f"agent-sandbox: this run has no kill switch (sandbox-ai net cut): {exc}", file=sys.stderr)
        network.vpn_mark = cfg["killswitch"].get("vpn_mark") or None
        try:
            network.lend_mark = cut_lend_mark(cfg["killswitch"])
        except ValueError as exc:  # (never loaded as a rule; the cut then rejects such a packet as any other)
            print(f"agent-sandbox: the kill switch does not know the lent tunnel's mark: {exc}", file=sys.stderr)
        network.start_relays = host_relays
        for relay in host_relays:
            relay.allowed = network.relay_allowed
    held_loopback = hold_unserved_loopback(base.get("loopback", []))  # before the agent starts; kept for the run
    # The run's taint (see Taint): the proxy reads its mirror; its events go to the connection log.
    taint = Taint(mirror=PROXY_RUN / "taint.json" if cfg.get("proxy") else None,
                  log=LOG_DIR / cfg["proxy"]["log"] if cfg.get("proxy") and LOG_DIR.is_dir() else None)
    gui, proxy, control, listening, cuts_ready = [], None, None, None, None
    # The MCP relays' directory, made before the agent starts (so that Firejail keeps it read-only for the agent, also
    # what is made in it later): servers attached during the run (sandbox-ai mcp attach --live) get their relay there.
    try:
        MCP_RUN_DIR.mkdir(mode=0o755, parents=True, exist_ok=True)
        live_mcp = MCP_RUN_DIR.is_dir() and not MCP_RUN_DIR.is_symlink() and CONTROL_DIR.is_dir()
    except OSError:
        live_mcp = False
    # CUT: the kill switch holds in the relays of the image servers that reach the network (McpGateway.cut_refusal).
    relays = McpRelays(broker, taint, live=live_mcp, cut=network.cut_view,
                       secret_values=masked_values(cfg, env),
                       resources_mirror=PROXY_RUN / LLM_RESOURCES_MIRROR if cfg.get("proxy") else None)
    guard = threading.Event()
    MemoryGuard(CONTROL_DIR if CONTROL_DIR.is_dir() else None).start(guard)
    try:
        if canaries is not None:
            canaries.start()
        if cfg.get("proxy"):
            names = run_names(cfg, network, proxy_config, mode, broker, canaries)
            # Dial first (runtime.PROBE_CHAIN): the proxy's answers go into the firewall's probe sets.
            probes = ProbeResults(network, named=dial_first_named(proxy_config.get("llm"))) \
                if network.gated and network.dial_first else None
            proxy = start_proxy(cfg["proxy"], broker, who, taint, names, probes)
            # The names released now, in the proxy's allow file (written by the proxy at its start: after it), and
            # anew whenever /etc/hosts or the run's wildcards change - the proxy asks about no other name.
            with contextlib.suppress(RuntimeError):
                threading.Thread(target=names.watch, args=(threading.Event(),), name="by-name-names",
                                 daemon=True).start()
        if CONTROL_DIR.is_dir():
            control, listening, cuts_ready = threading.Event(), threading.Event(), threading.Event()
            rules = RunRules(proxy_config, PROXY_RUN / RELOADED_RULES if cfg.get("proxy") else None,
                             policy.get("forbid", []))
            # `net allow --no-inspect HOST` during the run: held to what the start holds it to, and followed by every list
            # that keeps its own copy of the hosts (the rules', the broker's, the names')
            network.tls_start = list(proxy_config.get("no_inspect", []))
            network.tls_watchers = [rules, *([broker] if broker is not None else []), *([names] if cfg.get("proxy") else [])]

            def no_inspect_checked(hosts):
                refused = rules.no_inspect_refusal(hosts)
                if refused:
                    raise ValueError(refused)
            network.tls_check = no_inspect_checked
            network.tls_notes = rules.no_inspect_notes  # (a registry among them: said as the start says it)
            run_mode = RunMode(mode, network, broker, rules, policy, cfg.get("ask_max_scope", "always"), CONTROL_DIR,
                               started=(cfg.get("mode_base") or {}).get("mode")
                               if isinstance(cfg.get("mode_base"), dict) else None,
                               floor=(cfg.get("mode_base") or {}).get("floor")
                               if isinstance(cfg.get("mode_base"), dict) else None)
            decisions = RunDecisions(proxy_config.get("decide"), PROXY_RUN, broker, cfg.get("ask_max_scope", "always"),
                                     forbid=policy.get("forbid_decide", []),
                                     profile=proxy_config.get("profile"),
                                     targets=proxy_config.get("pentest_targets"),
                                     models=[*(proxy_config.get("providers") or []),
                                             *(entry.get("host") for entry in proxy_config.get("llm") or []
                                               if isinstance(entry, dict))]) if cfg.get("proxy") else None
            if run_mode is not None:
                run_mode.decisions = decisions  # (a stricter mode takes back the run's own allows: forget_allows)
            if canaries is not None and decisions is not None:  # (a lookup with a token under canaries=report goes on)
                canaries.reported = lambda name: decisions.canaries_reported(name, rules.canary_held(),
                                                                             rules.canary_held_by())
            threading.Thread(target=control_server, daemon=True,
                             args=((VM_CONTROL_DIR if machine else CONTROL_DIR) / "control.sock", network, control,
                                   policy.get("forbid", []), mode, taint, relays, True, rules),
                             kwargs={"token_file": CONTROL_DIR / EXEC_TOKEN if machine else None,
                                     "broker": broker, "listening": listening, "cuts_ready": cuts_ready,
                                     "run_mode": run_mode, "decisions": decisions}).start()
        if machine and machine.get("browser") and CONTROL_DIR.is_dir():
            threading.Thread(target=browser_relay, kwargs={"stop": control}, daemon=True).start()
        if cfg.get("launcher_lock") and CONTROL_DIR.is_dir():
            # Never without the supervisor on the host: its end (or its run directory's) cuts the network here.
            threading.Thread(target=watch_launcher, args=(network, guard), daemon=True).start()
        start_mcp_relays(cfg.get("mcp_relay") or {}, broker, taint, who, registry=relays)
        problem = hook_problem(cfg)
        if problem:
            print(f"agent-sandbox: {problem}", file=sys.stderr)
            safeguard_event("guard", "the run's tool rules (the agent's hooks)", problem)
            return 1
        if cfg.get("hooks") is not None:  # the agent's hooks: their rules, the human's questions, tools.jsonl
            start_hook_server(cfg["hooks"], broker, taint, masked_values(cfg, env))
        if GUI_CONFIG.exists():
            gui = start_gui(json.loads(GUI_CONFIG.read_text()))
        if AUDIO_CONFIG.exists():
            gui += start_audio(json.loads(AUDIO_CONFIG.read_text()))  # stopped with the display at the end
        # The cuts of the runs this one acts for (their MCP server, helper, team member started while they are cut):
        # they hold before the agent runs (after the proxy wrote its allow-list), or the start fails.
        start_cuts(network, (cfg.get("killswitch") or {}).get("cuts"))
        if listening is not None:
            # A cut asked for since the launcher read those (the run it acts for cut while this one starts) waited
            # for the control socket: set now, before the agent runs, or the start fails (starting_cuts).
            listening.wait(CUT_START_SECONDS)
            try:
                starting_cuts(network)
            finally:
                cuts_ready.set()
        # Services (--service) beside the agent: started now that the firewall and the proxy hold, ready before it runs.
        problem = await_services(cfg.get("services") or [])
        if problem:
            print(f"agent-sandbox: {problem}", file=sys.stderr)
            return 1
        # A session's terminal relays: their sockets bound here, where the sandbox cannot replace them, and handed
        # to the guard once Firejail runs (SealedRelays). Failing, the session does not start.
        if cfg.get("tmux") == "detached" and not cfg.get("probe") and os.path.isdir(TMUX_DIR):
            try:
                sealed = SealedRelays()
            except OSError as exc:
                print(f"agent-sandbox: the terminal relays' sockets could not be made in {RELAY_DIR} ({exc}); the "
                      "session does not start", file=sys.stderr)
                return 1
            threading.Thread(target=sealed.serve, args=(guard,), name="relay-handoff", daemon=True).start()
        # Built only now: the blacklist names the proxy's directories, which exist from here on.
        cmd = firejail_command(before, nested=bool(nested), shutdown=ends_with_its_agent(cfg))
        problem = isolation_ready(cfg, isolation, container_filter, cmd, proxy)
        if problem:
            print(f"agent-sandbox: {problem}", file=sys.stderr)
            safeguard_event("guard", "the run's isolation", problem)
            return 1
        child = subprocess.Popen(cmd, env=base_env(), close_fds=True)
        oom_first(child.pid)  # an out-of-memory kill takes the agent's processes before PID 1 (the whole run)
        if isinstance(isolation.get("disk"), dict) and SANDBOX_PROCESS:
            threading.Thread(target=watch_disk, args=(isolation["disk"], child, guard), name="disk-watch",
                             daemon=True).start()
        status = wait_child(child)
        record_oom_kills()  # (the launcher outside may not see this cgroup: macOS, --podman-url)
        return status
    finally:
        guard.set()
        if nested:  # the agent and its containers have ended with Firejail's PID namespace
            with contextlib.suppress(Exception):
                # The start's writable folders and the workspaces added during the run (each since it was added).
                report_given_back(give_back([*nested.get("writable", []), *added_writable()], began), LOG_DIR)
        for process in gui:
            stop_process(process)
        if proxy:
            stop_process(proxy)
        if control:
            control.set()
        network.close_relays()
        if canaries is not None:
            canaries.close()
        if loggers:
            loggers.set()
            for thread in loggers.threads:
                thread.join(3)
            poll_denied(loggers.seen)


# A private display (the sandbox's browser: its container shares the pod's network namespace with the agent) and the
# abstract name of its X socket, "@/tmp/.X11-unix/XN". Abstract Unix socket names belong to the NETWORK namespace,
# and libxcb tries that name BEFORE the file socket: whoever listens there is the X server of every client of the
# display - the browser, x11vnc - and sees and types what they show and get (review 2026-11-28, revtb 1). The
# runtime binds the name itself before anything of the display starts and holds it, bound and never listening, for
# as long as it runs: a connection there is refused (ECONNREFUSED), so a client goes on to the file socket in the
# container's own /tmp, which no other container reaches; no other process can bind it (EADDRINUSE). Xvfb keeps
# -nolisten local. When the name is held already, a process of the pod (the agent can) took it first: the display
# is not started (DisplayTaken).
DISPLAY_GUARDS = {}
DISPLAY_TAKEN = ("a process of the sandbox's pod holds the name of this display's X socket ({name}) - the agent can, "
                 "through the network namespace it shares with the browser - and the browser and its view would "
                 "talk to that process instead of the display: the display is not started. End that process in the "
                 "sandbox (or restart the run), then start the browser again")


class DisplayTaken(RuntimeError):
    """The abstract name of a private display's X socket is another process's (DISPLAY_TAKEN)."""
    taken = True


def abstract_x_name(display):
    """The abstract socket name (with its leading NUL) libxcb tries first for DISPLAY (":42")."""
    number = str(display)[1:]
    if not str(display).startswith(":") or not number.isdigit():
        raise ValueError(f"not a local display: {display!r}")
    return "\0/tmp/.X11-unix/X" + number


def hold_display_name(display, guards=None):
    """The guard of DISPLAY's abstract name (see DISPLAY_GUARDS): bound now - or the one held already. DisplayTaken
    when another process holds the name; RuntimeError when it cannot be bound otherwise."""
    guards = DISPLAY_GUARDS if guards is None else guards
    held = guards.get(display)
    if held is not None and held.fileno() >= 0:
        return held
    name = abstract_x_name(display)
    guard = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        guard.bind(name)
    except OSError as exc:
        guard.close()
        if exc.errno == errno.EADDRINUSE:
            raise DisplayTaken(DISPLAY_TAKEN.format(name="@" + name[1:])) from None
        raise RuntimeError(f"the name of this display's X socket (@{name[1:]}) could not be held "
                           f"({exc.strerror or exc}): the display is not started") from None
    guards[display] = guard
    return guard


def prove_display(display, guards=None, timeout=2.0):
    """Before a client of the private DISPLAY starts (x11vnc, the browser): its abstract name is still this runtime's
    guard (bound to it, never listening: a connection there is refused) and Xvfb answers on its file socket.
    RuntimeError (DisplayTaken for the name) otherwise."""
    name = abstract_x_name(display)
    guard = (DISPLAY_GUARDS if guards is None else guards).get(display)
    try:
        held = guard is not None and guard.fileno() >= 0 and guard.getsockname() in (name, name.encode())
    except OSError:
        held = False
    if not held:
        raise DisplayTaken(DISPLAY_TAKEN.format(name="@" + name[1:]))
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
        probe.settimeout(timeout)
        try:
            probe.connect(name)
        except ConnectionRefusedError:
            pass  # (the guard: bound, not listening)
        except OSError as exc:
            raise RuntimeError(f"the name of this display's X socket cannot be told apart ({exc.strerror or exc})")
        else:
            raise DisplayTaken(DISPLAY_TAKEN.format(name="@" + name[1:]))
    deadline = time.monotonic() + timeout
    while True:  # (its file appears a moment before Xvfb listens on it)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
            probe.settimeout(timeout)
            try:
                probe.connect(str(x_socket(display)))
                return True
            except OSError as exc:
                if time.monotonic() > deadline:
                    raise RuntimeError(f"Xvfb does not answer on its socket {x_socket(display)} "
                                       f"({exc.strerror or exc})") from None
        time.sleep(0.05)


def start_gui(cfg):
    """Start Xvfb (and x11vnc on a Unix socket) before the agent; fail closed. cfg "private" (the browser's display,
    browser_runtime.py: a container that shares the pod's network and IPC namespaces with the agent): no abstract X
    socket (-nolisten local: the agent would reach it through the shared network namespace) - its name held by this
    runtime instead (hold_display_name: else the agent could listen there for the display's clients), proven before
    x11vnc connects (prove_display) - and no SysV shared
    memory (MIT-SHM off, x11vnc -noshm). "selection": x11vnc passes the clipboard (the viewer decides whether to
    use it). "no_shm" (--nested-containers: the agent's IPC namespace is its own, Xvfb's shared memory is out of its
    reach): no MIT-SHM either."""
    processes = []
    private = ["-nolisten", "local", "-extension", "MIT-SHM"] if cfg.get("private") else \
        ["-extension", "MIT-SHM"] if cfg.get("no_shm") else []
    if cfg.get("private"):
        hold_display_name(cfg["display"])  # (before anything of the display runs; held for as long as this runtime)
    try:
        # "resizable" (the browser's display: x11_size.py changes its size while it runs): no server reset when its
        # last client goes (the size would be the start's again), and x11vnc follows the screen's size (-xrandr).
        resizable = ["-noreset"] if cfg.get("resizable") else []
        processes.append(subprocess.Popen(DROP_ALL + ["Xvfb", cfg["display"], "-screen", "0", cfg["screen"],
                                                      "-nolisten", "tcp", *private, *resizable],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        deadline = time.monotonic() + 15
        while not x_socket(cfg["display"]).exists():
            if processes[0].poll() is not None:
                raise RuntimeError(f"Xvfb exited with status {processes[0].poll()}")
            if time.monotonic() > deadline:
                raise RuntimeError("Timed out waiting for Xvfb")
            time.sleep(0.1)
        if cfg.get("private"):
            prove_display(cfg["display"])  # (after each start of Xvfb, before x11vnc connects)
        if cfg["vnc"]:
            # No TCP listener; only the private Unix socket. -rfbport 0 ends only x11vnc's IPv4 listener: its
            # IPv6 one stays on [::]:5900 without a password (in a pod, the agent's and the services' to reach) unless
            # -rfbportv6 -1 and -noipv6 end it too. Started only once it accepts connections, and proven to listen
            # nowhere else (inet_listeners); otherwise the run stops with what was found.
            errors = tempfile.TemporaryFile()
            processes.append(subprocess.Popen(DROP_ALL + ["x11vnc", "-display", cfg["display"], "-unixsock",
                                                          str(VNC_DIR / "vnc.sock"), "-rfbport", "0",
                                                          "-rfbportv6", "-1", "-noipv6", "-forever",
                                                          "-shared", "-nopw", "-quiet",
                                                          *([] if cfg.get("selection") else ["-nosel"]),
                                                          *(["-xrandr"] if cfg.get("resizable") else []),
                                                          *(["-noshm"] if cfg.get("private") or cfg.get("no_shm")
                                                            else [])],
                                              stdout=subprocess.DEVNULL, stderr=errors))
            wait_for_unix_listener(VNC_DIR / "vnc.sock", processes[-1], errors, "x11vnc")
        for name, process in zip(("Xvfb", "x11vnc"), processes):
            listening = inet_listeners(process.pid) if isinstance(getattr(process, "pid", None), int) else []
            if listening:
                raise RuntimeError(f"{name} listens on the network ({', '.join(listening)}): the display would be "
                                   "open to every process of the sandbox's network")
    except BaseException:
        for process in processes:
            stop_process(process)
        raise
    return processes


AUDIO_CONFIG = Path("/sandbox/session/audio.json")
AUDIO_DIR = Path("/tmp/sandbox-audio")
AUDIO_SOCKET = AUDIO_DIR / "native"
AUDIO_UID = 2  # PulseAudio refuses to run as root (the sandbox's uid 0): a user of its own, as the proxy has


def audio_command(socket_path=AUDIO_SOCKET):
    """PulseAudio as AUDIO_UID without capabilities: a null sink (what is played can be recorded from its monitor,
    nothing reaches a sound card) and the native protocol on SOCKET_PATH for the agent's programs."""
    return [*DROP_ALL[:1], f"--reuid={AUDIO_UID}", f"--regid={AUDIO_UID}", "--clear-groups", *DROP_ALL[1:],
            # --disallow-module-loading: a client (the agent) loads nothing more into this process, which runs
            # outside Firejail (a module is a shared library: its code would run here).
            "pulseaudio", "--daemonize=no", "--exit-idle-time=-1", "--disallow-exit", "--disallow-module-loading",
            "--disable-shm=yes", "--use-pid-file=no", "-n",
            "--load=module-null-sink sink_name=sandbox sink_properties=device.description=sandbox",
            f"--load=module-native-protocol-unix socket={socket_path} auth-anonymous=1",
            "--load=module-always-sink"]


def start_audio(cfg, which=shutil.which, popen=subprocess.Popen, directory=AUDIO_DIR, uid=AUDIO_UID):
    """--audio: a sound server only inside the sandbox, before the agent; [] (and a note) when the image has none.
    Not fail-closed as the display is: without it nothing is opened, the agent's programs just find no sound."""
    if not which("pulseaudio"):
        print("agent-sandbox: --audio: this image has no PulseAudio; make one with: sandbox-ai images recipe media "
              "--from AGENT, then start with --image-variant media", file=sys.stderr)
        return []
    directory.mkdir(mode=0o755, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chown(directory, uid, uid)
    socket_path = directory / "native"
    errors = tempfile.TemporaryFile()
    env = {"HOME": str(directory), "XDG_RUNTIME_DIR": str(directory), "PATH": base_env()["PATH"]}
    process = popen(audio_command(socket_path), env=env, stdout=subprocess.DEVNULL, stderr=errors)
    try:
        wait_for_unix_listener(socket_path, process, errors, "pulseaudio")
    except RuntimeError as exc:
        stop_process(process)
        print(f"agent-sandbox: --audio: {exc}", file=sys.stderr)
        return []
    return [process]


def inet_listeners(pid, proc="/proc"):
    """["tcp6 [::]:5900", ...]: the TCP listeners and bound UDP sockets of process PID in this network namespace
    (its sockets' inodes in PROC/net's tables). Its sockets that cannot be read count as a listener ("unknown")."""
    inodes = set()
    try:
        for entry in os.listdir(f"{proc}/{pid}/fd"):
            with contextlib.suppress(OSError):
                target = os.readlink(f"{proc}/{pid}/fd/{entry}")
                if target.startswith("socket:["):
                    inodes.add(target[8:-1])
    except OSError as exc:
        return [f"unknown ({exc.strerror or exc})"]
    found = []
    for table in ("tcp", "tcp6", "udp", "udp6"):
        try:
            lines = Path(f"{proc}/net/{table}").read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            fields = line.split()
            if len(fields) > 9 and fields[9] in inodes and (table.startswith("udp") or fields[3] == "0A"):
                address, _, port = fields[1].rpartition(":")
                shown = str(ipaddress.ip_address(bytes.fromhex(address)[::-1] if len(address) == 8 else b"".join(
                    bytes.fromhex(address[i:i + 8])[::-1] for i in range(0, 32, 8)))) if len(address) in (8, 32) \
                    else address
                found.append(f"{table} {'[' + shown + ']' if ':' in shown else shown}:{int(port, 16)}")
    return found


def wait_for_unix_listener(path, process, errors, name, timeout=15.0):
    """Wait until PROCESS accepts connections on the Unix socket PATH; RuntimeError with what it wrote to
    ERRORS (a file) if it exits or does not get there within TIMEOUT."""
    deadline = time.monotonic() + timeout
    while True:
        if process.poll() is not None or time.monotonic() > deadline:
            errors.seek(0)
            text = errors.read()[-2000:].decode("utf-8", "replace").strip()
            state = f"exited with status {process.poll()}" if process.poll() is not None else "did not listen"
            raise RuntimeError(f"{name} {state}" + (f": {text}" if text else ""))
        with socket.socket(socket.AF_UNIX) as probe:
            probe.settimeout(1)
            try:
                probe.connect(str(path))
                return
            except OSError:
                pass
        time.sleep(0.1)


LOG_WRITE_FAILED = {}  # log name: the error of its last failed write (said once, until a write works again)


def log_event(name, record):
    """RECORD as a line of the log NAME in LOG_DIR; True if written. A write that fails - a full disk (ENOSPC, EDQUOT),
    EIO - loses that record and is said once (log_write_failed), never raised: the monitor that writes (the file log,
    DNS, the firewall's refusals) goes on, and the run with its kill switch and approvals. Before, the file log's
    thread ended at the first ENOSPC, unseen, for the rest of the run."""
    record = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **record}
    try:
        append_record(LOG_DIR / name, (json.dumps(record) + "\n").encode())
    except OSError as exc:
        log_write_failed(name, exc)
        return False
    if LOG_WRITE_FAILED.pop(name, None) is not None:
        with contextlib.suppress(Exception):
            print(f"agent-sandbox: the log {name} is written again (records in between are lost)", file=sys.stderr,
                  flush=True)
    return True


def mount_of(path, mountinfo="/proc/self/mountinfo"):
    """(mount point, file system type) of the file system PATH lies on, as this process sees it (the longest mount
    point of mountinfo that holds it), else (None, None)."""
    try:
        with open(mountinfo, encoding="utf-8", errors="surrogateescape") as stream:
            lines = stream.read().splitlines()
        real = os.path.realpath(path)
    except OSError:
        return None, None
    best = (None, None)
    for line in lines:
        fields = line.split(" ")
        if len(fields) < 10 or "-" not in fields[6:]:
            continue
        point = re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), fields[4])
        if (real == point or real.startswith(point.rstrip("/") + "/")) and len(point) >= len(best[0] or ""):
            best = (point, fields[fields.index("-", 6) + 1])
    return best


def filesystem_text(path):
    """The file system PATH lies on in words - where it is mounted, its type (a tmpfs is said as one), its free bytes
    and free inodes: "the file system of /sandbox/log (ext4 at /sandbox/log): 0 MiB of 931 GiB free, 0 of 61 million
    inodes free". A full disk is not assumed: "No space left on device" comes as well from a tmpfs, a quota or the
    inodes running out (user report 2026-11-20: "the disk is not full"). "" when it cannot be read."""
    try:
        info = os.statvfs(path)
    except OSError:
        return ""
    point, kind = mount_of(path)
    free, total = info.f_bavail * info.f_frsize, info.f_blocks * info.f_frsize
    where = f"{kind} at {point}" if kind and point else kind or "its file system"
    inodes = f"{info.f_favail} of {info.f_files} inodes free" if info.f_files else "inodes not counted there"
    return (f"the file system of {path} ({where}): {free >> 20} MiB of {total >> 20} MiB free, {inodes}"
            + ("; a tmpfs holds it in memory: its size is set where it is mounted" if kind == "tmpfs" else "")
            + ("; no inodes left: many small files fill it" if info.f_files and info.f_favail == 0 else ""))


def log_write_failed(name, exc):
    """The log NAME could not be written (EXC): said once on standard error and as a safeguard (the human gets the
    warning: the file system that refused is named, with its free bytes and inodes) until a write of it works again;
    never raises."""
    if name in LOG_WRITE_FAILED:
        return
    LOG_WRITE_FAILED[name] = getattr(exc, "errno", None)
    reason = exc.strerror or str(exc) or type(exc).__name__
    full = getattr(exc, "errno", None) in (errno.ENOSPC, errno.EDQUOT)
    where = filesystem_text(LOG_DIR) if full else ""
    text = (f"the log {name} cannot be written ({reason}" + (f"; {where}" if where else "")
            + "): its records are lost until it can be written again; the run, its kill switch and approvals go on")
    with contextlib.suppress(Exception):
        print(f"agent-sandbox: warning: {text}", file=sys.stderr, flush=True)
    safeguard_event("guard", f"the log {name}", text)


SAFEGUARD_FILE = "safeguard-events.jsonl"
SAFEGUARD_LIMIT = 4 << 20


def safeguard_event(kind, what, why, directory=None, **fields):
    """A safeguard the supervisor applied (KIND "mode", "policy" or "guard"; WHAT was refused, WHY), for the
    launcher's safeguard watch (safeguards.py, which says the fix): a line of CONTROL_DIR/safeguard-events.jsonl,
    which the agent cannot see. Plain text, bounded; never raises."""
    directory = Path(directory) if directory is not None else CONTROL_DIR
    with contextlib.suppress(Exception):
        if not directory.is_dir():
            return
        path = directory / SAFEGUARD_FILE
        with contextlib.suppress(FileNotFoundError):
            if path.stat().st_size >= SAFEGUARD_LIMIT:
                return
        entry = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "kind": str(kind)[:20],
                 "what": printable_text(str(what), 300), "why": printable_text(redact_text(str(why)), 500),
                 **{key: printable_text(str(value), 200) for key, value in fields.items() if value is not None}}
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with open(fd, "a") as stream:
            stream.write(json.dumps(entry) + "\n")


def start_loggers(broker=None, quiet=(), who=None, canaries=None, network=None, opened=None):
    # Runs in PID 1 outside Firejail; the agent cannot see LOG_DIR. WHO (an Attribution) names the process
    # behind a refused lookup or a dropped packet; CANARIES (Canaries) checks the names looked up. OPENED() -> whether
    # the run is in the security mode open now (Pentest Mode): the DNS stub's OPENED.
    cfg = json.loads(SESSION_CONFIG.read_text())
    set_activity_redaction(cfg.get("redact_activity"))  # (the supervisor's records: processes, MCP calls)
    stop = threading.Event()
    stop.seen = memory_part("denied seen", set())
    stop.threads = []
    def denied_loop():
        watch = DeniedWatch()
        while not stop.wait(1):
            watch.poll(stop.seen, who)
    # (config.json "shared_wildcards": those below a shared service whose risk the human confirmed at the start)
    confirmed = {str(v).lower() for v in cfg.get("shared_wildcards", []) or [] if isinstance(v, str)}
    starting = {wildcard_suffix(v, shared_ok=str(v).lower() in confirmed) for v in cfg.get("wildcards", [])}

    def wildcards():
        with WILDCARDS_LOCK:
            return starting | WILDCARDS
    pending_hosts = frozenset(str(v).lower() for v in cfg.get("pending_hosts", []) or [] if isinstance(v, str))
    blocklists = DnsBlocklists(cfg["dns_lists"]) if isinstance(cfg.get("dns_lists"), dict) else None
    hints = DnsHints()  # what the stub answers: the SYN gate's questions name it (a hint)
    dns = (set(cfg["pinned"]), 53, stop, broker, quiet, who, canaries, network.nameservers if network else None, 53,
           wildcards, HostsPins(), lambda: pending_hosts, blocklists, hints, getattr(network, "follow", None), opened)

    def syn_loop():
        SynWatch(network, broker, who, hints=hints).run(stop)
    loggers = [(denied_loop, ()), (dns_logger, dns), (process_logger, (stop, 0.5, Path("/proc"),
                                                                     [cfg.get("env", {})[k] for k in cfg.get("secret_names", [])
                                                                      if k in cfg.get("env", {})]))]
    # (the stub over TCP too: a truncated answer's retry, dig +tcp, a zone transfer - dns_tcp_front)
    loggers.append((dns_tcp_front, (53, stop, dns[7], opened, canaries, blocklists, who)))
    if network is not None and network.gated and who is not None:  # the SYN gate's questions and resets
        loggers.append((syn_loop, ()))
    if cfg["watch"]:  # file access only with an explicit --log-dir
        loggers.append((file_logger, (cfg["watch"], stop, FILE_PRUNE_SECONDS, cfg.get("file_reads") or "folders")))
    # The logs that grow during a long run, rotated while it runs (the connection log too: the proxy holds it open).
    held = cfg["proxy"].get("log") if isinstance(cfg.get("proxy"), dict) else None
    loggers.append((log_rotator, (stop, held if isinstance(held, str) and "/" not in held else None)))
    for target, args in loggers:
        thread = threading.Thread(target=logger_kept, args=(target, args, stop), name=target.__name__, daemon=True)
        thread.start()
        stop.threads.append(thread)
    return stop


def logger_kept(target, args, stop, pause=5.0):
    """TARGET(*ARGS) - one of the run's log threads (the firewall's refusals, DNS, processes, files) - kept running
    until STOP is set: an exception it did not expect (a fork refused at the process limit, a full disk) is said once
    per kind on stderr (the supervisor's log) and it starts again after PAUSE s. One such error ended the thread for
    the rest of a run before, its records lost without a word after the traceback."""
    said = set()
    while True:
        try:
            target(*args)
            return  # (it ends when STOP is set)
        except Exception as exc:  # noqa: BLE001 - a log thread is kept, whatever stopped it
            kind = type(exc).__name__
            if kind not in said:
                said.add(kind)
                print(f"agent-sandbox: the {target.__name__} log stopped ({kind}: {exc}); it starts again in "
                      f"{pause:g} s", file=sys.stderr, flush=True)
        if stop.wait(pause):
            return


PROCESS_LOG_LIMIT = 256 << 20  # processes.jsonl per log directory (rotate_logs keeps it below: a stop, then)
# The logs of the log directory that grow while a run runs - one run lives for days: its file watch wrote 8 GB, its
# connection log 6 GB - are rotated during the run (log_rotator, every LOG_ROTATE_EVERY seconds): one larger than
# LOG_PART goes compressed into older parts, at most LOG_ARCHIVE_LIMIT of them per log (the oldest dropped). What
# every reader reads of a log is its newest part (sandbox-ai logs, report: the newest 32 MiB), which stays in place.
LOG_PART = 128 << 20
LOG_ARCHIVE_LIMIT = 1 << 30
LOG_ROTATE_EVERY = 60
# (each opened for every record; tools.jsonl: the agent's tool calls, HookServer.write; mcp-calls.jsonl: the MCP relays'
# calls, McpRelays.stream - a RecordFile)
ROTATED_LOGS = ("files.jsonl", "processes.jsonl", "dns.jsonl", "egress-denied.jsonl", "tools.jsonl", "mcp-calls.jsonl")
# A writer may have opened a shared log just before rotate_shared_log renamed it away and write its record after the
# part was compressed: what the renamed file holds after this many seconds is added to the compressed part.
SHARED_ROTATE_GRACE = 0.2
LOG_LEVEL = 3  # gzip's level: JSON lines shrink to a quarter or less, at about 100 MB/s


def compress_into(source, target, end=None):
    """The bytes of the open file SOURCE (a descriptor) from its start up to END (None: to its end, also what is
    appended meanwhile) compressed into the new file TARGET (0600, never through a link), made under a temporary name
    and fsynced; the bytes read."""
    temporary = target.with_name(f".{target.name}.{os.getpid()}-{os.urandom(4).hex()}.tmp")
    out = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    offset = 0
    try:
        with open(out, "wb", closefd=False) as raw, \
                gzip.GzipFile(filename=target.name[:-3], mode="wb", compresslevel=LOG_LEVEL, fileobj=raw) as packed:
            while end is None or offset < end:
                data = os.pread(source, 1 << 20 if end is None else min(1 << 20, end - offset), offset)
                if not data:
                    break
                packed.write(data)
                offset += len(data)
        os.fsync(out)
        os.replace(temporary, target)
        return offset
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
    finally:
        os.close(out)


def drop_older_parts(directory, pattern, limit):
    """The oldest files of DIRECTORY whose names PATTERN matches (the oldest sort first) go while they hold more than
    LIMIT bytes; the names removed."""
    found = []
    with contextlib.suppress(OSError), os.scandir(directory) as listing:
        for entry in listing:
            if pattern.fullmatch(entry.name) and entry.is_file(follow_symlinks=False):
                found.append((entry.name, entry.stat(follow_symlinks=False).st_size))
    found.sort()
    total, removed = sum(size for _, size in found), []
    for name, size in found:
        if total <= limit:
            break
        with contextlib.suppress(OSError):
            os.unlink(Path(directory) / name)
            total -= size
            removed.append(name)
    return removed


def rotate_shared_log(path, limit=LOG_ARCHIVE_LIMIT, when=None):
    """PATH (a log written one record at a time, opened for each: files.jsonl, processes.jsonl ...) renamed away - the
    next record starts a new one - and compressed into PATH.TIME.gz; the oldest such parts go beyond LIMIT bytes. Left
    uncompressed as PATH.TIME when the disk takes no compressed copy (sandbox-ai gc compresses it later). The name of
    the older part, or None (nothing to rotate, or another run did it first)."""
    path = Path(path)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime(time.time() if when is None else when))
    kept = path.with_name(f"{path.name}.{stamp}")
    if kept.exists() or kept.with_name(kept.name + ".gz").exists():
        return None
    # Never over a part that is there: another run of the project rotates the same log, and a rename replaces - the
    # look above and the rename are two steps. A second name for the file (which fails when the name is taken), then
    # the first one removed; a file system without links: renamed as before.
    try:
        os.link(path, kept, follow_symlinks=False)
    except FileNotFoundError:
        return None
    except FileExistsError:
        return None
    except (OSError, NotImplementedError):
        try:
            os.rename(path, kept)  # (a link is renamed as itself, never followed)
        except FileNotFoundError:
            return None
    else:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
    try:
        fd = os.open(kept, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return kept.name
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return kept.name
        packed = kept.with_name(kept.name + ".gz")
        done = compress_into(fd, packed)
        # A record written after the last read (its writer opened PATH before the rename): another gzip member.
        time.sleep(SHARED_ROTATE_GRACE)
        size = os.fstat(fd).st_size
        if size > done:
            with open(packed, "ab") as stream:
                stream.write(gzip.compress(os.pread(fd, size - done, done), LOG_LEVEL))
                stream.flush()
                os.fsync(stream.fileno())
    except OSError:
        return kept.name
    finally:
        os.close(fd)
    with contextlib.suppress(OSError):
        os.unlink(kept)
    drop_older_parts(path.parent, re.compile(re.escape(path.name) + r"\.\d{8}-\d{6}\.gz"), limit)
    return kept.name + ".gz"


def compress_held(source, target, before_placing=None):
    """The log SOURCE (a descriptor of a file a writer holds open, writing with append_locked) compressed into the new
    file TARGET and then emptied: copied to its end while the writer goes on and synced; then, holding the writer's
    lock, what it appended meanwhile copied, TARGET made durable and in place (BEFORE_PLACING() called just before:
    the compressed copy is complete - what makes room for TARGET happens only then, never for a copy that failed),
    and SOURCE emptied. The bytes moved."""
    temporary = target.with_name(f".{target.name}.{os.getpid()}-{os.urandom(4).hex()}.tmp")
    out = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    offset, locked = 0, False
    try:
        with open(out, "wb", closefd=False) as raw:
            packed = gzip.GzipFile(filename=target.name[:-3], mode="wb", compresslevel=LOG_LEVEL, fileobj=raw)
            try:
                for final in (False, True):
                    if final:  # the bulk is on disk: what is left is short, the writer waits only for that
                        packed.flush()
                        raw.flush()
                        os.fsync(out)
                        try:
                            fcntl.flock(source, fcntl.LOCK_EX)
                            locked = True
                        except OSError:
                            pass
                    while True:
                        data = os.pread(source, 1 << 20, offset)
                        if not data:
                            break
                        packed.write(data)
                        offset += len(data)
            finally:
                packed.close()
        os.fsync(out)
        if before_placing is not None:
            before_placing()
        os.replace(temporary, target)
        os.ftruncate(source, 0)
        return offset
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
    finally:
        if locked:
            with contextlib.suppress(OSError):
                fcntl.flock(source, fcntl.LOCK_UN)
        os.close(out)


def append_locked(fd, data):
    """DATA appended to the log FD (opened with O_APPEND) whole, under an exclusive lock on the file: the rotation of
    a log held open (rotate_held_log) takes the same lock for its last copy and the emptying, so no record is written
    in between and lost. DATA may be a function of the file's size, called under the lock (a size smaller than the
    last one: the log was rotated meanwhile). A file that cannot be locked (a device) is written all the same. The
    file's size after the write."""
    locked = False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        locked = True
    except OSError:
        pass
    try:
        size = os.fstat(fd).st_size
        if callable(data):
            data = data(size)
        data = line_start(fd, size) + data
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        return size + len(data)
    finally:
        if locked:
            with contextlib.suppress(OSError):
                fcntl.flock(fd, fcntl.LOCK_UN)


def line_start(fd, size):
    """b"\\n" when the log FD (SIZE bytes long) ends in a cut line - its writer was killed in the middle of a record -,
    so that the next record starts a line of its own instead of being lost with the cut one; else b"" (also for a
    descriptor that cannot be read: opened for writing only)."""
    if size <= 0:
        return b""
    try:
        return b"" if os.pread(fd, 1, size - 1) in (b"\n", b"") else b"\n"
    except OSError:
        return b""


def append_record(path, data, mode=0o666):
    """DATA (whole records, each with its newline) appended to the log PATH, opened for it (made with MODE, the umask
    applied): whole, under the file's lock (append_locked), after a cut line ended. OSError when it cannot be written."""
    fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_CLOEXEC, mode)
    try:
        return append_locked(fd, data)
    finally:
        os.close(fd)


class RecordFile:
    """A log written as a stream (print(..., file=...), McpGateway's records) that is opened for each record: its
    rotation during the run (rotate_shared_log renames it) never leaves the writer in the renamed file. What a thread
    writes is kept until its line ends, then appended whole (append_record): two threads never mix their lines."""

    def __init__(self, path):
        self.path, self.pending = path, threading.local()

    def write(self, text):
        held = getattr(self.pending, "text", "") + text
        if "\n" in held:
            done, _, held = held.rpartition("\n")
            with contextlib.suppress(OSError):
                append_record(self.path, (done + "\n").encode("utf-8", "replace"))
        self.pending.text = held
        return len(text)

    def flush(self):
        pass

    def close(self):
        pass


# A body of the connection log (its text or base64) at least LOG_BODY_REPEAT characters long that this part of the log
# holds already is written as a reference to it (logged_once): a model API's requests begin with the same system
# prompt and tools - their first 64 KiB, all the log keeps of them, were the same in request after request, two thirds
# of the log, and beyond gzip's 32 KiB window. The digests of the last LOG_BODY_SEEN bodies are remembered.
LOG_BODY_REPEAT = 4096
LOG_BODY_SEEN = 512


def logged_once(record, seen, limit=None):
    """RECORD (a connection log record) as it is written: each body ("request"/"response" "body") whose "text" or
    "base64" of LOG_BODY_REPEAT characters or more is in SEEN ({digest: {"connection", "time", "digest"}}, the bodies
    this part of the log holds, oldest first) without it and with "same_as" (that entry); a new one with its "digest",
    added to SEEN (at most LIMIT, LOG_BODY_SEEN: the oldest forgotten). A new dict; RECORD stays as it was."""
    limit = LOG_BODY_SEEN if limit is None else limit
    written = record
    for side in ("request", "response"):
        part = record.get(side)
        body = part.get("body") if isinstance(part, dict) else None
        if not isinstance(body, dict):
            continue
        key = "text" if isinstance(body.get("text"), str) else "base64" if isinstance(body.get("base64"), str) else None
        if key is None or len(body[key]) < LOG_BODY_REPEAT:
            continue
        digest = hashlib.blake2b(body[key].encode("utf-8", "surrogatepass"), digest_size=16).hexdigest()
        if digest in seen:
            body = {name: value for name, value in body.items() if name != key}
            body["same_as"] = seen[digest]
        else:
            seen[digest] = {"connection": record.get("connection"), "time": record.get("time"), "digest": digest}
            while len(seen) > limit:
                seen.pop(next(iter(seen)))
            body = {**body, "digest": digest}
        if written is record:
            written = dict(record)
        written[side] = {**part, "body": body}
    return written


# A binary answer (a download: a wheel, a tarball, a Git pack) is logged by its size, the SHA-256 of what the log
# would have held of it (its first 64 KiB) and its first BINARY_HEAD bytes (what kind of file it is): as base64 its
# first 64 KiB were 87 KB of every download that no compression shrinks - most of the log once the repeated bodies are
# references. "connection_bodies": "all" (defaults) logs them as before; what was sent (a binary upload) stays whole.
BINARY_HEAD = 64
CONNECTION_BODIES = ("text", "all")


def binary_answer(record):
    """RECORD (a connection log record) with its answer's binary body ("response" "body" "base64") as {"binary":
    {"logged" (bytes it held), "sha256" of them, "head" (the first BINARY_HEAD, base64)}} beside its size; a new dict.
    RECORD itself when its answer has no such body (or one that is not base64)."""
    part = record.get("response")
    body = part.get("body") if isinstance(part, dict) else None
    if not isinstance(body, dict) or not isinstance(body.get("base64"), str):
        return record
    try:
        data = base64.b64decode(body["base64"], validate=True)
    except ValueError:
        return record
    kept = {key: value for key, value in body.items() if key != "base64"}
    kept["binary"] = {"logged": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                      "head": base64.b64encode(data[:BINARY_HEAD]).decode()}
    return {**record, "response": {**part, "body": kept}}


def rotate_held_log(path, parts=None, limit=LOG_ARCHIVE_LIMIT):
    """A run's connection log, which the proxy holds open (appending): its content compressed into PATH.1.gz (the older
    parts moved up: PATH.2.gz ...; the oldest beyond LIMIT bytes dropped), then the file emptied in place - the proxy
    writes on at its start. Most of it is copied while the proxy writes on; the rest is copied, the part made durable
    and the file emptied under the lock the proxy writes each record under (append_locked): nothing written meanwhile
    is lost. The bytes moved, or 0."""
    path = Path(path)
    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return 0
        numbered = re.compile(re.escape(path.name) + r"\.(\d{1,3})\.gz")

        def move_up():
            # Only once the new part is complete: a compression that failed (a full disk) moved every older part up
            # all the same, at each try - a minute apart, until they reached 999 and were deleted.
            older = sorted(((int(numbered.fullmatch(entry.name).group(1)), entry.name)
                            for entry in os.scandir(path.parent) if numbered.fullmatch(entry.name)), reverse=True)
            for number, name in older:  # the oldest first: each one up by one
                if number >= 999:
                    with contextlib.suppress(OSError):
                        os.unlink(path.parent / name)
                    continue
                os.replace(path.parent / name, path.parent / f"{path.name}.{number + 1}.gz")
        moved = compress_held(fd, path.with_name(f"{path.name}.1.gz"), move_up)
    finally:
        os.close(fd)
    parts = sorted(((int(numbered.fullmatch(entry.name).group(1)), entry.name, entry.stat().st_size)
                    for entry in os.scandir(path.parent) if numbered.fullmatch(entry.name)))
    total = sum(size for _, _, size in parts)
    for _, name, size in reversed(parts):  # the highest number is the oldest
        if total <= limit:
            break
        with contextlib.suppress(OSError):
            os.unlink(path.parent / name)
            total -= size
    return moved


def rotate_logs(directory=None, held=None, part=None):
    """The logs of DIRECTORY (LOG_DIR) larger than PART (LOG_PART) rotated: those of ROTATED_LOGS (rotate_shared_log)
    and HELD, the run's connection log (rotate_held_log). [name] of those rotated; never raises."""
    directory = Path(directory) if directory is not None else LOG_DIR
    part = LOG_PART if part is None else part
    done = []
    for name in (*ROTATED_LOGS, *([held] if held else [])):
        with contextlib.suppress(Exception):
            info = os.stat(directory / name, follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_size <= part:
                continue
            if name == held:
                if rotate_held_log(directory / name):
                    done.append(name)
            elif rotate_shared_log(directory / name):
                done.append(name)
    return done


def log_rotator(stop, held=None, every=None):
    """The run's rotation of its log directory (rotate_logs) every EVERY (LOG_ROTATE_EVERY) seconds, until STOP."""
    while not stop.wait(LOG_ROTATE_EVERY if every is None else every):
        for name in rotate_logs(LOG_DIR, held):
            with contextlib.suppress(Exception):
                print(f"agent-sandbox: {name} grew past {LOG_PART >> 20} MiB: its older part is compressed beside it",
                      file=sys.stderr, flush=True)


def proc_bytes(path, limit=None):
    """The content of PATH (a /proc file), at most LIMIT bytes (None: all of it)."""
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    try:
        pieces, size = [], 0
        while limit is None or size < limit:
            piece = os.read(fd, 65536 if limit is None else limit - size)
            if not piece:
                break
            pieces.append(piece)
            size += len(piece)
        return b"".join(pieces)
    finally:
        os.close(fd)


class LiveSecrets:
    """The values of the secrets the human gives the running sandbox while it runs (`sandbox-ai secrets give RUN NAME
    --env`, control op "secret-env"): every redaction list of this supervisor that a start fills with the values of
    --env and --secret-env - the process log, the attribution of connections and canaries (Attribution), the MCP
    relays and their gateways, the hooks' server - registers here (hold) and takes each value given later (add), so
    that it is [redacted] there from then on as a start's would be. The host sends a value here before it is written
    where new shells read it. A value is never forgotten while the run goes on: `secrets revoke` takes it from the
    new shells only (one copied before is still redacted)."""

    def __init__(self):
        self.lock, self.values, self.holders = threading.Lock(), [], weakref.WeakSet()

    @staticmethod
    def merged(values, more):
        return sorted(set(values) | set(more), key=len, reverse=True)

    def hold(self, holder):
        """HOLDER (an object whose .values is a redaction list, longest first) from now on; the values given so far
        are in its list at once. Returns HOLDER."""
        with self.lock:
            self.holders.add(holder)
            if self.values:
                holder.values = self.merged(holder.values, self.values)
        return holder

    def add(self, values):
        """VALUES (as a start takes them: at least 6 characters are redacted) into every holder's list, every form of
        each (redaction_values); the number of values new."""
        with self.lock:
            given = [value for value in dict.fromkeys(values) if isinstance(value, str) and len(value) >= 6
                     and value not in self.values]
            new = [form for form in redaction_values(given) if form not in self.values]
            self.values += new
            for holder in list(self.holders):
                holder.values = self.merged(holder.values, new)
        return len(given)


class RedactedValues:
    """A redaction list of its own for LIVE_SECRETS (the process log's)."""
    __slots__ = ("values", "__weakref__")

    def __init__(self, values=()):
        self.values = sorted({v for v in values if isinstance(v, str) and len(v) >= 6}, key=len, reverse=True)


def secret_forms(value):
    """{text: encoding} of VALUE as a command line or a call may carry it: itself, URL-encoded (either case), JSON-escaped,
    hex and base64 (standard and URL-safe) at each of the three offsets a value can have in an encoded stream - a Basic
    login `user:VALUE` among them. The forms of canary.forms (the connection log's secret guard masks the same ones);
    a form shorter than 8 characters is none (what the guard's matcher takes), VALUE itself is kept from 6."""
    found = {value: "plain"}

    def add(text, encoding):
        if len(text) >= 8:
            found.setdefault(text, encoding)
    for safe in ("", "/"):
        quoted = urllib.parse.quote(value, safe=safe)
        add(quoted, "url")
        add(re.sub(r"%[0-9A-F]{2}", lambda match: match.group().lower(), quoted), "url")
    add(urllib.parse.quote_plus(value), "url")
    add(json.dumps(value)[1:-1], "json")
    add(value.replace("/", "\\/"), "json")
    data = value.encode()
    for skip in range(3):
        piece = data[skip:]
        encoded = base64.b64encode(piece[:len(piece) // 3 * 3]).decode()
        add(encoded, "base64")
        add(encoded.replace("+", "-").replace("/", "_"), "base64url")
    add(data.hex(), "hex")
    add(data.hex().upper(), "hex")
    return found


def redaction_values(values):
    """The list a supervisor's record (the process log, an MCP call, a hook) masks by value: every form (secret_forms) of
    each of VALUES (strings of 6 characters or more), longest first - a Basic login or a URL-encoded value on a command
    line is masked as the plain one is, whatever redact_activity says."""
    found = set()
    for value in values:
        if isinstance(value, str) and len(value) >= 6:
            found.update(secret_forms(value))
    return sorted(found, key=lambda text: (-len(text), text))


def masked_values(cfg, env, directory=None):
    """What the supervisor masks in its records, from the start's configuration CFG and the agent's environment ENV: the
    values of the variables named in secret_names (--env, --secret-env) and the run's canary tokens, in every form
    (redaction_values). The tokens come in the run's folder (DIRECTORY, default CONTROL_DIR: masked-values.json, hidden
    from the agent), not in config.json, which a program of the sandbox reads - a list of the decoys in its reach lets it
    take every secret but them (report NV39); a start of an older version has them in cfg["masked_values"] still."""
    given = [env[name] for name in cfg.get("secret_names", []) if name in env]
    tokens = list(cfg.get("masked_values") or [])
    with contextlib.suppress(OSError, ValueError, RecursionError, TypeError):
        with open(Path(directory or CONTROL_DIR) / "masked-values.json", "rb") as stream:
            record = json.loads(stream.read(1 << 20))
        if isinstance(record, dict) and isinstance(record.get("values"), list):
            tokens += record["values"]
    return redaction_values([*given, *tokens])


LIVE_SECRETS = LiveSecrets()
LIVE_SECRET_LIMIT = 64  # values one request of op "secret-env" gives
LIVE_SECRET_SIZE = 1 << 16  # characters of one


def process_logger(stop, interval=0.5, proc=Path("/proc"), secret_values=(), limit=PROCESS_LOG_LIMIT):
    """processes.jsonl: every process that appears in the sandbox (polled: very short ones can be missed),
    with its command line, redacted (patterns, and the exact values of SECRET_VALUES: what --env and
    --secret-env pass). Runs in PID 1 outside Firejail, which sees the agent's processes. Stops at LIMIT."""
    seen = set()
    memory_part("processes seen", lambda: len(seen))
    held = LIVE_SECRETS.hold(RedactedValues(secret_values))  # (and what `secrets give --env` gives later)
    try:
        written = (LOG_DIR / "processes.jsonl").stat().st_size
    except OSError:
        written = 0
    # Paths as text and the files as bytes, read by os.read: this looks at every process twice a second (pathlib, text
    # decoding and buffered files took two thirds of each look).
    where = str(proc)
    while not stop.wait(interval):
        if written >= limit:
            try:  # rotated meanwhile (rotate_logs): what the file holds now counts
                written = (LOG_DIR / "processes.jsonl").stat().st_size
            except OSError:
                written = 0
        if written >= limit:
            log_event("processes.jsonl", {"error": f"processes.jsonl reached {limit >> 20} MiB; no more entries"})
            return
        try:
            names = [name for name in os.listdir(where) if name.isdigit()]
        except OSError:
            continue
        current = set()
        for name in names:
            try:
                pid = int(name)
                stat_fields = proc_bytes(f"{where}/{name}/stat").rsplit(b")", 1)[1].split()
                start = stat_fields[19]
                key = (pid, start)
                current.add(key)
                if key in seen:
                    continue
                argv = proc_bytes(f"{where}/{name}/cmdline", 4096).split(b"\0")
            except (OSError, IndexError, ValueError):
                continue
            seen.add(key)
            command = " ".join(part.decode("utf-8", "replace") for part in argv if part)
            command = record_text(record_values(command, held.values))
            if command:
                entry = {"pid": pid, "ppid": int(stat_fields[1]), "command": command[:1000]}
                log_event("processes.jsonl", entry)
                written += len(json.dumps(entry)) + 32
        seen &= current


DENIED_SETS = [f"denied{version}" for version in (4, 6)]
# Both sets are listed by one nft process (two commands, separated by ";"): the supervisor looks every second of the
# run, and each nft process costs some 3 ms of CPU time. An nft that refuses the pair makes this False: from then
# on each set has a process of its own, as before.
DENIED_TOGETHER = {"pair": True}


def json_documents(text):
    """The JSON values in TEXT, one after the other (nft -j prints one per command it runs)."""
    decoder, found, position = json.JSONDecoder(), [], 0
    while True:
        while position < len(text) and text[position].isspace():
            position += 1
        if position >= len(text):
            return found
        value, position = decoder.raw_decode(text, position)
        found.append(value)


def denied_documents():
    """What nft -j lists of the sets of dropped destinations: [JSON document]; a set nft does not list has none."""
    if DENIED_TOGETHER["pair"]:
        command = ["nft", "-j"]
        for name in DENIED_SETS:
            command += [*([";"] if len(command) > 2 else []), "list", "set", "inet", "agent_sandbox", name]
        result = subprocess.run(command, text=True, capture_output=True)
        if not result.returncode:
            return json_documents(result.stdout)
        DENIED_TOGETHER["pair"] = False
    documents = []
    for name in DENIED_SETS:
        result = subprocess.run(["nft", "-j", "list", "set", "inet", "agent_sandbox", name],
                                text=True, capture_output=True)
        if not result.returncode:
            documents.append(json.loads(result.stdout))
    return documents


# What nft -j lists for a set's protocol where /etc/protocols is missing (the images carry none): its number.
PROTOCOL_NAMES = {1: "icmp", 6: "tcp", 17: "udp", 58: "ipv6-icmp"}


def protocol_name(value):
    """VALUE as nft -j lists a set element's protocol ("tcp", or 6 where /etc/protocols is missing) by its name: what
    egress-denied.jsonl, its readers and the process lookup (Attribution.by_remote) speak; an unknown one as listed."""
    try:
        return PROTOCOL_NAMES.get(int(value), value)
    except (TypeError, ValueError):
        return value


def poll_denied(seen, who=None):
    """egress-denied.jsonl: each destination the firewall dropped (first time), with the process whose socket
    is connected to it (WHO, an Attribution; a TCP socket waits in SYN_SENT while it retries). A look whose nft
    cannot be started now (fork refused at the sandbox's process limit: EAGAIN; no file descriptors left) is left for
    the next one - it ended denied_loop's thread for the rest of a run before."""
    try:
        documents = denied_documents()
    except (OSError, subprocess.SubprocessError):
        return False
    for document in documents:
        for item in document.get("nftables", []):
            for elem in item.get("set", {}).get("elem", []):
                if isinstance(elem, dict) and "elem" in elem:
                    elem = elem["elem"].get("val", elem["elem"])
                key = tuple(elem["concat"]) if isinstance(elem, dict) and "concat" in elem else None
                if key and key not in seen:
                    seen.add(key)
                    protocol = protocol_name(key[1])
                    found = who.by_remote(protocol, key[0], key[2]) if who is not None else {}
                    log_event("egress-denied.jsonl", {"address": key[0], "protocol": protocol, "port": key[2], **found,
                                                      **denied_note(protocol, key[2])})
    return True


NETLINK_NETFILTER = 12
NFT_MSG_GETSETELEM = (10 << 8) | 13  # (subsystem nftables, message GETSETELEM)
NLM_F_REQUEST_DUMP = 0x1 | 0x300
NLA_ALIGN = 4
DENIED_CHECK_EVERY = 30  # s: nft lists the sets whatever the count said (a count that cannot be trusted is found out)


def netlink_elem_count(sock, family, table, name, sequence=1):
    """How many elements the nftables set NAME of TABLE (nfproto FAMILY) holds, asked over the netlink socket SOCK
    (a NETLINK_NETFILTER socket) with a GETSETELEM dump - no process is started. 0 for a set or table the kernel does
    not know (ENOENT). Raises OSError for anything else (an error answer, a message cut off)."""
    def attribute(kind, value):
        value = value.encode() + b"\0"
        return struct.pack("=HH", 4 + len(value), kind) + value + b"\0" * (-len(value) % NLA_ALIGN)
    body = struct.pack("=BBH", family, 0, 0) + attribute(1, table) + attribute(2, name)
    sock.send(struct.pack("=IHHII", 16 + len(body), NFT_MSG_GETSETELEM, NLM_F_REQUEST_DUMP, sequence, 0) + body)
    count = 0
    while True:
        data = sock.recv(1 << 20)
        position = 0
        while position + 16 <= len(data):
            length, kind, _flags, _seq, _pid = struct.unpack_from("=IHHII", data, position)
            if length < 16 or position + length > len(data):
                raise OSError(errno.EBADMSG, "a netlink message cut off")
            if kind == 3:  # NLMSG_DONE
                return count
            if kind == 2:  # NLMSG_ERROR
                code = -struct.unpack_from("=i", data, position + 16)[0] if length >= 20 else errno.EBADMSG
                if code == errno.ENOENT:
                    return 0
                raise OSError(code or errno.EBADMSG, "netlink error")
            # NEWSETELEM: nfgenmsg (4 bytes), then attributes; ELEMENTS (3) is a list of one nested attribute each
            attributes, end = position + 16 + 4, position + length
            while attributes + 4 <= end:
                size, atype = struct.unpack_from("=HH", data, attributes)
                if size < 4:
                    raise OSError(errno.EBADMSG, "a netlink attribute without size")
                if atype & 0x3fff == 3:
                    inner, stop = attributes + 4, min(attributes + size, end)
                    while inner + 4 <= stop:
                        inner_size = struct.unpack_from("=H", data, inner)[0]
                        if inner_size < 4:
                            raise OSError(errno.EBADMSG, "a netlink attribute without size")
                        count += 1
                        inner += inner_size + (-inner_size % NLA_ALIGN)
                attributes += size + (-size % NLA_ALIGN)
            position += length + (-length % NLA_ALIGN)


class DeniedWatch:
    """What denied_loop looks with: the sets of dropped destinations only grow (no timeout, no flush), so the number of
    their elements says whether there is anything new. It is asked over a netlink socket - no process - and nft is
    started to read the records only when it changed (a refusal is recorded within the second, as before), so an idle
    sandbox forks nothing here (it forked nft every second: some 3 ms of CPU each). Its safeguards: nft reads the sets
    every DENIED_CHECK_EVERY s whatever the count says, and a record found that the count had not announced (or a
    socket that fails) puts the look back to nft every second for the rest of the run - as before this class.
    COUNTS is the function that returns the counts (a tuple) or raises OSError; CLOCK the time."""

    def __init__(self, counts=None, clock=time.monotonic):
        self.counts = counts or self.netlink_counts
        self.clock = clock
        self.sock = None
        self.last = None
        self.checked = None
        self.trusted = True

    def netlink_counts(self):
        if self.sock is None:
            self.sock = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, NETLINK_NETFILTER)
            self.sock.settimeout(2)
        return tuple(netlink_elem_count(self.sock, 1, "agent_sandbox", name) for name in DENIED_SETS)

    def poll(self, seen, who=None):
        """One look: nft reads the sets when the counts changed, were not read, or the last full look is old."""
        now = self.clock()
        counts = None
        if self.trusted:
            try:
                counts = self.counts()
            except (OSError, struct.error):
                self.trusted = False
                if self.sock is not None:
                    self.sock.close()
                    self.sock = None
        if (counts is not None and counts == self.last and self.checked is not None
                and now - self.checked < DENIED_CHECK_EVERY):
            return
        before = len(seen)
        if not poll_denied(seen, who):
            return  # (nft could not be started: the next look asks again)
        if counts is not None and counts == self.last and len(seen) > before:
            self.trusted = False  # a refusal the count did not announce: nft every second from here on
        self.last, self.checked = counts, now


SYN_HINT_NAMES = 3  # names of the run's DNS a question names; the others are counted
SYN_WATCH_EVERY = 1.0  # seconds between two looks at the connections waiting for the gate
# A scan (review of ARTEX r2, finding 4): one question per address for the ports waiting there (at most SYN_GROUP_PORTS),
# and at most SYN_OPEN_QUESTIONS of the gate's questions open at a time - the run's others (OPEN_QUESTIONS) still asked.
SYN_GROUP_PORTS = 1024
SYN_OPEN_QUESTIONS = 8
SYN_GROUPS_KEPT = 4096  # questions whose ports a later denial covers, kept per run (the oldest go first)
SYN_RETRY = 10.0  # seconds before a question the broker refused for now (too many questions) is filed again
DESTINATION = LazyRegex(r"\[?([0-9A-Fa-f:.]+)\]?:([0-9]{1,5})")
SKUID_MARK = LazyRegex(r"meta skuid ([0-9]{1,10})")  # a VPN "mark" that is a user of its own (tor's)


class SynWatch:
    """What the SYN gate holds (GATE_CHAINS): the connections of the agent that no rule lets through yet. Their SYN
    is dropped and the client's TCP stack sends it again - the socket waits in SYN_SENT, which Attribution reads in
    /proc/net/tcp with the destination the agent meant. For each such destination nobody decided about, the run's
    broker is asked (a "connect" question, as the proxy asks it for a connection it holds; WAIT=False: the SYN is
    held by the firewall, no thread waits) and, once the human allowed it, the next SYN goes through to the proxy.
    The destinations the human denied (the broker's decisions "deny" for a connect, and what it refused for good: a
    "block always") are given to the firewall as REFUSED: their SYN is answered with a reset, a closed
    port. A destination whose sockets are gone is asked afresh at the agent's next try; one asked and not answered
    is asked again after the question's timeout. NETWORK: the RuntimeNetwork (allows, set_refused), BROKER: the
    ApprovalBroker (None: nobody is asked, the gate then answers with a reset itself), WHO: the Attribution. HINTS (a
    DnsHints): the names the run's own DNS answered for an address lately - the question names up to SYN_HINT_NAMES of
    them and how many more ("dns_hint"), as a hint and no proof: allowing opens the address and port, and the name the
    connection asks for is judged by the proxy. A scan: the ports of one address that wait are one question ("ports":
    the answer covers those, ApprovalBroker._apply), a port coming while it is open waits for its answer; at most
    SYN_OPEN_QUESTIONS are open at a time."""

    def __init__(self, network, broker, who, clock=time.monotonic, hints=None):
        self.network, self.broker, self.who, self.clock, self.hints = network, broker, who, clock, hints
        # ASKED {address: (when, destination, ports, retry)}: the open question of an address; GROUPS {destination:
        # ports} of the questions asked (a denial covers them all); REFUSED: what the broker refused outright.
        self.asked, self.groups, self.refused = {}, {}, set()

    def waiting(self):
        """{(address, port): socket info} of the sandbox's TCP sockets in SYN_SENT to a destination outside the
        sandbox (a loopback address is the gate's own, a reset). Not the proxy's own and not tor's: the firewall
        redirects neither (meta skuid), the gate holds none of them - the proxy's socket to a destination allowed
        once or by name waits there for the server's answer, and was asked about as the agent's."""
        found = {}
        mark = SKUID_MARK.fullmatch(str(getattr(self.network, "vpn_mark", None) or ""))
        own = {PROXY_UID, *([int(mark[1])] if mark else [])}
        for candidate in self.who.sockets(protocols=("tcp",), states=(2,)):  # (SYN_SENT: TCP_STATES)
            if candidate["protocol"] != "tcp" or candidate["state"] != "SYN_SENT" or candidate.get("uid") in own:
                continue
            address, port = candidate["remote"]
            ip = ipaddress.ip_address(address)
            if ip.is_loopback or ip.is_unspecified or ip.is_multicast:
                continue
            found.setdefault((address, port), candidate)
        return found

    def denied(self):
        """{(address, port)} the broker denied for the run (or always): the decisions of its connect questions."""
        found = set()
        decided = getattr(self.broker, "decided", None)
        if not decided:
            return found
        with self.broker.lock:
            entries = list(decided.items())
        for key, entry in entries:
            match = DESTINATION.fullmatch(str(key[1])) if isinstance(key, tuple) and len(key) == 2 and \
                key[0] == "connect" else None
            if match and entry.get("decision") == "deny":
                with contextlib.suppress(ValueError):
                    address = str(ipaddress.ip_address(match[1]))
                    for port in self.groups.get(str(key[1])) or [int(match[2])]:
                        found.add((address, port))
        return found

    def still_open(self, address, entry, now, denied):
        """Whether the question ENTRY (asked) of ADDRESS is still open: its broker holds it (or, a broker that does not
        say, it is younger than its timeout and not every port it named was decided); one the broker refused for now
        (RETRY) is filed again after SYN_RETRY seconds."""
        when, destination, ports, retry = entry
        if retry:
            return now - when < SYN_RETRY
        if now - when >= self.broker.timeout + 5:
            return False
        pending = getattr(self.broker, "pending", None)
        if pending is not None:
            with self.broker.lock:
                return ("connect", destination) in pending
        return not all(self.network.allows(address, port) or (address, port) in denied for port in ports)

    def look(self):
        """One look: ask about what waits and nobody decided, hand the firewall what was denied."""
        now = self.clock()
        waiting = self.waiting()
        denied = self.denied()
        by_address = {}
        # (an address open by name - NameRelease: its connections pass by the name they prove - waits in the chain
        # "probe" while the proxy dials it, a moment in SYN_SENT: no question, the proxy judges its name - 2026-12-24)
        by_name = set(getattr(self.network, "by_name", None) or ())
        for (address, port), found in waiting.items():
            if self.broker is not None and not self.network.allows(address, port) and (address, port) not in by_name \
                    and (address, port) not in denied and (address, port) not in self.refused:
                by_address.setdefault(address, {})[port] = found
        self.asked = {address: entry for address, entry in self.asked.items()
                      if address in by_address and self.still_open(address, entry, now, denied)}
        for address in sorted(by_address, key=lambda a: min(by_address[a])):
            if address in self.asked:
                continue  # (its question is open: a port that came meanwhile waits for the answer, then is asked)
            if len(self.asked) >= SYN_OPEN_QUESTIONS:
                break
            ports = sorted(by_address[address])[:SYN_GROUP_PORTS]
            port, found = ports[0], by_address[address][ports[0]]
            destination = f"[{address}]:{port}" if ":" in address else f"{address}:{port}"
            details = {"destination": destination, "address": address, "port": port, "protocol": "tcp",
                       **({"ports": ports} if len(ports) > 1 else {})}
            self.groups.pop(destination, None)
            self.groups[destination] = ports
            while len(self.groups) > SYN_GROUPS_KEPT:
                self.groups.pop(next(iter(self.groups)))
            with contextlib.suppress(Exception):  # (what the process is: asked of /proc, never a reason not to ask)
                details.update({key: found_by[key] for found_by in [self.who.by_remote("tcp", address, port)]
                                for key in ("process", "sandbox") if key in found_by})
            # (the agent chose the name, a forwarded lookup's is any bytes: only a plain host name is named - one
            # with a comma or a space read as two names in the list, one nobody looked up beside one somebody did)
            named = [name for name in self.hints.names(address) if question_name(name) == name] \
                if self.hints is not None else []
            if named:  # (escaped here and where it is shown)
                details["dns_hint"] = {"names": [printable_text(name, 253) for name in named[:SYN_HINT_NAMES]],
                                       "more": max(0, len(named) - SYN_HINT_NAMES)}
            answer = self.broker.ask("connect", details, wait=False)
            if isinstance(answer, dict) and answer.get("decision") == "deny" and answer.get("scope") in ("run", "always"):
                # (refused outright: a "block always" of its first port, which alone it is; or denied before; a deny
                # "once" - too many questions - is a try. The other ports are asked about at the next look.)
                self.refused.add((address, port))
                continue
            refused_now = isinstance(answer, dict) and answer.get("decision") == "deny" and answer.get("scope") == "once"
            self.asked[address] = (now, destination, ports, refused_now)
        wanted = self.refused | self.denied()
        return self.network.set_refused(wanted)

    def run(self, stop, every=SYN_WATCH_EVERY):
        while not stop.wait(every):
            with contextlib.suppress(Exception):  # (a look that fails is made again: the gate holds meanwhile)
                self.look()


def dns_query_fault(query):
    """Why QUERY is not one plain DNS query the stub may answer or forward, or None. The stub checks one name (the
    canaries, the log, the human's question): a query must carry exactly that one - a standard query (QR 0, opcode
    0) with one question of plain labels (no compression pointer, none longer than 63 bytes), no answer or
    authority records, and in the additional section an EDNS OPT record (root name, type 41) at most, the packet
    ending there. Anything else (a second question, a pointer to a name further on, an UPDATE's records) would reach
    the nameserver with a name nobody looked at."""
    if len(query) < 12:
        return "a malformed DNS query: shorter than its header"
    flags, qdcount, ancount, nscount, arcount = struct.unpack("!HHHHH", query[2:12])
    if flags & 0x8000 or (flags >> 11) & 0xF:
        return "a malformed DNS query: not a standard query (a response, or another opcode)"
    if qdcount != 1:
        return f"a DNS query with {qdcount} questions: only one is answered"
    if ancount or nscount or arcount > 1:
        return "a malformed DNS query: records beside its question"
    end, size = 12, 0
    while True:
        if end >= len(query):
            return "a malformed DNS query: its name does not end"
        length = query[end]
        if not length:
            break
        if length > 63:
            return "a malformed DNS query: a compressed name or a label longer than 63 bytes"
        end, size = end + 1 + length, size + 1 + length
        if size > 254:
            return "a malformed DNS query: a name longer than 255 bytes"
    end += 5  # the final zero, type and class
    if end > len(query):
        return "a malformed DNS query: its question is cut off"
    if arcount:
        if query[end:end + 3] != b"\0\0\x29" or end + 11 > len(query):
            return "a malformed DNS query: an additional record other than EDNS"
        end += 11 + struct.unpack("!H", query[end + 9:end + 11])[0]
    if end != len(query):
        return "a malformed DNS query: bytes past its records"
    return None


def dns_query_names(query, limit=16):
    """The names of every question of QUERY (at most LIMIT), each as a nameserver reads it - compression pointers
    followed (dns_wire_name: a name behind one was not looked at before, review 0.2.92 network r1): those of a refused
    query, and of one the mode open forwards as it came, each looked at for a canary token and on the DNS blocklists.
    Reading stops at the first question that cannot be read whole (its labels so far are its name)."""
    names, pos = [], 12
    try:
        count = struct.unpack("!H", query[4:6])[0]
    except struct.error:
        return names
    for _ in range(min(count, limit)):
        labels, pos, whole = dns_wire_name(query, pos)
        if labels or whole:
            names.append(".".join(labels).lower())
        if not whole:
            break
        pos += 4
    return names


def dns_refusal(query, rcode=1):
    """FORMERR (RCODE 1) for QUERY (a header at least), its id and RD bit kept, no sections."""
    flags = 0x8000 | rcode | (struct.unpack("!H", query[2:4])[0] & 0x0100)
    return query[:2] + struct.pack("!HHHHH", flags, 0, 0, 0, 0)


def dns_reply(query):
    # NXDOMAIN for the single question, preserving id, RD bit and question.
    end = 12
    while end < len(query) and query[end]:
        end += 1 + query[end]
    labels, pos = [], 12
    while pos < end:
        labels.append(query[pos + 1:pos + 1 + query[pos]].decode("ascii", "replace"))
        pos += 1 + query[pos]
    flags = 0x8083 | (struct.unpack("!H", query[2:4])[0] & 0x0100)
    return ".".join(labels).lower(), query[:2] + struct.pack("!HHHHH", flags, 1, 0, 0, 0) + query[12:end + 5]


# NAT64 prefixes count as global to Python, yet a local translator turns them into any IPv4 address: the LAN, this
# host. Never public here.
NAT64 = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))


def public_address(ip):
    """IP (an ipaddress object) is a public address a name may open: global, and no NAT64 translation of another."""
    return ip.is_global and not (ip.version == 6 and any(ip in net for net in NAT64))


def dns_address_reply(query, addresses, ttl=30):
    """The answer to the single question of QUERY with ADDRESSES (those of its type: A or AAAA), id, RD bit and
    question kept; no record of the asked type (an AAAA question for a name with IPv4 addresses only) is NOERROR
    without answers, so the client takes the other type instead of giving up. None for other types."""
    end = 12
    while end < len(query) and query[end]:
        end += 1 + query[end]
    if end + 5 > len(query):
        return None
    qtype = struct.unpack("!H", query[end + 1:end + 3])[0]
    if qtype not in (1, 28):
        return None
    family = socket.AF_INET if qtype == 1 else socket.AF_INET6
    records = []
    for address in addresses:
        try:
            packed = socket.inet_pton(family, address)
        except (OSError, ValueError, TypeError):
            continue
        records.append(struct.pack("!HHHIH", 0xC00C, qtype, 1, ttl, len(packed)) + packed)
    flags = 0x8180 | (struct.unpack("!H", query[2:4])[0] & 0x0100)
    return query[:2] + struct.pack("!HHHHH", flags, 1, len(records), 0, 0) + query[12:end + 5] + b"".join(records)


def dns_servfail(reply):
    """REPLY (the stub's NXDOMAIN for a question) as SERVFAIL (RCODE 2): the nameservers `net allow --dns` gave did
    not answer. A resolver reads NXDOMAIN as "this name does not exist" (the agent says so and gives up) and SERVFAIL
    as a failure for now ("Temporary failure in name resolution": a network problem, try again) - which is the truth
    where the sandbox's host cannot reach them (a network that lets no DNS leave but its own resolver's)."""
    return reply[:3] + bytes([(reply[3] & 0xF0) | 2]) + reply[4:] if len(reply) >= 12 else reply


def dns_pinned_reply(query, addresses, refusal):
    """The answer of the stub for a name that exists here (pinned in /etc/hosts, or released as a lookup's answer):
    its ADDRESSES for an A or AAAA question; for any other type (HTTPS 65, SVCB, TXT, CNAME, MX ... a resolver of its
    own such as Chromium's or c-ares asks them) NOERROR without answers, as a server gives for a name that exists
    and has no record of that type - REFUSAL (the stub's NXDOMAIN for the question) would tell it the NAME does not
    exist, and such a resolver then gives the whole lookup up. REFUSAL itself where QUERY is no question the stub can
    read."""
    answer = dns_address_reply(query, addresses)
    if answer is not None:
        return answer
    return refusal[:3] + bytes([0x80]) + refusal[4:] if len(refusal) >= 12 and (refusal[3] & 0xF) == 3 else refusal


DNS_ANSWER_RECORDS = 32  # the answer records of a reply read at most (a reply holds a few; a flood of them is not read)


def dns_answer_addresses(reply):
    """The addresses (A and AAAA records, as text) in the answer section of the DNS REPLY, at most DNS_ANSWER_RECORDS
    records read; [] for a reply that cannot be read - a name that is cut, a count the packet does not hold, a record
    that is no address. Never raises: the stub's lookups go on whatever the nameserver sent."""
    found = []
    try:
        questions, answers = struct.unpack("!HH", reply[4:8])
        pos = 12
        for _ in range(min(questions, 4)):  # the question: its name, type and class
            pos = dns_name_end(reply, pos) + 4
        for _ in range(min(answers, DNS_ANSWER_RECORDS)):
            pos = dns_name_end(reply, pos)
            kind, _, _, length = struct.unpack("!HHIH", reply[pos:pos + 10])
            pos += 10
            data = reply[pos:pos + length]
            pos += length
            if len(data) != length:
                break
            if (kind, length) in ((1, 4), (28, 16)):
                found.append(str(ipaddress.ip_address(data)))
    except (struct.error, ValueError, IndexError):
        pass
    return found


def dns_name_end(packet, pos):
    """The position after the name at POS of a DNS PACKET: its labels up to the zero byte, or a pointer (two bytes,
    never followed - only where the name ends matters). IndexError for a name the packet cuts."""
    while True:
        size = packet[pos]
        if size == 0:
            return pos + 1
        if size & 0xC0 == 0xC0:
            packet[pos + 1]
            return pos + 2
        if size & 0xC0:
            raise ValueError("a label of a kind no name has")
        pos += 1 + size


class DnsHints:
    """What the run's own DNS answered for an address, lately: {address: {name: when}}, for the question of a connection
    to an address nobody decided about (SynWatch: "from this run's DNS: NAME (a hint, not a proof)"). A hint, never
    a proof: the agent chose the name it looked up, and a connection to the address may name any other - the proxy
    judges that name when the connection arrives (name_gate). Bounded as what an untrusted agent can fill must be: a
    name is kept SECONDS, NAMES names to an address, ADDRESSES addresses (the oldest go), a name at most 253
    characters; a lookup never waits for more than the lock of a few dictionary operations."""

    SECONDS = 300.0
    NAMES = 4
    ADDRESSES = 2048

    def __init__(self, clock=time.monotonic, seconds=None):
        self.clock, self.seconds = clock, self.SECONDS if seconds is None else seconds
        self.entries = collections.OrderedDict()
        self.lock = threading.Lock()

    @staticmethod
    def address(value):
        """VALUE as the one text an address has, or None."""
        try:
            return str(ipaddress.ip_address(value)) if isinstance(value, str) else None
        except ValueError:
            return None

    def note(self, name, addresses):
        """The run's DNS answered NAME with ADDRESSES: kept (names that are no text, empty or only controls are not)."""
        if not isinstance(name, str) or not name.strip():
            return
        name = name[:253]
        now = self.clock()
        with self.lock:
            for value in list(addresses or ())[:DNS_ANSWER_RECORDS]:
                address = self.address(value)
                if address is None:
                    continue
                names = self.entries.pop(address, {})
                names.pop(name, None)
                names[name] = now  # (the newest last)
                while len(names) > self.NAMES:
                    names.pop(next(iter(names)))
                self.entries[address] = names
                while len(self.entries) > self.ADDRESSES:
                    self.entries.popitem(last=False)

    def names(self, address):
        """The names answered for ADDRESS within the last SECONDS, the newest first."""
        address = self.address(address)
        now = self.clock()
        with self.lock:
            names = self.entries.get(address, {}) if address else {}
            return [name for name, when in reversed(list(names.items())) if now - when <= self.seconds]


# Host wildcards (--allow-host *.DOMAIN): the suffixes, from the start (config.json "wildcards") and added during the
# run (sandbox-ai net allow, control op "wildcards"). A lookup of a name below one waits for its question, which the
# launcher answers on the host by itself; the answer's addresses go back at once.
WILDCARDS = set()
WILDCARDS_LOCK = threading.Lock()
# Suffixes under which anyone can have a name of their own (a public suffix, a hosting or cloud service): a wildcard
# at or above one would let the agent open any server it rents there, unasked (*.X matches names at every depth
# below X). Three sources. A registry's (the list's ICANN section, a country's two-label domain such as co.uk, a
# top-level domain) are refused always; a shared service's (the PRIVATE section, SHARED_SUFFIXES, the fallback list)
# only without the human's explicit confirmation of that risk (--allow-shared-wildcard, a question on a terminal, the
# app's and the web interface's question; user 2026-11-20: the human decides, warned - SharedWildcardError):
# - the Public Suffix List (ICANN and PRIVATE sections), a pinned copy beside this file (public_suffix_list.dat; the
#   launcher binds it into the sandbox next to /sandbox/runtime.py): *.X is refused when X is a public suffix, or
#   when a public suffix lies below X (*.amazonaws.com covers s3.amazonaws.com, where anyone has a bucket);
# - SHARED_SUFFIXES: hosting, tunnel and request-catcher services (some not in the list at all), refused at or
#   below them: they hand out names at any depth;
# - COUNTRY_SECOND_LEVEL: two-label country domains (co.uk, com.au, ...) by their shape.
# Without the list file (a copy of sandbox-ai that lacks it), FALLBACK_PUBLIC_SUFFIXES stands in for the list:
# private-section entries refused at or below them. A list file that is there but malformed refuses every wildcard.
SHARED_SUFFIXES = frozenset("""
amazonaws.com cloudfront.net elasticbeanstalk.com awsapprunner.com on.aws lambda-url.on.aws
azurewebsites.net azureedge.net azure-api.net azurestaticapps.net cloudapp.net cloudapp.azure.com blob.core.windows.net
trafficmanager.net windows.net appspot.com googleusercontent.com googleapis.com run.app cloudfunctions.net web.app
firebaseapp.com firebaseio.com withgoogle.com github.io githubusercontent.com gitlab.io pages.dev workers.dev
r2.dev netlify.app netlify.com vercel.app now.sh herokuapp.com herokudns.com onrender.com fly.dev
railway.app up.railway.app glitch.me repl.co replit.dev replit.app deno.dev ngrok.io ngrok-free.app ngrok.app
loca.lt trycloudflare.com serveo.net surge.sh readthedocs.io blogspot.com wordpress.com wixsite.com
squarespace.com tumblr.com myshopify.com webflow.io carrd.co neocities.org digitaloceanspaces.com ondigitalocean.app
linodeobjects.com scw.cloud ovh.net duckdns.org no-ip.org ddns.net dyndns.org freedns.org sslip.io nip.io
xip.io traefik.me localtest.me lvh.me
devtunnels.ms b-cdn.net azurefd.net webhook.site pipedream.net interact.sh oast.fun oast.pro oast.live oast.site
oast.online oast.me oastify.com burpcollaborator.net lhr.life localhost.run serveousercontent.com localtunnel.me
pinggy.link bore.pub requestbin.net beeceptor.com canarytokens.com dnslog.cn ceye.io
""".split())
FALLBACK_PUBLIC_SUFFIXES = frozenset("""
github.io githubusercontent.com gitlab.io devtunnels.ms ts.net hf.space azurefd.net b-cdn.net supabase.co csb.app
eu.org vercel.app vercel.dev netlify.app pages.dev workers.dev fly.dev herokuapp.com appspot.com blogspot.com
cloudfront.net azurewebsites.net azurestaticapps.net web.app firebaseapp.com run.app ngrok.io ngrok.app ngrok-free.app
ngrok.dev ngrok-free.dev trycloudflare.com onrender.com glitch.me repl.co readthedocs.io surge.sh myshopify.com
deno.dev r2.dev
""".split())
# Subtrees of a shared service that the service runs itself, where nobody can have a name of their own: a wildcard
# at or below one is let through although it lies below a SHARED_SUFFIXES entry or a public suffix. Each is named
# exactly, with who runs it. actions.githubusercontent.com: GitHub Actions' own hosts (pipelines., results-receiver.,
# vstoken., pkg. ...; user 2026-11-19, `gh run` and artifact downloads).
OPERATED_SUBTREES = frozenset({"actions.githubusercontent.com"})
COUNTRY_SECOND_LEVEL = LazyRegex(r"(?:co|com|net|org|gov|edu|ac|or|ne|go|gob|nic|mil|ltd|plc|sch|info|biz)\.[a-z]{2}")
WILDCARD_SUFFIX = LazyRegex(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}")
PUBLIC_SUFFIX_FILE = Path(__file__).resolve().parent / "public_suffix_list.dat"
PSL_LABEL = LazyRegex(r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?")
PSL_SECTIONS = ("// ===BEGIN ICANN DOMAINS===", "// ===END ICANN DOMAINS===", "// ===BEGIN PRIVATE DOMAINS===",
                "// ===END PRIVATE DOMAINS===")
class PublicSuffixList:
    """The Public Suffix List, parsed strictly: both sections there, whole and in order, a "*" only as a rule's
    first label, a "!" only before a rule, at least 1000 rules; anything else is a ValueError (a list that cannot be
    read refuses every wildcard, never none). Labels outside ASCII are kept in their xn-- form, as DNS has them."""
    _loaded, _lock = {}, threading.Lock()

    def __init__(self, text):
        lines = [line.strip() for line in text.splitlines()]
        marks = [lines.index(mark) if mark in lines else -1 for mark in PSL_SECTIONS]
        if -1 in marks or marks != sorted(marks):
            raise ValueError("not the Public Suffix List: its ICANN and PRIVATE sections are missing or out of order")
        self.rules, self.wildcards, self.exceptions = set(), set(), set()
        # The registries' part (the ICANN section; a rule outside both sections counts as one): refused always.
        icann_rules, icann_wildcards = set(), set()
        for number, line in enumerate(lines, 1):
            if not line or line.startswith("//"):
                continue
            registry = not marks[2] < number - 1 < marks[3]
            rule = line.split()[0].lower()  # a rule ends at the first white space
            exception = rule.startswith("!")
            labels = rule[1:].split(".") if exception else rule.split(".")
            try:
                if any(not label for label in labels):
                    raise ValueError("an empty label")
                wildcard = labels[0] == "*"
                if wildcard and exception:
                    raise ValueError("an exception with a wildcard")
                if any("*" in label for label in labels[1:]) or "*" in labels[0] and not wildcard:
                    raise ValueError('"*" not as the first label')
                labels = [self.label(label) for label in (labels[1:] if wildcard else labels)]
                if not labels:
                    raise ValueError("a bare *")
            except (ValueError, UnicodeError) as exc:
                raise ValueError(f"public suffix list line {number}: {printable_text(line, 100)!r}: {exc}") from None
            (self.exceptions if exception else self.wildcards if wildcard else self.rules).add(".".join(labels))
            if registry and not exception:
                (icann_wildcards if wildcard else icann_rules).add(".".join(labels))
        if len(self.rules) < 1000:
            raise ValueError(f"the public suffix list has only {len(self.rules)} rules: cut short")
        self.above = self.names_above(self.rules, self.wildcards)  # every name a public suffix lies below
        self.icann_rules, self.icann_wildcards = icann_rules, icann_wildcards
        self.icann_above = self.names_above(icann_rules, icann_wildcards)

    @staticmethod
    def names_above(rules, wildcards):
        """Every name one of RULES lies below, and every name one of WILDCARDS (*.P: each LABEL.P is public) lies at or
        below."""
        above = set()
        for name in rules:
            parts = name.split(".")
            above.update(".".join(parts[i:]) for i in range(1, len(parts)))
        for name in wildcards:
            parts = name.split(".")
            above.update(".".join(parts[i:]) for i in range(len(parts)))
        return above

    @staticmethod
    def label(label):
        """A rule's LABEL in the form DNS uses (xn-- for one outside ASCII); ValueError for anything else."""
        if not label.isascii():
            label = "xn--" + label.encode("punycode").decode("ascii")
        if not PSL_LABEL.fullmatch(label):
            raise ValueError(f"not a label: {label!r}")
        return label

    def public(self, name):
        """NAME (lower case, dotted) is a public suffix: listed, or below a *. rule, and no ! exception."""
        parent = name.split(".", 1)[1] if "." in name else ""
        return name not in self.exceptions and (name in self.rules or parent in self.wildcards)

    def refuses(self, suffix):
        """*.SUFFIX would reach names anyone can register: SUFFIX is a public suffix, or one lies below it."""
        return self.public(suffix) or suffix in self.above

    def registry(self, suffix):
        """*.SUFFIX would reach a registry's names (the ICANN section: a country's co.uk, kyoto.jp, a top-level
        domain's): SUFFIX is such a public suffix, or one lies below it. Refused always, confirmed or not."""
        parent = suffix.split(".", 1)[1] if "." in suffix else ""
        own = suffix not in self.exceptions and (suffix in self.icann_rules or parent in self.icann_wildcards)
        return own or suffix in self.icann_above

    @classmethod
    def load(cls, path=None):
        """The list of PATH (default: PUBLIC_SUFFIX_FILE), read once; None when there is no such file
        (FALLBACK_PUBLIC_SUFFIXES stands in); ValueError when it cannot be read or parsed."""
        path = Path(path) if path is not None else PUBLIC_SUFFIX_FILE
        with cls._lock:
            if str(path) not in cls._loaded:
                try:
                    cls._loaded[str(path)] = cls(path.read_text(encoding="utf-8"))
                except FileNotFoundError:
                    cls._loaded[str(path)] = None
                except (OSError, UnicodeError) as exc:
                    cls._loaded[str(path)] = ValueError(f"the public suffix list {path} cannot be read: {exc}")
                except ValueError as exc:
                    cls._loaded[str(path)] = exc
            loaded = cls._loaded[str(path)]
        if isinstance(loaded, ValueError):
            raise ValueError(str(loaded))
        return loaded


class SharedWildcardError(ValueError):
    """A host wildcard below a shared service (WILDCARD; SHARED: the suffix it reaches), refused unless the human
    confirmed that risk (--allow-shared-wildcard, a question on a terminal, the app's or the web interface's)."""

    def __init__(self, message, wildcard, shared):
        super().__init__(message)
        self.wildcard, self.shared = wildcard, shared


def wildcard_reach(value, path=None):
    """(suffix, shared) of the host wildcard VALUE: "example.com" of "*.example.com" (lower case), and the shared
    service it reaches (None: nobody but its owner has names below it). ValueError for what is refused always: no
    wildcard *.DOMAIN.TLD (*.com would open a whole top-level domain), a registry's public suffix at or below it (the
    list's ICANN section, a country's co.uk), and every wildcard while the list cannot be read (PATH: another public
    suffix list, for tests)."""
    if not isinstance(value, str) or not value.startswith("*.") or not WILDCARD_SUFFIX.fullmatch(value[2:].lower()) \
            or "." not in value[2:]:
        raise ValueError(f"not a host wildcard *.DOMAIN.TLD: {printable_text(str(value), 100)!r}")
    suffix = value[2:].lower()
    if any(suffix == s or suffix.endswith("." + s) for s in OPERATED_SUBTREES):
        return suffix, None  # (run by the service itself: OPERATED_SUBTREES)
    registry = suffix if COUNTRY_SECOND_LEVEL.fullmatch(suffix) else None
    try:
        listed = PublicSuffixList.load(path)
    except ValueError as exc:
        raise ValueError(f"not a host wildcard here: {exc}; every wildcard is refused until it is restored") \
            from None
    if listed is not None and listed.registry(suffix):
        registry = suffix
    if registry:
        raise ValueError(f"not a host wildcard here: it reaches {printable_text(registry, 100)}, where anyone can have "
                         "a name of their own (a public suffix of a registry), so the agent could open any server it "
                         "registers there; give the hosts by name instead")
    def nearest(suffixes):  # the most specific one it lies at or below (blob.core.windows.net, not windows.net)
        return max((s for s in suffixes if suffix == s or suffix.endswith("." + s)), key=len, default=None)
    shared = nearest(SHARED_SUFFIXES)
    if not shared and listed is None:
        shared = nearest(FALLBACK_PUBLIC_SUFFIXES)
    elif not shared and listed.refuses(suffix):
        shared = suffix
    return suffix, shared


def shared_wildcard(value, path=None):
    """The shared service (a hosting, cloud or tunnel service's suffix, the list's PRIVATE section) the host wildcard
    VALUE reaches, or None for a wildcard of someone's own domain; ValueError for what is refused always
    (wildcard_reach)."""
    return wildcard_reach(value, path)[1]


def shared_wildcard_risk(value, path=None):
    """The risk of the host wildcard VALUE in words, naming the shared suffix, or None when it is no shared one (or
    is refused always)."""
    try:
        shared = shared_wildcard(value, path)
    except ValueError:
        return None
    if not shared:
        return None
    shown = printable_text(shared, 100)
    return (f"{printable_text(str(value).lower(), 100)} lies below {shown}, a shared service where anyone can rent "
            f"a name: the agent could open any server anyone rents below {shown}, and send data there")


def wildcard_suffix(value, path=None, shared_ok=False):
    """"example.com" of "*.example.com" (lower case); ValueError for anything else: a wildcard needs at least two
    labels below it (*.com would open a whole top-level domain), and none at or above a registry's public suffix
    (wildcard_reach). One at or above a shared service (SHARED_SUFFIXES, the list's PRIVATE section) only with
    SHARED_OK - the human confirmed that risk - else a SharedWildcardError (PATH: another public suffix list, for
    tests)."""
    suffix, shared = wildcard_reach(value, path)
    if shared and not shared_ok:
        shown = printable_text(shared, 100)
        given = printable_text(str(value).lower(), 100)
        raise SharedWildcardError(
            f"not a host wildcard here without your confirmation: it reaches {shown}, where anyone can have a name of "
            f"their own (a hosting or cloud service): the agent could open any server anyone rents below {shown}, and "
            f"send data there; give the hosts by name instead, or accept that risk with --allow-shared-wildcard "
            f"'{given}'", given, shared)
    return suffix


def under_wildcard(name, suffixes):
    """NAME lies below one of SUFFIXES (a subdomain, not the domain itself: *.example.com is not example.com)."""
    name = str(name).lower().rstrip(".")
    return any(name.endswith("." + suffix) for suffix in suffixes)


def change_wildcards(request, forbid=(), mode=None):
    """Control op "wildcards": {"add": [...], "remove": [...], "shared": [...]} of *.DOMAIN; the wildcards now.
    SHARED: the wildcards below a shared service among ADD whose risk the human confirmed (`sandbox-ai net allow
    --allow-shared-wildcard`, or its question); one not named there is refused (SharedWildcardError). The
    administrator's policy and a strict security mode refuse --allow-host here as at the start, and a confirmed shared
    wildcard as --allow-shared-wildcard (a strict mode's record of an older start: as --allow-host). A removal needs
    no confirmation."""
    shared = {str(v).lower() for v in request.get("shared", []) or [] if isinstance(v, str)}
    add = [wildcard_suffix(v, shared_ok=isinstance(v, str) and v.lower() in shared) for v in request.get("add", []) or []]
    remove = [wildcard_suffix(v, shared_ok=True) for v in request.get("remove", []) or []]
    confirmed = [v for v in request.get("add", []) or [] if shared_wildcard(v)]
    refuses = (mode or {}).get("refuses") or []
    if confirmed and "--allow-shared-wildcard" in forbid:
        safeguard_event("policy", f"sandbox-ai net allow --allow-shared-wildcard {confirmed[0]}",
                        "--allow-shared-wildcard is not allowed by the administrator's policy",
                        option="--allow-shared-wildcard")
        raise ValueError("--allow-shared-wildcard is not allowed by the administrator's policy: no wildcard below a "
                         "shared service, confirmed or not")
    if confirmed and ("--allow-shared-wildcard" in refuses or "--allow-host" in refuses):
        safeguard_event("mode", f"sandbox-ai net allow --allow-shared-wildcard {confirmed[0]}",
                        f"--allow-shared-wildcard widens the security mode {(mode or {}).get('name')}",
                        option="--allow-shared-wildcard")
        raise ValueError(f"--allow-shared-wildcard widens the security mode {(mode or {}).get('name')} of this run: "
                         "a wildcard below a shared service stays refused there, confirmed or not")
    if add and ("--allow-host" in forbid or "--allow-host" in refuses):
        raise ValueError("--allow-host is refused for this run (the administrator's policy or its security mode)")
    with WILDCARDS_LOCK:
        WILDCARDS.update(add)
        WILDCARDS.difference_update(remove)
        return sorted(WILDCARDS)


# Names that never exist (RFC 2606, RFC 6761: special-use top-level domains): a lookup of one is refused at once,
# never asked about - allowing it could only find that it does not exist, and the question would wait for nothing (the
# host's side, approvals.RESERVED_NAMES, is the same list). Not example.com, .net or .org: those resolve. A name of
# them the human allowed (--allow-host, net allow: pinned) is answered from the pins as any other.
RESERVED_NAMES = ("example", "invalid", "localhost", "test")
RESERVED_REASON = "a reserved name: it never exists (RFC 2606/6761)"


def reserved_name(name):
    """NAME is one of RESERVED_NAMES or below one (case and a final dot do not count)."""
    name = str(name).lower().rstrip(".")
    return any(name == suffix or name.endswith("." + suffix) for suffix in RESERVED_NAMES)


DNS_WORKERS = 8      # lookups the DNS stub forwards at once
DNS_BACKOFF = 30.0   # seconds a nameserver that did not answer is skipped while another one is there to ask


# The DNS stub's own questions to the nameservers `sandbox-ai net allow --dns` gave: marked, and the firewall's runtime
# chain lets only marked packets through to them (runtime_rules). The agent runs as the sandbox's root, as the
# supervisor does, so no uid tells them apart; a mark does: only a process with CAP_NET_ADMIN sets one, and the agent
# has none. A question the agent sends them itself is dropped - it would pass the stub's log and its canary search.
DNS_STUB_MARK = 0x5a1e
# A lookup of the connection proxy's own (runtime.Attribution: its user's socket) that no pin, wildcard or forwarding
# answers: refused without a question, recorded in dns.jsonl with this reason (dns_logger).
PROXY_LOOKUP_REASON = ("the connection proxy's own lookup (a certificate revocation check, for one): refused without a "
                       "question and never allowed for the agent; its revocation status is unknown")


def dns_upstream(family):
    """A UDP socket for one of the stub's questions to a nameserver, marked DNS_STUB_MARK. Where the mark cannot be
    set (no CAP_NET_ADMIN: a test run, never the supervisor) the socket goes unmarked, and the firewall decides."""
    upstream = socket.socket(family, socket.SOCK_DGRAM)
    with contextlib.suppress(OSError):
        upstream.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_MARK", 36), DNS_STUB_MARK)
    return upstream


def forward_dns(query, servers, timeout=2.0, port=53, failed=None):
    """(answer, server) of the first of SERVERS (UDP PORT) to answer QUERY with the query's id, or None. FAILED
    ({server: when it last did not answer}, kept by the caller): a server that did not answer within DNS_BACKOFF
    seconds is skipped while another one is there; when all did not, they are asked, the longest failed first."""
    if failed is not None:
        now = time.monotonic()
        servers = [s for s in servers if now - failed.get(s, -DNS_BACKOFF) >= DNS_BACKOFF] or \
            sorted(servers, key=lambda s: failed.get(s, 0.0))
    for server in servers:
        family = socket.AF_INET6 if ":" in server else socket.AF_INET
        with contextlib.suppress(OSError):
            with dns_upstream(family) as upstream:
                upstream.settimeout(timeout)
                upstream.connect((server, port))  # answers from anywhere else are not taken
                upstream.send(query)
                answer = upstream.recv(4096)
                if len(answer) >= 12 and answer[:2] == query[:2]:
                    if failed is not None:
                        failed.pop(server, None)
                    return answer, server
        if failed is not None:
            failed[server] = time.monotonic()
    return None


class HostsPins:
    """{name: [addresses]} the sandbox's /etc/hosts (PATH) pins now - the start's names and those pinned during the run
    (`sandbox-ai net allow --allow-host`, an answered lookup) -, read again when it was written anew."""

    def __init__(self, path=Path("/etc/hosts")):
        self.path, self.stamp, self.names, self.digest = Path(path), None, {}, None

    def __call__(self):
        try:
            stamp = written_anew(self.path, self.stamp)
            if stamp is not None:
                text = self.path.read_text()[:1 << 22]
                digest = hashlib.blake2b(text.encode("utf-8", "surrogateescape"), digest_size=16).digest()
                names = {} if digest != self.digest else self.names  # (as it was: not parsed again, perf 092 p2)
                for line in text.splitlines() if names is not self.names else ():
                    fields = line.split("#", 1)[0].split()
                    for name in fields[1:]:
                        with contextlib.suppress(ValueError):
                            names.setdefault(name.lower().rstrip("."), []).append(
                                str(ipaddress.ip_address(fields[0])))
                self.names, self.stamp, self.digest = names, stamp, digest
        except OSError:
            pass
        return self.names


def dns_logger(pinned, port=53, stop=None, broker=None, quiet=(), who=None, canaries=None, forward=None,
               upstream_port=53, wildcards=None, pins=None, pending=None, blocklists=None, hints=None, follow=None,
               opened=None):
    # OPENED (() -> bool): the run is in the security mode open now (Pentest Mode: "everything passes"). A query the
    # stub cannot read as one plain question (dns_query_fault: several questions, an UPDATE or NOTIFY, a TSIG record, a
    # compressed name) is then forwarded as it came to the nameservers DNS was allowed to - logged with its fault, each
    # name it holds looked at for a canary token and a DNS blocklist (telemetry stays off) - instead of FORMERR.
    # FOLLOW (NameFollow): a name that follows its addresses is answered with them too (all open already), and the
    # addresses a forwarded answer gives such a name are opened before the answer goes out.
    # HINTS (DnsHints): told what the stub answers with addresses (a pinned name, one below a wildcard, a forwarded lookup),
    # for the question about a connection to such an address (SynWatch).
    # BLOCKLISTS (DnsBlocklists): a name on a list the human ticked (or below one) gets no address, whatever else
    # would have answered it (a pin, a wildcard, a forwarding): NXDOMAIN, and a record "dns_list" in egress-denied.jsonl.
    # Unpinned names never get an address unless DNS was allowed during the run (FORWARD: the nameservers
    # `sandbox-ai net allow --dns` gave): then the stub asks them, and every name it forwards is logged
    # (dns.jsonl). Otherwise it records the attempt and, with approvals, files a question (the lookup is
    # answered at once: a retry after the approval reaches the name). A name with a canary token is reported and never
    # forwarded - but where the run's canaries=report lets it pass (the pentest presets): then it goes on as any name.
    # WHO (an Attribution) names the process that asked: its UDP socket is still open.
    # PINS (HostsPins): what /etc/hosts pins now. A name pinned there - at the start (PINNED) or during the run - is
    # the sandbox's own: answered with its pinned addresses (A, AAAA; a program with a resolver of its own reaches it
    # as getaddrinfo does), never forwarded, never logged as refused and never asked about.
    # PENDING (() -> names): names released at the start that did not resolve then (config.json "pending_hosts"):
    # a lookup of one is held as one below a wildcard is - the launcher looks it up on the host and pins it.
    # (a query the TCP front relays is its TCP client's: DnsRelayedWho names that process, not the supervisor's socket)
    who = DnsRelayedWho(who) if who is not None else None
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", port))
    if stop is not None:
        sock.settimeout(0.2)
    # Forwarded lookups wait for nameservers (2 s each that does not answer): beside this loop, DNS_WORKERS at
    # once, so a dead nameserver holds neither the other lookups nor the pinned names; FAILED: its back-off.
    failed, workers = {}, threading.BoundedSemaphore(DNS_WORKERS)
    full = set()  # the wildcards past their budget of questions (WILDCARD_QUESTIONS): recorded once each

    def forwarded(query, peer, name, reply, servers):
        try:
            found = who.lookup("udp", peer[0], peer[1]) if who is not None else {}
            if canaries is not None and canaries.lookup(name, found):
                sock.sendto(reply, peer)  # the token stays here
                return
            answered = forward_dns(query, servers, port=upstream_port, failed=failed)
            if answered and hints is not None:
                hints.note(name, dns_answer_addresses(answered[0]))
            if answered and follow is not None:
                follow.learn(name, dns_answer_addresses(answered[0]), "stub")
            # Logged before the answer goes out: once a program has its address, the record of it exists.
            log_event("dns.jsonl", {"host": name, "forwarded": answered[1] if answered else None,
                                    **({} if answered else {"error": "no nameserver answered"}), **found})
            sock.sendto(answered[0] if answered else dns_servfail(reply), peer)
        except (OSError, ValueError, RuntimeError):
            pass
        finally:
            workers.release()

    def forwarded_as_is(query, peer, names, fault, servers, found):
        try:
            answered = forward_dns(query, servers, port=upstream_port, failed=failed)
            log_event("dns.jsonl", {"host": names[0] if names else None, **({"names": names} if len(names) > 1 else {}),
                                    "forwarded": answered[1] if answered else None, "as_is": fault,
                                    **({} if answered else {"error": "no nameserver answered"}), **found})
            sock.sendto(answered[0] if answered else dns_refusal(query, 2), peer)
        except (OSError, ValueError, RuntimeError, struct.error):
            pass
        finally:
            workers.release()

    def held(query, peer, name, reply, found):
        """A name below an allowed wildcard: its question is answered on the host by the launcher (a second or
        so); the addresses go back to the client, which still waits, instead of a refusal it would not retry."""
        try:
            if canaries is not None and canaries.lookup(name, found):  # (only canaries=report lets one come here)
                sock.sendto(reply, peer)
                return
            # "wildcard": the suffix it lies below; such questions have a budget of their own (ApprovalBroker.ask).
            # A released name that did not resolve at the start: its own name, marked "pending".
            released = name in (pending() if pending is not None else ())
            suffix = name if released else next((s for s in sorted(wildcards(), key=len) if under_wildcard(name, {s})),
                                                 True)
            answer = broker.ask("dns", {"name": name, "wildcard": suffix, **({"pending": True} if released else {}),
                                        **found}, wait=True) or {}
            addresses = (answer.get("addresses") or []) if answer.get("decision") == "allow" else []
            if addresses and hints is not None:
                hints.note(name, addresses)
            # Nobody answered in time (NOT_ANSWERED: the host is busy, its watch is not there), or the wildcard's budget
            # of questions is used up (WILDCARD_FULL: subdomain enumeration): a failure, which the resolver reports as
            # one - a refusal (NXDOMAIN) says the name does not exist, and a tool would count a real name as absent.
            failure = answer.get("reason") in (NOT_ANSWERED, WILDCARD_FULL)
            sock.sendto(dns_pinned_reply(query, addresses, reply) if addresses else
                        dns_servfail(reply) if failure else reply, peer)
            if answer.get("reason") == WILDCARD_FULL and suffix not in full:
                full.add(suffix)
                log_event("egress-denied.jsonl", {"host": name, "reason": WILDCARD_FULL_REASON.format(
                    wildcard=suffix, limit=WILDCARD_QUESTIONS), **found})
        except (OSError, ValueError, RuntimeError, struct.error):
            pass
        finally:
            workers.release()
    while stop is None or not stop.is_set():
        try:
            query, peer = sock.recvfrom(4096)
            if len(query) < 12:
                continue  # no header: nothing to answer
            fault = dns_query_fault(query)
            if fault:  # never forwarded, never asked about: refused at once, every name it holds looked at
                found = who.lookup("udp", peer[0], peer[1]) if who is not None else {}
                servers = forward() if forward is not None and opened is not None and opened() else []
                # (forwarded as it came: every question is looked at, not the first 16 alone - DNS_QUESTIONS_READ)
                names = dns_query_names(query, limit=DNS_QUESTIONS_READ if servers else 16)
                held_back = [hit for hit in (canaries.lookup(each, found) for each in names) if hit] \
                    if canaries is not None else []
                listed = [each for each in names if blocklists.find(each)] if blocklists else []
                if servers and not held_back and not listed:
                    # (the mode open: forwarded as it came, the fault in the log; no address of it is followed)
                    if workers.acquire(blocking=False):
                        try:
                            threading.Thread(target=forwarded_as_is, args=(query, peer, names, fault, servers, found),
                                             name="dns-forward", daemon=True).start()
                        except RuntimeError:
                            workers.release()
                    continue  # (DNS_WORKERS wait for nameservers already: the client asks again)
                log_event("egress-denied.jsonl", {**({"host": names[0]} if names else {}),
                                                  **({"names": names} if len(names) > 1 else {}),
                                                  "reason": fault if not listed else blocklists.reason(
                                                      blocklists.find(listed[0])), **found})
                sock.sendto(dns_refusal(query), peer)
                continue
            name, reply = dns_reply(query)
            listed = blocklists.find(name) if blocklists else None
            if listed:  # refused before anything else answers it: the human's lists
                found = who.lookup("udp", peer[0], peer[1]) if who is not None else {}
                if canaries is not None:
                    canaries.lookup(name, found)
                sock.sendto(reply, peer)
                entry = blocklists.hit(listed, name, "dns")
                if dns_hit_due(entry["hits"]):
                    log_event("egress-denied.jsonl", {"host": name, "reason": blocklists.reason(listed),
                                                      "dns_list": entry, **found})
                continue
            held_now = pins() if pins is not None else {}
            if name in held_now:  # pinned at the start or during the run: its addresses, nothing else
                held_now = {name: follow.answer(name, held_now[name])} if follow is not None else held_now
                if hints is not None:
                    hints.note(name, held_now[name])
                sock.sendto(dns_pinned_reply(query, held_now[name], reply), peer)
                continue
            if name not in pinned and broker is not None and wildcards is not None and \
                    re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}",
                                 name) and \
                    (under_wildcard(name, wildcards()) or (pending is not None and name in pending())) \
                    and not (canaries is not None and canaries.holds(name)) \
                    and not reserved_name(name):  # (refused below: the host would look it up by itself)
                if workers.acquire(blocking=False):
                    found = who.lookup("udp", peer[0], peer[1]) if who is not None else {}
                    try:
                        threading.Thread(target=held, args=(query, peer, name, reply, found), name="dns-wildcard",
                                         daemon=True).start()
                        continue
                    except RuntimeError:
                        workers.release()
                sock.sendto(dns_servfail(reply), peer)  # (DNS_WORKERS wait already: a failure for now, not "no name")
                continue
            servers = forward() if forward is not None and name not in pinned else []
            if servers:
                if not workers.acquire(blocking=False):
                    continue  # DNS_WORKERS lookups wait for nameservers already: the client asks again
                try:
                    threading.Thread(target=forwarded, args=(query, peer, name, reply, servers), name="dns-forward",
                                     daemon=True).start()
                except RuntimeError:  # no thread to be had (the sandbox's process limit): the client asks again
                    workers.release()
                continue
            # Who asked, before the answer: once a refusal is out the client closes its socket at once, and the
            # lookup found nothing ("a process not identified" for most refused names).
            found = who.lookup("udp", peer[0], peer[1]) if who is not None and name not in pinned else {}
            sock.sendto(reply, peer)
            if name not in pinned and (found.get("process") or {}).get("own") == "proxy":
                # The connection proxy's own lookup (its user's socket: a certificate revocation check's OCSP, CRL or
                # CA issuer name): never asked about - "Allow always" pinned the name into the AGENT's /etc/hosts -
                # and never a refusal of the agent's (the Blocked list would offer it). Refused at once: the status
                # is unknown, which revocation=soft (the default) lets pass as before; recorded as the proxy's.
                log_event("dns.jsonl", {"host": name, "forwarded": None, "error": PROXY_LOOKUP_REASON, **found})
                continue
            if name not in pinned:
                reserved = reserved_name(name)  # never exists: refused with why, never asked about
                log_event("egress-denied.jsonl", {"host": name, **({"reason": RESERVED_REASON, "reserved": True}
                                                                   if reserved else {"reason": "not in allowed hosts"}),
                                                  **found})
                # A name with a canary token is reported and never asked about: the question would go to the host,
                # which looks the name up (below a wildcard by itself), and the token would leave through its DNS.
                # Looked for first: a token in a reserved name (exfil.r5.test) raises its alarm all the same.
                hit = canaries.lookup(name, found) if canaries is not None else None
                if not hit and not reserved and broker is not None and \
                        re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}",
                                     name) and \
                        not any(name == q or name.endswith("." + q) for q in quiet):
                    broker.ask("dns", {"name": name, **found}, wait=False)
        except (OSError, ValueError, IndexError, struct.error, RuntimeError):
            continue
    sock.close()


FILE_PRUNE_SECONDS = 60.0
FILE_DEPTH = 200  # directories below a watched root followed at most this deep
# Watches the file log takes at most: inotify's limit is the host user's, shared with every program of theirs
# (editors, file managers): half of it, at most 65536, so a run that makes directories without end never uses it up.
FILE_WATCHES = 65536


def watch_budget(proc=Path("/proc")):
    try:
        limit = int((Path(proc) / "sys/fs/inotify/max_user_watches").read_text().strip())
    except (OSError, ValueError):
        return FILE_WATCHES // 8
    return max(1024, min(FILE_WATCHES, limit // 2))
# Workspaces added during the run (sandbox-ai workspace add, through the control socket): watched from then on.
FILE_ROOTS_ADDED = []
FILE_ROOTS_LOCK = threading.Lock()
FILE_LOGGING = threading.Event()
ADDED_WORKSPACE = LazyRegex(r"/workspaces/[^/\0\n\r]{1,255}")


def watch_added_workspace(path):
    """Have the file log watch the workspace PATH (/workspaces/NAME, mounted during the run); True if the run keeps
    a file log. ValueError for anything else: only the human reaches the control socket, still nothing but a
    directory below /workspaces is taken."""
    if not isinstance(path, str) or not ADDED_WORKSPACE.fullmatch(path) or os.path.basename(path) in (".", ".."):
        raise ValueError("watch: a directory /workspaces/NAME")
    if os.path.islink(path) or not os.path.isdir(path):
        raise ValueError(f"watch: {path} is no directory in the sandbox")
    if not FILE_LOGGING.is_set():
        return False
    with FILE_ROOTS_LOCK:
        FILE_ROOTS_ADDED.append(path)
    return True


def live_watches(fd, proc=Path("/proc")):
    """The watch descriptors the kernel still holds on inotify FD (/proc/self/fdinfo), or None if unreadable or FD is
    no inotify instance (then nothing may be pruned)."""
    try:
        if os.readlink(Path(proc) / "self" / "fd" / str(fd)) != "anon_inode:inotify":
            return None
        text = (Path(proc) / "self" / "fdinfo" / str(fd)).read_text()
    except OSError:
        return None
    return {int(match, 16) for match in re.findall(r"^inotify wd:([0-9a-f]+)", text, re.MULTILINE)}


class FileReads:
    """The reads of one window of the file log, summed per folder (FILE_READS "folders"): flush() writes one record per
    folder - {"action": "read", "folder", "reads" (closes unwritten), "files" (different files), "names" (the first
    FILE_READ_NAMES)} - and starts the next window. Bounded: FILE_READ_FOLDERS folders, and FILE_READ_KNOWN names
    of all of them told apart (beyond, a read of a name not told apart counts as another file)."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.started, self.folders, self.other, self.known = clock, clock(), {}, {}, 0

    def add(self, path):
        folder, _, name = path.rpartition("/")
        entry = self.folders.get(folder)
        if entry is None:
            if len(self.folders) >= FILE_READ_FOLDERS:
                top = "/".join(folder.split("/")[:3]) or "/"
                if top not in self.other and len(self.other) >= FILE_READ_OVERFLOW:
                    top = None
                self.other[top] = self.other.get(top, 0) + 1
                return
            entry = self.folders[folder] = {"reads": 0, "names": set(), "more": 0}
        entry["reads"] += 1
        if name not in entry["names"]:
            if self.known < FILE_READ_KNOWN:
                entry["names"].add(name)
                self.known += 1
            else:
                entry["more"] += 1

    def due(self, now=None):
        return (self.clock() if now is None else now) - self.started >= FILE_REPEAT_SECONDS

    def flush(self, write):
        """WRITE(record) for each folder of this window (and the reads beyond FILE_READ_FOLDERS); the next begins.
        More than FILE_READ_RECORDS folders: the deepest are merged into their parents ("folders": how many a record
        sums) until they fit."""
        groups = {folder: {"reads": entry["reads"], "files": len(entry["names"]) + entry["more"],
                           "names": sorted(entry["names"])[:FILE_READ_NAMES], "folders": 1}
                  for folder, entry in self.folders.items()}
        while len(groups) > FILE_READ_RECORDS:
            depth = max(folder.count("/") for folder in groups)
            if depth <= 1:
                break
            for folder in [folder for folder in groups if folder.count("/") == depth]:
                merged, parent = groups.pop(folder), folder.rpartition("/")[0] or "/"
                into = groups.setdefault(parent, {"reads": 0, "files": 0, "names": [], "folders": 0})
                into["reads"] += merged["reads"]
                into["files"] += merged["files"]
                into["folders"] += merged["folders"]
                into["names"] = sorted(into["names"] + [f"{folder[len(parent):].lstrip('/')}/{name}"
                                                        for name in merged["names"]])[:FILE_READ_NAMES]
        for folder, entry in groups.items():
            write({"action": "read", "folder": folder or "/", "reads": entry["reads"], "files": entry["files"],
                   "names": entry["names"], **({"folders": entry["folders"]} if entry["folders"] != 1 else {})})
        for top, count in self.other.items():
            write({"action": "read", **({"folder": top} if top is not None else {}), "reads": count,
                   "note": f"in more than {FILE_READ_FOLDERS} folders"})
        self.started, self.folders, self.other, self.known = self.clock(), {}, {}, 0


def file_logger(roots, stop=None, prune_every=FILE_PRUNE_SECONDS, reads="folders"):
    """files.jsonl: what happens to the files below ROOTS (inotify); READS (FILE_READS): reads summed per folder and
    window (FileReads), each file's read, or none. A directory's watch goes when the directory
    does (IN_IGNORED); when the event queue overflows those events are lost, and since the kernel never reuses a
    watch number their entries would stay for the whole run: test suites that make and remove tens of thousands of
    directories a run grew the supervisor by gigabytes that way until the OOM killer ended the run. So after an
    overflow, and every PRUNE_EVERY seconds, the table is matched with the watches the kernel still holds. When
    the supervisor runs short of memory (MemoryGuard) the file log stops, with a note."""
    libc = ctypes.CDLL(None, use_errno=True)
    fd = libc.inotify_init1(0o2000000)
    if fd < 0:
        log_event("files.jsonl", {"error": "inotify unavailable"})
        return
    mask = sum(INOTIFY_EVENTS) | 0x02000000 | 0x04000000  # DONT_FOLLOW, EXCL_UNLINK
    paths = {}
    exhausted = []
    budget = watch_budget()
    # Through the directory's descriptor (/proc/self/fd/N, a link that must be followed): what is watched is the
    # directory the walk opened, not whatever a path names by now (the agent may swap a directory for a link).
    by_descriptor = (mask & ~0x02000000) | 0x01000000  # without DONT_FOLLOW, with ONLYDIR

    def watch(top):
        if os.path.islink(top):
            return  # Swapped for a symlink: never followed out of the watched tree.
        # fwalk opens each directory without following links and checks it is the one it listed.
        base = top.rstrip("/").count("/")
        for directory, dirs, _, dir_fd in os.fwalk(top, follow_symlinks=False):
            if exhausted:
                return
            if len(paths) >= budget:  # the file log's own share of the user's watches
                exhausted.append(directory)
                log_event("files.jsonl", {"error": f"file log watch budget ({budget}) reached; later directories "
                                                   "unwatched", "path": directory})
                return
            if directory.count("/") - base >= FILE_DEPTH:  # deeper is no project: never a recursion that ends the log
                dirs.clear()
            wd = libc.inotify_add_watch(fd, os.fsencode(f"/proc/self/fd/{dir_fd}"), by_descriptor)
            if wd < 0:
                errno = ctypes.get_errno()
                if errno == 28:  # ENOSPC: the host user's watch limit is shared
                    exhausted.append(directory)
                    log_event("files.jsonl", {"error": "inotify watch limit reached; later directories unwatched",
                                              "path": directory})
                    return
                log_event("files.jsonl", {"error": os.strerror(errno), "path": directory})
                dirs.clear()
                continue
            paths[wd] = directory
    def watch_safely(top):
        try:
            watch(top)
        except (OSError, RecursionError, ValueError) as exc:  # the log goes on with what it has
            log_event("files.jsonl", {"error": f"not all directories watched: {type(exc).__name__}", "path": top})
    for root in roots:
        watch_safely(root)
    FILE_LOGGING.set()
    recent = {}
    reads = reads if reads in FILE_READS else "folders"
    summed = FileReads() if reads == "folders" else None

    def write(record):
        log_event("files.jsonl", record)
    memory_part("file watches", lambda: len(paths))
    memory_part("file recent", lambda: len(recent))
    if summed is not None:
        memory_part("file reads", lambda: len(summed.folders))
    shed = threading.Event()
    memory_shedder("file log", shed.set)
    pruned, overflowed = time.monotonic(), False

    def prune():
        live = live_watches(fd)
        if live is not None:
            for wd in [wd for wd in paths if wd not in live]:
                del paths[wd]
    while True:
        if shed.is_set():
            log_event("files.jsonl", {"error": "file log stopped: sandbox-ai's supervisor ran short of memory; "
                                               "the run goes on without it"})
            paths.clear()
            recent.clear()
            if summed is not None:
                summed.flush(write)
            FILE_LOGGING.clear()  # workspace add must not say "watched" any more
            break
        if summed is not None and summed.due():
            summed.flush(write)
        if overflowed or time.monotonic() - pruned >= prune_every:
            prune()
            pruned, overflowed = time.monotonic(), False
        if FILE_ROOTS_ADDED:
            with FILE_ROOTS_LOCK:
                added, FILE_ROOTS_ADDED[:] = list(FILE_ROOTS_ADDED), []
            for root in added:
                watch_safely(root)
                log_event("files.jsonl", {"action": "watch", "path": root, "note": "workspace added during the run"})
        # After stop, queued events are still drained before returning.
        if stop is not None and not wait_ready([fd], (), 0.2)[0]:
            if stop.is_set():
                if summed is not None:
                    summed.flush(write)
                break
            continue
        data = os.read(fd, 65536)
        pos = 0
        while pos < len(data):
            wd, event, _cookie, size = struct.unpack_from("iIII", data, pos)
            name = data[pos + 16:pos + 16 + size].rstrip(b"\0").decode("utf-8", "replace")
            pos += 16 + size
            if event & 0x4000:
                log_event("files.jsonl", {"error": "event queue overflow; events lost"})
                overflowed = True  # IN_IGNORED of removed directories may be among the lost ones
                continue
            if event & 0x8000:  # IN_IGNORED: the watch is gone (directory removed): forget its path
                paths.pop(wd, None)
                continue
            path = os.path.join(paths.get(wd, "?"), name)
            if event & 0x40000000:  # directory
                if event & (0x100 | 0x80):
                    watch_safely(path)
                if event & 0x18:
                    continue
            action = next((label for bit, label in INOTIFY_EVENTS.items() if event & bit), None)
            if action == "read" and reads != "files":
                if summed is not None:
                    summed.add(path)
                continue
            now = time.monotonic()
            if action and now - recent.get((action, path), -FILE_REPEAT_SECONDS) >= FILE_REPEAT_SECONDS:
                if len(recent) >= FILE_RECENT_LIMIT:  # only the last seconds matter; a long run touches millions of paths
                    recent = {key: seen for key, seen in recent.items() if now - seen < FILE_REPEAT_SECONDS}
                    while len(recent) >= FILE_RECENT_LIMIT:
                        recent.pop(next(iter(recent)))
                recent[(action, path)] = now
                log_event("files.jsonl", {"action": action, "path": path})
    os.close(fd)


# The agent's processes get the kernel's highest oom_score_adj: the OOM killer then always takes one of them while any
# is left (it adds 1000/1000 of the memory limit to their score), never PID 1, the supervisor, whose death ends the run.
OOM_MARGIN = 1000


def oom_first(pid, proc=Path("/proc"), margin=OOM_MARGIN):
    """Raise PID's oom_score_adj MARGIN above the supervisor's, so the kernel's OOM killer picks the agent's
    processes (which inherit it) before PID 1, whose death ends the whole run. Raising needs no privilege;
    lowering the supervisor's own would (CAP_SYS_RESOURCE of the host). The value written, or None."""
    try:
        own = int((proc / "self" / "oom_score_adj").read_text().strip())
        value = max(-1000, min(1000, own + margin))
        (proc / str(int(pid)) / "oom_score_adj").write_text(f"{value}\n")
        return value
    except (OSError, ValueError, TypeError):
        return None  # no /proc, or the process ended: the run goes on as before
