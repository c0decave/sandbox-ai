# Part 2 of 3 of sandbox/vpn.py: not a module. vpn.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of vpn.py.


# --- a start's tunnel, lent to its own MCP servers ----------------------------------------------------------------
#
# A profile that runs in one sandbox at a time (sharing "once") would be the same key twice if a networked MCP server
# of the start brought up a tunnel of its own beside the agent's. Instead the start's VPN container (agent_up) lends
# its tunnel through a Unix socket in lend_socket_dir(RUN) - mounted into it and into its servers' VPN containers only,
# a folder among the private paths no workspace or mount may show (check_paths) - and each such server's VPN container
# borrows it: no tunnel, no key, a kill switch through which nothing leaves but over loopback, and a relay to the
# lender (vpn_runtime.Lender, Borrower). The server's own sandbox, its firewall and its rules stay its own; only its
# way out is the start's tunnel. When the start ends, its VPN container and the lender go: the servers reach nothing,
# their VPN containers end, and the launcher stops them (mcp.stop_lent).
#
# lend_dir(RUN) is the run's own folder, the user's alone: in it the folder of the socket (LEND_SOCKET_DIR: what the
# VPN containers mount - macOS and --podman-url: a Podman volume instead, lend_volume), the run's token
# (LEND_TOKEN_FILE: 256 random bits made for each run, never mounted anywhere; the start's launcher hands it to its
# lender, each server's launcher reads it here and hands it to its borrower - on standard input with the secrets,
# never in the environment, a command line or a log - and the lender serves no request without it), and, where the
# lender could not start for a start that had no such server then, why (LEND_REFUSED_FILE: a server attached to that
# run later is refused with it). The start's launcher holds a lock in the folder while it runs (hold_lend_folder:
# LEND_LOCK_FILE, a lock on a file as the profile's own is - it goes with the launcher's process, however that ends),
# which is how `sandbox-ai gc` tells a folder a killed start left behind from one in use (lend_leftovers).
RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
LEND_SOCKET_DIR = "socket"
LEND_TOKEN_FILE = "token"
LEND_REFUSED_FILE = "not-lent"
LEND_LOCK_FILE = "lock"
LEND_ROOT_LOCK = ".lock"  # in lend_root(): no run's name (RUN_ID)
LEND_VOLUME_PREFIX = "sandbox-ai-lend-"


def lends(profile):
    """Whether a start behind PROFILE lends its tunnel to its own networked MCP servers (instead of each bringing up
    one of its own): a profile that runs once at a time and is a way out for a server (egress_problem: a Tailscale
    profile without an exit node carries only the tailnet)."""
    return isinstance(profile, dict) and profile.get("type") != "tor" and sharing(profile) == "once" and \
        egress_problem(profile) is None


def check_run(run):
    if not isinstance(run, str) or not RUN_ID.fullmatch(run):
        raise ValueError(f"not a run's name: {str(run)[:40]!r}")
    return run


def lend_dir(run):
    """The host folder of the run RUN's lent tunnel (the folder of its socket, its token): below the VPN's private
    state (private_paths)."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return data / "sandbox-ai" / "vpn" / ".lend" / check_run(run)


def lend_socket_dir(run):
    """The folder of the run RUN's lent tunnel that its VPN containers mount (the lender's socket): in lend_dir(RUN),
    beside the token - which no container ever sees as a file."""
    return lend_dir(run) / LEND_SOCKET_DIR


def lend_volume(run):
    """macOS: the Podman volume of the run RUN's lent tunnel (a socket does not cross podman machine's shared
    folders; the start's and its servers' VPN containers all run in the machine's VM)."""
    return f"{LEND_VOLUME_PREFIX}{check_run(run)}"


def lend_mount(run, machine=False, lender=False):
    """The --mount of the run RUN's lent tunnel for a VPN container: the lender's writable, a borrower's read-only
    (it connects to the socket; it cannot replace it)."""
    target = runtime().LEND_DIR
    if machine:
        return ["--mount", f"type=volume,src={lend_volume(run)},dst={target}" + ("" if lender else ",ro")]
    return ["--mount", f"type=bind,src={lend_socket_dir(run)},dst={target}" + ("" if lender else ",ro")]


def lends_by_volume(a):
    """Whether the start A's lent tunnel lies in a Podman volume (lend_volume) instead of a folder of this host: on
    macOS (podman machine's VM) and with a Podman engine elsewhere (--podman-url), where its VPN containers run."""
    return bool(launcher().on_machine(a) or getattr(a, "podman_url", None))


NOT_LENDING = "it has ended, or it began before its tunnel was lent (restart it); the server comes up with a start " \
              "that runs"


def lent_tunnel_problem(run, machine=False):
    """Why the run RUN does not lend its tunnel now, or None while it does: its lender could not start (the start
    went on without it and wrote down why: note_not_lent), or nothing of it is there (no token, no socket: it has
    ended). In a volume (MACHINE) the socket is out of this host's sight: with the token there, the server's VPN
    container finds it, or says that it is not there."""
    try:
        directory = lend_dir(run)
    except ValueError as exc:
        return str(exc)
    try:
        note = read_private(directory / LEND_REFUSED_FILE, 2000).strip()
    except ValueError:
        note = None
    if note is not None:
        return (f"its VPN container could not lend the tunnel when it started ({launcher().printable(note)[:400]}); "
                "restart that start for a server that reaches the network")
    try:
        lend_token(run)
    except ValueError:
        return NOT_LENDING
    if machine:
        return None
    try:
        if stat.S_ISSOCK((lend_socket_dir(run) / runtime().LEND_SOCKET.name).lstat().st_mode):
            return None
    except OSError:
        pass
    return NOT_LENDING


def lent_tunnel_up(run, machine=False):
    """Whether the run RUN lends its tunnel now (lent_tunnel_problem finds nothing)."""
    return lent_tunnel_problem(run, machine) is None


def note_not_lent(run, why):
    """The run RUN goes on without lending its tunnel: WHY, kept in its folder for whoever would borrow it later
    (lent_tunnel_problem)."""
    write_private(lend_dir(run) / LEND_REFUSED_FILE, str(why)[:1000] + "\n")


def new_lend_token(run):
    """The token of the run RUN's lent tunnel, made now: 256 random bits, kept in the run's folder as a file only
    this user reads (0400; made anew, never through a link) - where the launchers of the run's servers read it
    (lend_token). The folder its VPN containers mount lies beside it: no container sees the file."""
    token = secrets.token_hex(32)
    fd = os.open(lend_dir(run) / LEND_TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    try:
        os.write(fd, token.encode())
    finally:
        os.close(fd)
    return token


def lend_token(run):
    """The token of the run RUN's lent tunnel, for the launcher of one of its servers; ValueError when RUN lends no
    tunnel now (no such file), or the file is not this user's own private one or holds no token - never showing what
    it holds."""
    path = lend_dir(run) / LEND_TOKEN_FILE
    try:
        return runtime().lend_token(read_private(path, 256).strip())
    except ValueError as exc:
        why = str(exc) if str(path) in str(exc) else f"{path} holds no token"
        raise ValueError(f"the run {run} does not lend its tunnel now ({why}): {NOT_LENDING}") from None


def lend_root():
    """The folder of the lent tunnels' folders (lend_dir of each run)."""
    return lend_dir("x").parent


@contextlib.contextmanager
def lend_root_lock(make=False):
    """One at a time among the lent tunnels' folders - a start making its own (prepare_lending), gc removing what
    killed starts left (lend_leftovers) - so that a folder gc found left over is never one a start makes anew in that
    moment. Yields whether the folder is there (MAKE: made as needed, a folder of this user alone and never a link;
    else one that is a link counts as not there: nothing is done through it)."""
    above = lend_root()
    if make:
        above.parent.mkdir(parents=True, exist_ok=True)  # (the VPNs' state folder: as it is)
        if above.is_symlink():
            raise ValueError(f"{above} is a link: the folder of the lent tunnels must be a folder of its own; "
                             "remove it")
        private_dir(above)
    try:
        if above.is_symlink():
            raise OSError("a link")
        fd = os.open(above / LEND_ROOT_LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    except OSError as exc:
        if make:
            raise ValueError(f"{above} cannot be locked ({exc.strerror or exc}): the start's tunnel is not lent "
                             "through it") from None
        yield False
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield True
    finally:
        os.close(fd)


def hold_lend_folder(directory):
    """The lock the start's launcher holds in its lent tunnel's folder DIRECTORY while it runs (LEND_LOCK_FILE: it
    goes with the launcher's process, however that ends): its descriptor. `sandbox-ai gc` never removes a folder
    whose lock is held (lend_leftovers)."""
    try:
        fd = os.open(Path(directory) / LEND_LOCK_FILE, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    except OSError as exc:
        raise ValueError(f"{directory} cannot be held ({exc.strerror or exc}): the tunnel is not lent through "
                         "it") from None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        raise ValueError(f"{directory} is in use by another start of this run's name: the tunnel is not lent "
                         "through it") from None
    return fd


def lend_folder_held(directory):
    """Whether a launcher that runs holds the lent tunnel's folder DIRECTORY (hold_lend_folder's lock)."""
    try:
        fd = os.open(Path(directory) / LEND_LOCK_FILE, os.O_RDWR | os.O_NOFOLLOW)
    except OSError:
        return False  # no folder, or none a start holds (its lock is made with it)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    finally:
        os.close(fd)  # (closing drops the lock taken just now)
    return False


def prepare_lending(a, podman, cleanup):
    """The folder of the start A's lent tunnel (macOS: and the volume of its socket), made now, held (hold_lend_folder)
    and gone with the start (CLEANUP), and the run's token (new_lend_token): (the lend_mount for the start's VPN
    container, the token for its lender). What a killed start of this run's name left goes; a folder another start
    holds - one that runs - is never made anew (its lender's socket and its token would go)."""
    run, machine = check_run(a.run_id), lends_by_volume(a)
    with lend_root_lock(make=True):
        if lend_folder_held(lend_dir(run)):
            raise ValueError(f"the run {run} runs already and lends its tunnel ({lend_dir(run)} is held by its "
                             "launcher): not started twice")
        directory = lend_folder(run)
        held = hold_lend_folder(directory)
    cleanup.callback(os.close, held)  # (after the folder went: callbacks run last in, first out)
    cleanup.callback(shutil.rmtree, directory, True)
    if machine:
        def remove_volume():
            with contextlib.suppress(OSError, subprocess.SubprocessError):  # (gc removes what stays behind)
                podman_run([*podman, "volume", "rm", "--force", lend_volume(run)], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cleanup.callback(remove_volume)
    token = new_lend_token(run)
    a.vpn_lends = True
    return ("lender", run, machine), token


def not_lent(a, profile, ready, required, say):
    """The start A's VPN container came up without lending its tunnel (its "ready" says why): with servers that need
    it now (REQUIRED) the start is refused; else it goes on - its own network needs no lender - with a warning, and
    the reason is kept for a server attached to it later (note_not_lent: refused with it)."""
    why = launcher().printable(str((ready.get("tunnel") or {}).get("lend_error") or
                                   "its VPN container did not say why"))[:300]
    if required:
        raise ValueError(f"the tunnel of the VPN {profile['name']} could not be lent to the start's MCP servers "
                         f"({why}): they would reach nothing")
    a.vpn_lends = False
    note_not_lent(a.run_id, why)
    message = (f"the tunnel of {profile['name']} is not lent to MCP servers ({why}). The start goes on - its own "
               "network is not affected - but an MCP server that reaches the network cannot be attached to it while "
               "it runs (sandbox-ai mcp attach NAME START --live, sandbox-ai mcp start NAME --for START): restart "
               "the start for that")
    LOG.warning("vpn", f"run {a.run_id}: {message}")
    say(f"warning: {message}")


def lend_leftovers(alive, volumes=None, remove=True, room=None, stayed=None):
    """What killed starts left of their lent tunnels (`sandbox-ai gc`): the folders in lend_root() - and, with VOLUMES
    (the podman command, where the sockets lie in Podman volumes: macOS), the volumes sandbox-ai-lend-RUN - of runs
    that have ended. Removed unless REMOVE is False; the runs' names. Never one of a live run: not a folder whose
    lock a launcher holds (hold_lend_folder), not one whose run ALIVE(run) says still runs or cannot be judged
    (asked before the lock is taken: it may ask Podman), and a volume is removed without --force, which Podman
    refuses while a container uses it. Only a run's name is ever touched, and never through a link. ROOM
    (statedirs.PodmanRoom): a full disk made room for once, the rest of the volumes not tried; STAYED (a dict) gets
    {"volume NAME": what Podman said} of a volume that stayed (its folder went: the run is still named)."""
    root = lend_root()
    try:
        folders = {entry.name for entry in os.scandir(root) if RUN_ID.fullmatch(entry.name)}
    except OSError:
        folders = set()
    listed = {}
    if volumes is not None:
        try:
            done = podman_run([*volumes, "volume", "ls", "--format", "{{.Name}}"], capture_output=True, text=True,
                              timeout=60, check=False)
            names = done.stdout.split() if done.returncode == 0 else []
        except (OSError, subprocess.SubprocessError):
            names = []
        for name in names:
            run = name[len(LEND_VOLUME_PREFIX):]
            if name.startswith(LEND_VOLUME_PREFIX) and RUN_ID.fullmatch(run):
                listed[run] = name
    ended = sorted(run for run in folders | set(listed) if not alive(run))
    found = []
    with lend_root_lock() as there:
        for run in ended:
            path = root / run
            if there and (path.is_symlink() or path.exists()):
                if path.is_symlink() or not path.is_dir():
                    if remove:  # (what is no folder is never followed: the entry itself goes)
                        with contextlib.suppress(OSError):
                            path.unlink()
                else:
                    try:
                        if os.lstat(path).st_uid != os.getuid():
                            continue
                    except OSError:
                        continue
                    if lend_folder_held(path):
                        continue  # its start runs (none begins meanwhile: this holds the lock above)
                    if remove:
                        shutil.rmtree(path, ignore_errors=True)
            elif run not in listed:
                continue  # gone meanwhile
            if run in listed and remove:
                def call(name=listed[run]):
                    try:
                        done = podman_run([*volumes, "volume", "rm", name], capture_output=True, text=True,
                                          timeout=60, check=False)
                    except (OSError, subprocess.SubprocessError) as exc:
                        return str(exc)[-200:] or "Podman did not answer"
                    return None if done.returncode == 0 else (
                        (done.stderr or "").strip()[-200:] if isinstance(done.stderr, str) else "") or \
                        f"exit status {done.returncode}"
                why = call() if room is None else room.attempt(call)
                if why is not None and stayed is not None:
                    stayed[f"volume {listed[run]}"] = why
            found.append(run)
    if found:
        LOG.info("vpn", f"lent tunnels of ended runs {'removed' if remove else 'found'}: {', '.join(found)}")
    return found


def lend_folder(run):
    """lend_dir(RUN) made anew: a folder of this user alone (0700) with nothing in it but the empty folder of its
    socket (lend_socket_dir, 0700) - what a killed start of this name left goes - and never a link: the lender's
    container mounts the socket's folder writable, and whoever reaches its socket reaches the internet through the
    tunnel, so neither it nor the folders above it are ones that lead elsewhere (a link in its place is removed, not
    followed; the folder above as a link is refused)."""
    directory = lend_dir(run)
    above = directory.parent
    above.parent.mkdir(parents=True, exist_ok=True)  # (the VPNs' state folder: as it is)
    if above.is_symlink():
        raise ValueError(f"{above} is a link: the folder of the lent tunnels must be a folder of its own; remove it")
    private_dir(above)
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        directory.unlink()
    else:
        shutil.rmtree(directory, ignore_errors=True)
    directory.mkdir(mode=0o700, exist_ok=True)
    sockets = directory / LEND_SOCKET_DIR
    sockets.mkdir(mode=0o700, exist_ok=True)
    for place in (above, directory, sockets):
        info = place.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise ValueError(f"{place} is not a folder of yours: the start's tunnel is not lent through it")
    directory.chmod(0o700)
    sockets.chmod(0o700)
    return directory


def lent_agent_rules(dns_open, proxy_uid):
    """Lines for the top of the output chain of a sandbox behind a borrowed tunnel (a command server's or helper's):
    the relay's port takes only what its redirect handed it from the connection proxy (whose connections the proxy
    checked), never the sandbox's programs directly; its resolver only when the start allows DNS (--dns,
    --egress-all-allow) - as with Tor (tor_agent_rules)."""
    rt = runtime()
    rules = [f"ct status dnat ip daddr 127.0.0.1 tcp dport {rt.BORROW_PORT} meta skuid {int(proxy_uid)} accept",
             f"ip daddr 127.0.0.1 tcp dport {rt.BORROW_PORT} drop"]
    if not dns_open:
        rules.append(f"ip daddr {rt.BORROW_DNS} drop")
    return rules


def holder_path(profile):
    return state_dir(profile["name"]) / ".holder"


def held_by(profile):
    """Who holds PROFILE's lock ("the session review-claude, PID 4711"), as its holder wrote it; None if unknown."""
    try:
        data = json.loads(read_private(holder_path(profile), 4096))
        text = f"{str(data['holder'])[:200]}, PID {int(data['pid'])}"
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    return launcher().printable(text)


def profile_holder(profile):
    """Who holds PROFILE now (held_by, else "another sandbox"), or None when nobody does - asked without keeping it."""
    if sharing(profile) == "shared":
        return None
    try:
        fd = os.open(state_dir(profile["name"]) / ".lock", os.O_RDWR | os.O_NOFOLLOW)
    except OSError:
        return None  # never locked
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return held_by(profile) or "another sandbox"
    finally:
        os.close(fd)  # (closing drops the lock taken just now)
    return None


def holder_of(a):
    """What a start A is, for the lock's holder: "the session NAME", else its run."""
    name = getattr(a, "session", None) or getattr(a, "name", None)
    pod = str(getattr(a, "pod_name", None) or "")
    if pod.startswith("agent-mcp-"):  # (mcp.py names a command server's pod so)
        return f"the MCP server {pod[len('agent-mcp-'):]}"
    if getattr(a, "helper_of", None):
        return f"the helper {a.helper_of}"
    if name:
        return f"the session {name}"
    return f"a {getattr(a, 'agent', 'sandbox')} run {getattr(a, 'run_id', None) or ''}".strip()


@contextlib.contextmanager
def profile_lock(profile, holder=None, say=None):
    """One profile in one sandbox at a time where it cannot be in two (sharing: WireGuard - Mullvad too - and a
    persistent Tailscale node, whose key or node state is one): a second start is refused, naming the run that holds
    it (HOLDER, "the session NAME", is written beside the lock). OpenVPN goes on with a warning (SAY); Tor and an
    ephemeral Tailscale profile are each their own."""
    kind = sharing(profile)
    if kind == "shared":
        yield
        return
    directory = private_dir(tailscale_state(profile)).parent if profile["type"] == "tailscale" else \
        private_dir(state_dir(profile["name"]))
    fd = os.open(directory / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    owned = False
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            owned = True
        except BlockingIOError:
            who = held_by(profile)
            where = f"another sandbox ({who})" if who else "another sandbox"
            why, fix = sharing_text(profile)
            if kind == "once":
                LOG.warning("vpn", f"the start is refused: VPN profile {profile['name']} is in use by {where}")
                raise ValueError(f"VPN profile {profile['name']} is in use by {where}; {why} ({fix})") from None
            message = f"VPN profile {profile['name']} (OpenVPN) is in use by {where} as well: {why}; {fix}"
            LOG.warning("vpn", message)
            (say or (lambda text: print(f"sandbox-ai vpn: {text}", file=sys.stderr)))(message)
        if owned:
            with contextlib.suppress(OSError):
                write_private(holder_path(profile), json.dumps({"holder": str(holder or "a sandbox")[:200],
                                                                "pid": os.getpid()}))
        try:
            yield
        finally:
            if owned:
                with contextlib.suppress(OSError):
                    holder_path(profile).unlink()
    finally:
        os.close(fd)


def log_progress(message):
    """What the VPN container says while it comes up, in launcher.log: Tor's bootstrap that stalled and is tried
    again a warning, its 100% (and with which attempt) and the start of each step INFO, its percentages DEBUG."""
    text = runtime().redact(message)[:400]
    if text.startswith("Tor bootstrap "):
        LOG.warning("vpn", text)
    elif text.startswith("tor: bootstrapped 100%") or not text.startswith("tor: "):
        LOG.info("vpn", f"the container says: {text}")
    else:
        LOG.debug("vpn", f"the container says: {text}")


class Tunnel:
    """A running VPN container: the payload goes to its standard input, which stays open as long as the tunnel
    should live; events come back on its standard output."""

    def __init__(self, command, data, say=None):
        self.say = say or (lambda text: print(f"sandbox-ai vpn: {text}", file=sys.stderr))
        self.errors = tempfile.TemporaryFile()
        self.image = TOR_IMAGE if TOR_IMAGE in command else VPN_IMAGE
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors)
        self.buffer = b""
        try:
            self.process.stdin.write(json.dumps(data).encode() + b"\n")
            self.process.stdin.flush()
        except BrokenPipeError:
            pass  # wait_ready reports why it ended

    def next_event(self, deadline):
        while b"\n" not in self.buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError("the VPN did not come up in time")
            if select.select([self.process.stdout], [], [], min(remaining, 1))[0]:
                chunk = os.read(self.process.stdout.fileno(), 65536)
                if not chunk:
                    return None
                self.buffer += chunk
            elif self.process.poll() is not None and not select.select([self.process.stdout], [], [], 0)[0]:
                return None
        line, _, self.buffer = self.buffer.partition(b"\n")
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):  # (RecursionError: nested deeper than Python reads)
            return {"event": "progress", "message": line.decode("utf-8", "replace")[:300]}
        return event if isinstance(event, dict) else {"event": "progress", "message": str(event)[:300]}

    def wait_ready(self, timeout=READY_TIMEOUT):
        deadline = time.monotonic() + timeout
        while True:
            event = self.next_event(deadline)
            if event is None:
                with contextlib.suppress(subprocess.TimeoutExpired):  # (output closed, still alive: close() ends it)
                    self.process.wait(timeout=10)
                self.errors.seek(0)
                tail = runtime().redact(self.errors.read()[-2000:].decode("utf-8", "replace").strip())
                missing = "image not known" in tail or "no such image" in tail.lower()
                hint = f" (build the image: {build_command(self.image)})" if missing else ""
                raise ValueError(f"the VPN container ended before the tunnel was up{hint}: {tail or 'no message'}")
            kind = event.get("event")
            if kind == "ready":
                return event
            if kind == "error":
                raise ValueError(f"the VPN did not come up: {event.get('message')}")
            if kind == "login":
                self.say(f"log the Tailscale node in: {event.get('url')}")
                deadline = max(deadline, time.monotonic() + LOGIN_TIMEOUT)
            elif kind == "progress":
                message = str(event.get("message", ""))
                self.say(message)
                log_progress(message)

    def request(self, op, wait=60, on_event=None, **fields):
        """One request to the serving container (vpn_runtime handle_request), its answer: a dict without "event"
        and "id"; ValueError with its error. Other events on the way go to ON_EVENT. One request at a time, and
        never on a tunnel that follow() reads."""
        self.asked = getattr(self, "asked", 0) + 1
        ident = self.asked
        try:
            self.process.stdin.write(json.dumps({"op": op, "id": ident, **fields}).encode() + b"\n")
            self.process.stdin.flush()
        except (BrokenPipeError, OSError):
            raise ValueError("the VPN container has ended") from None
        deadline = time.monotonic() + wait
        while True:
            try:
                event = self.next_event(deadline)
            except ValueError:
                raise ValueError(f"no answer from the VPN container within {wait:g} s") from None
            if event is None:
                raise ValueError("the VPN container has ended")
            if event.get("event") == "answer" and event.get("id") == ident:
                if event.get("error"):
                    raise ValueError(str(event["error"]))
                return {k: v for k, v in event.items() if k not in ("event", "id")}
            if on_event:
                on_event(event)

    def follow(self, on_event, on_end=None):
        """Report what the container says after it was ready (a tunnel that went down); ON_END once it has ended
        (its output closed: the container is gone)."""
        def read():
            while True:
                try:
                    event = self.next_event(time.monotonic() + 10 ** 9)
                except (OSError, ValueError):
                    event = None
                if event is None:
                    if on_end:
                        on_end()
                    return
                try:
                    on_event(event)
                except Exception as exc:  # noqa: BLE001 - one report not understood: the next ("down") still counts
                    print(f"sandbox-ai: vpn: a report of the VPN container was not understood ({type(exc).__name__}: "
                          f"{str(exc)[:200]})", file=sys.stderr, flush=True)
        threading.Thread(target=read, daemon=True).start()

    def close(self):
        if self.process.poll() is None:
            with contextlib.suppress(OSError):
                self.process.stdin.close()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    self.process.wait(timeout=10)
        self.errors.close()


def in_background(function):
    """FUNCTION started in a thread; the returned getter waits for it (or runs it when no thread ran)."""
    box = {}

    def work():
        try:
            box["value"] = function()
        except Exception as exc:  # noqa: BLE001 - handed to the getter
            box["error"] = exc
    thread = threading.Thread(target=work, daemon=True)
    thread.start()

    def result():
        thread.join(120)
        if not box:
            work()
        if "error" in box:
            raise box["error"]
        return box["value"]
    return result


def report(profile, ready, verdict, say):
    tunnel = ready.get("tunnel") or {}
    endpoints = ", ".join(tunnel.get("endpoints") or []) or "-"
    tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
    say(f"{profile['name']}: {profile['type']} ({tunnel.get('implementation', '?')}, {tunnel.get('interface')}) "
        f"is up; endpoints {endpoints}; " + ("only the tailnet goes through it" if tailnet else "kill switch on"))
    for line in verdict["notes"]:
        say(f"check: {line}")
    for line in verdict["warnings"]:
        say(f"warning: {line}")
    for line in verdict["failures"]:
        say(f"FAILED: {line}")


def log_record(directory, profile, ready, host, verdict, run=None):
    """One line in DIRECTORY/vpn.jsonl (the run's log directory, hidden from the agent): what was checked and
    seen, never a key."""
    if not directory:
        return
    record = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "run": run, **describe(profile),
              "tunnel": ready.get("tunnel"), "inside": ready.get("checks"), "host": host, **verdict}
    path = Path(directory).expanduser() / "vpn.jsonl"
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
    with contextlib.suppress(OSError):
        fd = os.open(path, flags, 0o600)
        with os.fdopen(fd, "a") as stream:
            stream.write(json.dumps(record) + "\n")


def mark_expression(profile):
    rt = runtime()
    if profile["type"] == "tailscale":
        return rt.mark_match(*rt.TAILSCALE_MARK)
    if profile["type"] == "tor":
        return f"meta skuid {int(rt.TOR_UID)}"  # tor cannot mark its sockets; its user is its own
    return rt.mark_match(rt.MARK)


def ready_timeout(profile):
    """How long the launcher waits for the container's "ready": tor's bootstrap on top for Tor, every attempt of it
    at its longest (vpn_runtime.bootstrap_seconds) - the container says first why it gave up."""
    if profile["type"] != "tor":
        return READY_TIMEOUT
    rt = runtime()
    return READY_TIMEOUT + rt.bootstrap_seconds(rt.bootstrap_settings(profile.get("tor")))


def bootstrap_text(profile):
    """Tor's bootstrap settings said: "300 s per attempt (up to 600 s while its percentage still rises), 3 attempts,
    tried again after 90 s without a new percentage"."""
    settings = runtime().bootstrap_settings(profile.get("tor"))
    count = settings["attempts"]
    return (f"{settings['timeout']} s per attempt (up to {2 * settings['timeout']} s while its percentage still "
            f"rises), {count} attempt{'s' if count != 1 else ''}, tried again after {settings['stall']} s without a "
            "new percentage")


TOR_ENV = "SANDBOX_AI_TOR"
TOR_NETWORK_ENV = "SANDBOX_AI_TOR_VIRTUAL_NETWORK"


def tor_environment():
    """The environment of whatever runs behind a Tor profile (the agent and a command server: agent_sandbox's
    agent_environment; an image server's container: mcp.image_command): SANDBOX_AI_TOR=1 and the network tor maps
    .onion names into (the torrc's VirtualAddrNetworkIPv4). A fetcher that refuses private addresses takes exactly
    that network behind Tor - an .onion name resolves there - and can say why it refuses another. Never set without
    Tor."""
    return {TOR_ENV: "1", TOR_NETWORK_ENV: str(runtime().TOR_VIRTUAL_NET)}


def tor_browser_wanted(a):
    """Whether the Tor of the start A opens Tor Browser's SocksPort: every agent's Tor start (not an MCP server's or a
    helper's), whether Tor Browser starts with it (--browser torbrowser) or later, while it runs (sandbox-ai browser
    start NAME torbrowser) - ready without a restart. Nothing reaches the port but Tor Browser's container: the agent's
    firewall lets only its group (TOR_BROWSER_GID) there and nothing of that group elsewhere, no process of the pod has
    that group unless Tor Browser runs (the agent and the proxy cannot take it on, a service is refused it:
    services.check_user), and what answers there is tor's alone (tor_browser_rules). Never where Tor Browser can
    never run (review 2026-11-28): the modes high and paranoid (they refuse it, modes.RULES), a policy that forbids
    --browser or --browser=torbrowser, a Podman service elsewhere (--podman-url) or podman machine (macOS): its view is
    this Linux host's only, and Tor Browser is yours alone."""
    if getattr(a, "mcp_socket_dir", None) or getattr(a, "helper_of", None):
        return False
    if getattr(a, "mode", None) in ("high", "paranoid"):
        return False
    forbid = ((getattr(a, "policy", None) or {}).get("forbid") or []) if isinstance(getattr(a, "policy", None), dict) \
        else []
    if any(str(entry) in ("--browser", "--browser=torbrowser") for entry in forbid):
        return False
    return not getattr(a, "podman_url", None) and sys.platform != "darwin"


def tor_browser_rules():
    """Lines for the top of the agent's output chain with Tor Browser (--browser torbrowser): its SocksPort only for its
    container's group (TOR_BROWSER_GID, which only a process with CAP_SETGID could take on, and the agent, the proxy
    and the services have none), refused to everyone else; and nothing of that group but there - not the internet
    (through the connection proxy), not the pod's own loopback (the agent's servers), not a lookup."""
    rt = runtime()
    port, gid = rt.TOR_BROWSER_SOCKS_PORT, rt.TOR_BROWSER_GID
    reject = "reject with icmpx type admin-prohibited"
    # First: what answers on that port is tor's (TOR_UID). The port is free to bind for anyone in the pod while tor
    # does not hold it (before it listens, once it ended): a server of the agent's there would get Tor Browser's
    # connections and see every site you open. Its answers are reset (a handshake's SYN-ACK has no full socket and
    # matches no user: its first data packet is the one refused).
    # The one exception: the answers of its Remote Agent to the agent (--browser-control agent or both: its WebDriver
    # BiDi on CONTROL_PORT) - the reply direction of a connection someone in the pod opened to it, from that port to
    # the loopback, never a connection Tor Browser opens itself. Without --browser-control nothing listens there.
    return [f"ip saddr 127.0.0.1 tcp sport {port} meta skuid ne {int(rt.TOR_UID)} reject with tcp reset",
            f"ip daddr 127.0.0.1 tcp dport {port} meta skgid {gid} accept",
            f"ip daddr 127.0.0.1 tcp dport {port} {reject}",
            f"ip saddr 127.0.0.1 ip daddr 127.0.0.1 tcp sport {CONTROL_PORT} ct direction reply meta skgid {gid} accept",
            f"meta skgid {gid} {reject}"]


CONTROL_PORT = 9222  # browser.CDP_PORT: the sandbox's browser's control port in the pod


def tor_agent_rules(dns_open, proxy_uid):
    """Lines for the top of the agent's output chain (before loopback is accepted) with a Tor profile: tor's
    TransPort takes only what tor's redirect handed it from the connection proxy (whose connections the proxy
    checked), never the agent directly; tor's DNSPort only when the start allows DNS (--dns, --egress-all-allow)."""
    rt = runtime()
    rules = [f"ct status dnat ip daddr 127.0.0.1 tcp dport {rt.TOR_TRANS_PORT} meta skuid {int(proxy_uid)} accept",
             f"ip daddr 127.0.0.1 tcp dport {rt.TOR_TRANS_PORT} drop"]
    if not dns_open:
        rules.append(f"ip daddr {rt.TOR_DNS} drop")
    return rules


NOTE_FILE = "network.md"  # the run's network note in the session directory: /sandbox/session/network.md
NOTE_PATH = "/sandbox/session/" + NOTE_FILE


def agent_note(a):
    """The run's network note: a few lines every agent sees from its start (its system prompt or managed
    instructions; agent_sandbox.network_note says where) on how THIS run reaches the network through its --vpn
    profile, None without one. sandbox-ai's own text: the profile's name (PROFILE_NAME), checked addresses and
    ports, never a secret. A Tor profile: at most 12 lines with this run's facts (SocksPort, .onion lookups, what
    lies past Tor, the exit check); any other VPN: two lines."""
    profile = getattr(a, "vpn_profile", None)
    if not getattr(a, "vpn", None) or not profile:
        return None
    name, kind = profile["name"], profile["type"]
    if kind != "tor":
        if kind == "tailscale" and not profile["tailscale"].get("exit_node"):
            how = ("only its tailnet goes through the tunnel; everything else follows the sandbox's own rules as "
                   "without a VPN")
        else:
            how = ("everything leaves through its tunnel, a kill switch blocks the rest (IPv6 only if the VPN carries "
                   "it), and lookups go to the VPN's resolvers")
        return (f"## Network of this run (sandbox-ai): the VPN {name} ({kind})\n"
                f"- {how}; the allow-list and approvals apply as always. More: the sandbox-ai skill.\n")
    rt, tor = runtime(), profile["tor"]
    dns_open = bool(getattr(a, "dns", False) or getattr(a, "egress_all_allow", False))
    lines = [f"## Network of this run (sandbox-ai): Tor (profile {name})",
             "- Every TCP connection here goes through Tor by itself - curl, git, pip, npm, your MCP servers, the "
             "session browser: no proxy settings or torsocks needed. The allow-list, approvals and the connection "
             "log still apply first.",
             '- https://check.torproject.org/api/ip answers "IsTor": true; an exit that is no Tor exit '
             + ("ends the run." if getattr(a, "vpn_check", "stop") != "warn"
                else "is reported to the human (--vpn-check warn)."),
             "- Lookups go through Tor too. .onion names resolve (to " + rt.TOR_VIRTUAL_NET + ", Tor's stand-ins: "
             "connect as usual): " + ("every one (--dns)." if dns_open else
                                      "only those on the allow-list (no --dns at the start)."),
             "- No UDP but DNS, no IPv6: no ping, traceroute, NTP or QUIC. Tor accepts a connection before its exit "
             "reaches the target: a closed port or dead host shows as a reset or empty reply. Slower; some sites "
             "refuse or challenge Tor.",
             (f"- Tor's SocksPort: socks5h://127.0.0.1:{rt.TOR_SOCKS_PORT}, only for programs that want SOCKS "
              "(curl --socks5-hostname, torsocks); what goes through it passes "
              "the connection proxy by (no allow-list, approvals or log)." if tor.get("socks") else
              f"- No SocksPort in this run (127.0.0.1:{rt.TOR_SOCKS_PORT} is closed); nothing here needs one.")]
    facts = len(lines)
    bypass = list(getattr(a, "vpn_bypass_tcp", None) or [])
    if bypass:
        lines.append(f"- Past Tor, from the human's own address: only TCP to {', '.join(bypass)} "
                     "(--vpn-bypass-tcp, e.g. their model server).")
    if getattr(a, "vpn_bypass_host_ports", False):
        ports = launcher().host_ports(a)
        if ports:
            lines.append(f"- The host's loopback port{'s' if len(ports) > 1 else ''} "
                         f"{', '.join(map(str, ports))} lie{'' if len(ports) > 1 else 's'} past Tor "
                         "(--vpn-bypass-host-ports).")
    lines.append(f"- Nothing {'else ' if len(lines) > facts else ''}leaves past Tor (kill switch). More: the "
                 "sandbox-ai skill.")
    return "\n".join(lines) + "\n"


def bring_up(profile, command, names, say, action="serve", log_dir=None, run=None, warn_only=False, podman=None,
             bypass=(), mcp=False, lend=False, borrow=None, egress=None, tor_browser=False, dns_lists=None):
    """Start the container, wait for the tunnel, run the checks: (tunnel, ready event, verdict). Raises when a
    check fails, unless WARN_ONLY. PODMAN: the engine's command (a remote one: its own address is the baseline).
    BYPASS: the addresses of the local network a Tor start reaches past Tor (--vpn-bypass-tcp). MCP: the container
    of an MCP image server (its lookups go to the VPN's resolver, vpn_runtime.mcp_dns_rules). LEND ({"token": the
    run's, prepare_lending; "required": the start has servers that need it now}): the start's own container lends its
    tunnel to its MCP servers; BORROW (the run that lends it): a server's container borrows it - no tunnel, no secret
    of the profile but that run's token (lend_token), its checks made through the lent tunnel. The token travels with
    the secrets, on the container's standard input only. EGRESS (with MCP): the server's egress rules, loaded in the
    container (vpn_runtime.load_mcp_egress). TOR_BROWSER: a Tor start with Tor Browser (its SocksPort opened)."""
    data = payload(profile, action, names, bypass, **({"tor_browser": True} if tor_browser else {}),
                   **({"dns_lists": dns_lists} if dns_lists else {}))
    if mcp:
        data["mcp"] = True
        if egress is not None:
            data["mcp_egress"] = {key: egress.get(key) or [] for key in ("hosts", "allow_private", "allow_tcp")}
            data["mcp_egress"]["kind"] = egress["kind"]
    if lend:
        data["lend"] = {"required": bool(lend.get("required"))}
        data["secrets"] = {**data["secrets"], "lend_token": runtime().lend_token(lend.get("token"))}
    if borrow:
        data["borrow"] = {"run": check_run(borrow)}
        data["secrets"] = {"lend_token": lend_token(borrow)}  # (the key stays with the start's own container)
    tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
    baseline = in_background(lambda: {} if tailnet else baseline_of(data["checks"], podman))
    shown = f"the VPN {profile['name']} ({profile['type']}" + (", an MCP server's" if mcp else "") + \
        (f", borrowed from the run {borrow}" if borrow else "") + (f", run {run})" if run else ")")
    LOG.info("vpn", f"{shown}: its container starts ({action}); waiting up to {ready_timeout(profile)} s for its "
                    "tunnel")
    LOG.debug("vpn", f"its container: {LOG.command_line(command)}")
    begun = time.monotonic()
    tunnel = Tunnel(command, data, say)
    try:
        ready = tunnel.wait_ready(timeout=ready_timeout(profile))
        LOG.info("vpn", f"{shown}: its tunnel is up after {time.monotonic() - begun:.1f} s; checking it")
        host = baseline()
        verdict = evaluate(profile, ready.get("tunnel") or {}, ready.get("checks") or {}, host)
        report(profile, ready, verdict, say)
        log_record(log_dir, profile, ready, host, verdict, run)
        # The checks' verdict (which failed and why: the addresses seen inside and on the host) - it was said on the
        # terminal only (a vpn check: on standard output).
        for line in verdict["warnings"]:
            LOG.warning("vpn", f"{shown}: check warning: {line}")
        if verdict["failures"]:
            LOG.log("WARNING" if warn_only else "ERROR", "vpn",
                    f"{shown}: the checks failed" + (" (--vpn-check warn: the start goes on)" if warn_only else
                                                     ", the start is stopped") + ": "
                    + "; ".join(verdict["failures"]))
        else:
            LOG.info("vpn", f"{shown}: the checks passed" + (f" ({'; '.join(verdict['notes'])})"
                                                             if verdict["notes"] else ""))
        if verdict["failures"] and not warn_only:
            raise ValueError(f"VPN {profile['name']}: the checks failed, the start is stopped ("
                             + "; ".join(verdict["failures"]) + "). Start with --vpn-check warn to go on anyway.")
    except BaseException as exc:
        if not (isinstance(exc, ValueError) and str(exc).startswith(f"VPN {profile['name']}: the checks failed")):
            LOG.warning("vpn", f"{shown}: did not come up after {time.monotonic() - begun:.1f} s", exc)
        tunnel.close()
        raise
    return tunnel, ready, verdict


# --- the launcher's hooks -----------------------------------------------------------------------------------------

def private_paths():
    """Where the VPNs' keys and state live: the profiles (OpenVPN configurations hold client keys), Tailscale's node
    state and the secret files."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai"
    return [profiles_dir(), data / "vpn", secret_store().files_dir()]


def check_paths(paths, option, warn=None):
    """Once there are VPN profiles, a host path you give a sandbox (read-only mounts and copies included) that is,
    contains or lies in a place where their keys are: you decide, so it is given, with a warning (WARN, default: the
    launcher's warner) - the agent can read the keys. [warning] of what was said."""
    if not list_profiles():
        return []
    private = {q for p in private_paths() for q in (Path(os.path.normpath(p.expanduser().absolute())),
                                                     p.expanduser().resolve())}
    said = []
    for raw in paths:
        source = Path(os.path.normpath(Path(raw).expanduser().absolute()))
        place = next((place for candidate in {source, source.resolve()} for place in sorted(private)
                      if candidate == place or candidate in place.parents or place in candidate.parents), None)
        if place is not None:
            said.append(f"{option} {raw} shows the sandbox {place}, where the VPN profiles keep their keys: the agent "
                        "can read them and use your VPN accounts from elsewhere (writable, change the profiles every "
                        "VPN start uses); read-only (--ro, a --mount with :ro) lowers this to reading them, a "
                        "directory beside it is safer")
            launcher().warner(warn)(said[-1])
    return said


def exposed_paths(a, l):
    """Every host path whose contents the agent gets: workspaces, mounts (read-only too), kits, copies, files whose
    contents become credentials or settings in its HOME, and a persistent HOME."""
    paths = list(a.workspaces) + [l.parse_mount(m)[0] for m in a.mount] + list(a.kit_dir)
    paths += [value.rsplit(":", 1)[0] for value in a.copy if ":" in value]
    paths += [l.git_token_credential(value, "file")["file"] for value in a.git_token_file]
    paths += [p for p in (a.local_config, a.auth_file, a.import_codex_auth, a.git_credentials, a.state_dir) if p]
    return paths


def validate(a):
    """Every start: no VPN key within the sandbox's reach. --vpn: the backend, the conflicts, the profile and what it
    adds to the options (Tailscale's networks)."""
    l = launcher()
    check_paths(exposed_paths(a, l), "Workspace, --mount, --copy or file option")
    if not getattr(a, "vpn", None):
        if getattr(a, "vpn_bypass_host_ports", False):
            raise ValueError("--vpn-bypass-host-ports goes with --vpn (a Tor profile)")
        if getattr(a, "vpn_bypass_tcp", None):
            raise ValueError("--vpn-bypass-tcp goes with --vpn (a Tor profile)")
        if getattr(a, "vpn_lent_by", None):
            raise ValueError("--vpn-lent-by goes with --vpn (the profile of the start that lends its tunnel)")
        return
    check_name(a.vpn)
    # An LLM endpoint's VPN (llm.apply_vpn) is named with where it came from.
    option = f"--vpn {a.vpn} (from {a.vpn_origin})" if getattr(a, "vpn_origin", None) else "--vpn"
    if a.backend != "podman":
        raise ValueError(f"{option} needs the Podman backend: the tunnel runs in a container of the pod's network "
                         "namespace (Bubblewrap is not supported yet, see TODO.md)")
    if a.offline:
        raise ValueError(f"{option} needs network; it conflicts with --offline")
    if a.nameserver:
        raise ValueError("--nameserver conflicts with --vpn: lookups go to the VPN's resolvers; choose others in the "
                         f"profile: sandbox-ai vpn add {a.vpn} ... --dns IP --force")
    profile = load_profile(a.vpn)
    # The agent must not be able to change a profile (its endpoint, its DNS) or a node's state through a mount.
    l.check_host_source(a, profiles_dir(), "The VPN profiles (XDG_CONFIG_HOME)")
    if profile["type"] == "tailscale" and not profile["tailscale"].get("ephemeral"):
        l.check_host_source(a, tailscale_state(profile), "The VPN's Tailscale state (XDG_DATA_HOME)")
    a.vpn_profile = profile
    a.vpn_mark = mark_expression(profile)
    a.vpn_check_mark = runtime().CHECK_MARK  # the VPN container's checks during the run pass the agent's firewall
    # A start that lends its tunnel to its own MCP servers: those connections carry a mark of their own, which its
    # firewall accepts only after the kill switch's chain (sandbox-ai net cut holds them too).
    a.vpn_lend_mark = runtime().LEND_MARK if lends(profile) and not getattr(a, "mcp_socket_dir", None) and \
        not getattr(a, "vpn_lent_by", None) else None
    if getattr(a, "vpn_lent_by", None):
        validate_lent(a, profile, option, l)
        return
    if profile["type"] == "tor":
        validate_tor(a, profile, option, l)
        return
    if getattr(a, "vpn_bypass_tcp", None):
        raise ValueError(f"--vpn-bypass-tcp goes with a Tor profile; {option} {a.vpn} is a {profile['type']} profile")
    a.vpn_dns = list(profile.get("dns") or ([runtime().QUAD100] if profile["type"] == "tailscale" else []))
    if a.dns or a.egress_all_allow:
        for server in a.vpn_dns:
            if not l.within_ceiling(a, network=server):
                raise ValueError(f"The VPN's resolver {server} lies outside the networks the administrator's policy "
                                 "allows")
    if profile["type"] == "tailscale":
        for network in profile["tailscale"].get("tailnet_allow", []):
            if not l.within_ceiling(a, network=network):
                raise ValueError(f"The tailnet {network} lies outside the networks the administrator's policy allows")
            if network not in a.allow:
                a.allow.append(network)


def validate_lent(a, profile, option, l):
    """--vpn PROFILE --vpn-lent-by RUN (mcp.py gives it to the sandbox of a networked MCP server or helper behind its
    start's tunnel): the tunnel is the run RUN's, borrowed (lends). Only an MCP server's or helper's sandbox borrows;
    its connections reach the relay through the connection proxy (no --no-proxy), its lookups go to the relay's
    resolver on loopback, and its firewall gets the relay's rules (lent_agent_rules)."""
    rt = runtime()
    check_run(a.vpn_lent_by)
    if not getattr(a, "mcp_socket_dir", None):
        raise ValueError("--vpn-lent-by is for the sandbox of an MCP server behind its start's tunnel")
    if not lends(profile):
        raise ValueError(f"{option} {a.vpn}: a {profile['type']} profile of this kind is not lent (each sandbox brings "
                         "up its own)")
    if getattr(a, "no_proxy", False):
        raise ValueError(f"{option} {a.vpn} is the tunnel of the run {a.vpn_lent_by}, lent: its relay takes the "
                         "connections the connection proxy hands it; drop --no-proxy")
    if getattr(a, "vpn_bypass_tcp", None):
        raise ValueError(f"--vpn-bypass-tcp goes with a Tor profile; {option} {a.vpn} is a {profile['type']} profile")
    if rt.BORROW_PORT in set(l.host_ports(a)):
        raise ValueError(f"--allow-host-port {rt.BORROW_PORT}: the relay of the lent tunnel listens there")
    a.vpn_mark = None  # (no tunnel here: nothing of the sandbox carries the tunnel's own mark)
    a.vpn_dns = [rt.BORROW_DNS]  # on loopback, inside the sandbox: no network to hold against the policy
    a.vpn_firewall = lent_agent_rules(bool(a.dns or a.egress_all_allow), l.PROXY_UID)


def validate_tor(a, profile, option, l):
    """A Tor profile: the connection proxy hands the agent's connections to tor (no --no-proxy), tor's ports stay
    its own, lookups go to its DNSPort on loopback, .onion's virtual network is allowed where the policy allows it,
    and the agent's firewall gets tor's rules."""
    rt = runtime()
    if getattr(a, "no_proxy", False):
        raise ValueError(f"{option} {a.vpn} is a Tor profile, which needs the connection proxy: it hands the agent's "
                         "connections to Tor's TransPort; drop --no-proxy")
    if getattr(a, "allow_udp", None):
        raise ValueError(f"--allow-udp: {option} {a.vpn} is a Tor profile, and Tor carries no UDP at all (only TCP "
                         "streams and its own DNS) - a UDP target cannot be reached behind it; drop --allow-udp, or use "
                         "a WireGuard or Tailscale profile")
    ports = {rt.TOR_TRANS_PORT, *([rt.TOR_SOCKS_PORT] if profile["tor"].get("socks") else []),
             *([rt.TOR_BROWSER_SOCKS_PORT] if tor_browser_wanted(a) else [])}
    for port in sorted(ports & set(l.host_ports(a))):
        raise ValueError(f"--allow-host-port {port}: Tor listens there in the sandbox ({option} {a.vpn})")
    check_tor_host_ports(a, option, l.host_ports(a))
    check_tor_bypass(a, l)
    check_tor_llm(a, option, l)
    a.vpn_dns = [rt.TOR_DNS]  # on loopback, inside the sandbox: no network to hold against the policy
    a.vpn_firewall = tor_agent_rules(bool(a.dns or a.egress_all_allow), l.PROXY_UID) + \
        (tor_browser_rules() if tor_browser_wanted(a) else [])
    if l.within_ceiling(a, network=rt.TOR_VIRTUAL_NET) and rt.TOR_VIRTUAL_NET not in a.allow:
        a.allow.append(rt.TOR_VIRTUAL_NET)


def host_ports_past_tor(ports, option, name):
    """Why the host's loopback PORTS may not be reached in a Tor start: they lie past Tor."""
    listed = ", ".join(str(port) for port in ports)
    return (f"{option} {name} is a Tor profile, and the host's port{'s' if len(ports) > 1 else ''} {listed} would be "
            "reached past Tor (--allow-host-port, an --llm server or a Git server on this host's loopback): whatever "
            "listens there reaches the internet from your own address (a proxy, your own Tor or VPN client, a "
            "server that fetches URLs). Drop them, or accept that with --vpn-bypass-host-ports")


def check_tor_host_ports(a, option, ports):
    """A Tor start reaches the host's loopback (pasta's forwards, the supervisor's relays) only with
    --vpn-bypass-host-ports: everything else it reaches goes through Tor."""
    if ports and not getattr(a, "vpn_bypass_host_ports", False):
        raise ValueError(host_ports_past_tor(ports, option, a.vpn))


def bypass_targets(a):
    """The --vpn-bypass-tcp values of A as "ADDRESS:PORT", checked and without repeats."""
    rt, found = runtime(), []
    for value in getattr(a, "vpn_bypass_tcp", None) or []:
        target = "%s:%d" % rt.bypass_target(value)
        if target not in found:
            found.append(target)
    return found


def check_tor_bypass(a, l):
    """--vpn-bypass-tcp: addresses of the local network reached past Tor, each opened as --allow-tcp (the connection
    proxy still checks and logs every connection), within the administrator's policy."""
    a.vpn_bypass_tcp = bypass_targets(a)
    # It opens what --allow-tcp opens: a policy that forbids that forbids this too (the policy's check ran before).
    forbidden = (getattr(a, "policy", None) or {}).get("forbid", [])
    if a.vpn_bypass_tcp and "--allow-tcp" in forbidden:
        raise ValueError("--vpn-bypass-tcp opens TCP ports as --allow-tcp does, which the administrator's policy "
                         "forbids")
    for target in a.vpn_bypass_tcp:
        if f"--allow-tcp={target}" in forbidden:
            raise ValueError(f"--vpn-bypass-tcp {target}: the administrator's policy forbids --allow-tcp={target}")
        address = target.rpartition(":")[0]
        if not l.within_ceiling(a, network=address):
            raise ValueError(f"--vpn-bypass-tcp {target} lies outside the networks the administrator's policy allows")
        if target not in a.allow_tcp:
            a.allow_tcp.append(target)


def check_tor_llm(a, option, l):
    """An --llm server at an address of your local network cannot be reached from a Tor start: Tor's exits refuse
    private addresses, and nothing else leaves the sandbox. Said before the start, not as a failing agent."""
    if not getattr(a, "llm", None):
        return
    llm = l.load_llm_module()
    try:
        found, _ = llm.selection(a)
    except ValueError:
        return  # llm.validate says why
    parsed = found["parsed"]
    if parsed["address"] and not parsed["loopback"] and llm.address_kind(parsed["address"]) == "local":
        target = f"{parsed['address']}:{parsed['port']}"
        if target in (getattr(a, "vpn_bypass_tcp", None) or []):
            return
        try:
            runtime().bypass_target(target)
            past = (f"Reach exactly this server past Tor with --vpn-bypass-tcp {target} (the rest of your network "
                    "stays closed; whatever listens there could reach the internet from your own address), use ")
        except ValueError:  # IPv6 or carrier-grade NAT: not past Tor
            past = "Use "
        raise ValueError(f"--llm {found['name']}: {found['url']} lies in your local network, which a Tor start "
                         f"cannot reach through Tor ({option} {a.vpn}: everything leaves through Tor, and Tor's exits "
                         f"refuse private addresses). {past}a server on this host's loopback with "
                         "--vpn-bypass-host-ports, one on the internet, or start without Tor")


def check_policy(a, policy, where=""):
    """require_vpn: true (every sandbox with network), or a list of the profiles allowed."""
    required = policy.get("require_vpn", False)
    if not required or a.offline:
        return
    if not getattr(a, "vpn", None):
        raise ValueError(f"The administrator's policy requires a VPN{where}: start with --vpn PROFILE "
                         "(see sandbox-ai vpn list)")
    if isinstance(required, list) and a.vpn not in required:
        raise ValueError(f"--vpn {a.vpn} is not among the VPN profiles the administrator's policy allows "
                         f"({', '.join(required)}){where}")
    profile = getattr(a, "vpn_profile", None)  # (set by validate, which may run later: then the profile is read here)
    if profile is None:
        with contextlib.suppress(ValueError):  # (a profile that is not there or damaged: validate says so)
            profile = load_profile(a.vpn)
    if isinstance(profile, dict) and profile.get("type") == "tailscale" and \
            not (profile.get("tailscale") or {}).get("exit_node"):
        raise ValueError(f"--vpn {a.vpn} is a Tailscale profile without an exit node: only the tailnet goes through "
                         "it and every other connection leaves from this host's own address, which is no VPN in the "
                         f"sense of the administrator's policy{where}: use a profile with an exit node")
    if getattr(a, "vpn_check", "stop") != "stop":
        raise ValueError(f"--vpn-check {a.vpn_check}: the administrator's policy requires a VPN, so a failed check "
                         f"stops the start{where}")


def policy_value_ok(value):
    return isinstance(value, bool) or (isinstance(value, list) and bool(value) and all(
        isinstance(name, str) and re.fullmatch(PROFILE_NAME, name) for name in value))


def plan(a):
    """The dry-run plan's "vpn": profile, endpoints, interface, tunnel and checks; no key, no secret's name."""
    if not getattr(a, "vpn", None):
        return None
    profile = a.vpn_profile
    settings = check_settings(profile)
    tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
    if profile["type"] == "tor":
        rt = runtime()
        return {**describe(profile), "image": image(profile),
                "kill_switch": f"only tor's own connections leave (user {rt.TOR_USER}, meta skuid {rt.TOR_UID}), over "
                               "IPv4 TCP" + (" to its bridges" if profile["tor"].get("bridges") else "") +
                               "; every other TCP connection goes to its TransPort, port 53 to its DNSPort; other "
                               "UDP and all IPv6 are dropped" + (
                                   "; past Tor, from your own address, only TCP to " +
                                   ", ".join(a.vpn_bypass_tcp) + " (--vpn-bypass-tcp)"
                                   if getattr(a, "vpn_bypass_tcp", None) else ""),
                **({"tor_browser": f"Tor Browser's own SocksPort 127.0.0.1:{rt.TOR_BROWSER_SOCKS_PORT}, only for "
                                   f"its container (group {rt.TOR_BROWSER_GID}); the agent cannot reach it, and Tor "
                                   "Browser reaches nothing else; past the connection proxy (not inspected)"}
                   if tor_browser_wanted(a) else {}),
                "checks": {"on_failure": a.vpn_check, "ip_echo": settings["urls"],
                           "tor": f"bootstrapped to 100% ({bootstrap_text(profile)}); the address seen outside "
                                  'is a Tor exit ("IsTor": true)',
                           "dns_probe": settings["dns_probe"],
                           "dns_route": f"tor's DNSPort {rt.TOR_DNS}; a lookup sent to {rt.OUTSIDE_RESOLVER} must "
                                        f"reach it too (an .onion name maps into {rt.TOR_VIRTUAL_NET})"}}
    if getattr(a, "vpn_lent_by", None):
        rt = runtime()
        return {**describe(profile), "image": image(profile), "lent_by": a.vpn_lent_by,
                "kill_switch": f"no tunnel of its own: the tunnel of the run {a.vpn_lent_by}, lent; nothing leaves "
                               f"but over loopback - every TCP connection over IPv4 goes to the relay "
                               f"(127.0.0.1:{rt.BORROW_PORT}), port 53 to its resolver {rt.BORROW_DNS}; other UDP and "
                               "all IPv6 are dropped",
                "checks": {"on_failure": a.vpn_check, "ip_echo": settings["urls"],
                           "dns_probe": settings["dns_probe"], "dns_route": "the relay's resolver, through the lent "
                                                                            "tunnel"}}
    lent = {"lends": True} if lends(profile) and not getattr(a, "mcp_socket_dir", None) else {}
    return {**describe(profile), "image": image(profile), **lent,
            "kill_switch": "none: only the tailnet goes through the tunnel" if tailnet else
            "only the tunnel and its own packets to its endpoints leave, IPv4 and IPv6",
            "checks": {"on_failure": a.vpn_check, "ip_echo": [] if tailnet else settings["urls"],
                       "dns_probe": settings["dns_probe"], "dns_route": "each resolver through the tunnel"}}


def agent_up(a, session, home, names, cleanup):
    """The VPN for an agent's pod: create the pod, bring the tunnel up in it, check it, and return the agent's
    pinned names resolved through it. CLEANUP (the launcher's ExitStack) removes the pod and the container."""
    l = launcher()
    profile = a.vpn_profile
    podman = l.podman_command(a)
    say = lambda text: print(f"agent-sandbox: vpn: {l.printable(text)}", file=sys.stderr)  # noqa: E731
    needed = image(profile)
    # A missing Tor or VPN image is built now, as the agent's own image is (build_missing_image: as this user, into
    # the store the start uses; not for a dry run, a remote Podman or SANDBOX_AI_NO_AUTO_BUILD=1).
    if podman_run([*podman, "image", "exists", needed]).returncode != 0 and \
            not l.build_missing_image(a, f"the VPN {profile['name']}", needed):
        kind = "Tor" if needed == TOR_IMAGE else "VPN"
        LOG.warning("vpn", f"the start is refused: the image {needed} of the VPN {profile['name']} is missing")
        raise ValueError(f"The {kind} image {needed} is missing; build it with: {build_command(needed)}")
    lent_by = getattr(a, "vpn_lent_by", None)
    lend, token = None, None
    if lent_by:
        # An MCP server's (or helper's) sandbox behind its start's tunnel: borrowed from that start, which holds the
        # profile - no lock of its own, no second tunnel of the key (vpn_runtime "the start's tunnel, lent").
        lend = ("borrower", check_run(lent_by), lends_by_volume(a))
    else:
        cleanup.enter_context(profile_lock(profile, holder_of(a), say))
        if lends(profile) and not getattr(a, "mcp_socket_dir", None) and getattr(a, "run_id", None):
            # Its own networked MCP servers go through its tunnel: lent to them (and to those attached later).
            lend, token = prepare_lending(a, podman, cleanup)
    import uuid  # here: only a start or a check names a container with it
    a.vpn_pod = a.pod_name or f"agent-{getattr(a, 'run_id', None) or a.agent + '-' + uuid.uuid4().hex[:12]}"
    create = l.pod_commands(a, a.vpn_pod, session, home)[0]
    podman_run(create, check=True,
               stdout=subprocess.DEVNULL)

    def remove_pod():
        with l.signals_deferred():
            podman_run([*podman, "pod", "rm", "--force", "--time", "0", a.vpn_pod],
                       check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cleanup.callback(remove_pod)
    plan = getattr(l, "dns_lists_plan", None)  # (an older launcher object, a test's: no lists)
    lists = plan(a)["settings"] if plan and profile["type"] == "tor" else None
    command = container_command(podman, container_name(a.vpn_pod), profile, pod=a.vpn_pod, lend=lend,
                                dns_lists=l.dns_lists_mount(a) if lists else None)
    lending = bool(lend) and lend[0] == "lender"
    # A lender that cannot start stops the start only when it has servers that borrow the tunnel now (the launcher
    # sets vpn_lend_required): any other start goes on without it (not_lent).
    required = bool(getattr(a, "vpn_lend_required", False))
    tunnel, ready, _ = bring_up(profile, command, names, say, log_dir=a.log_dir, run=getattr(a, "run_id", None),
                                warn_only=a.vpn_check == "warn", podman=podman,
                                bypass=getattr(a, "vpn_bypass_tcp", None) or (),
                                tor_browser=tor_browser_wanted(a), dns_lists=lists,
                                lend={"token": token, "required": required} if lending else None,
                                borrow=lent_by if lend and lend[0] == "borrower" else None)
    LOG.info("vpn", f"{profile['name']} ({profile['type']}) is up for the pod {a.vpn_pod}")
    cleanup.callback(tunnel.close)  # before the pod goes (callbacks run last in, first out)
    if lending and (ready.get("tunnel") or {}).get("lends") is not True:
        not_lent(a, profile, ready, required, say)
    ending = []
    cleanup.callback(ending.append, True)  # (runs before tunnel.close: the run's own end is no lost tunnel)

    def follow(event):
        if event.get("event") == "down":
            say(f"the tunnel went down: {event.get('message')}")
            log_record(a.log_dir, profile, {"tunnel": ready.get("tunnel")}, {}, {"failures": [str(event.get("message"))],
                                                                                 "warnings": [], "notes": [],
                                                                                 "event": "down"},
                       getattr(a, "run_id", None))
        elif event.get("event") == "recheck":
            rechecked(a, profile, ready, event, say, baseline=lambda settings: baseline_of(settings, podman))
        elif event.get("event") == "dns-list":
            dns_list_hit(a, event)

    def ended():
        # The VPN container is gone during the run (killed, out of memory, its runtime failed). Its kill switch is a
        # table of the pod's network namespace, which the pod's infra container holds: it stays, and with nothing
        # behind tor's ports (or the tunnel) every connection of the pod is refused - nothing restarts it, nothing
        # falls back. Said and logged, so that the lost network has its reason.
        if ending:
            return
        message = ("the VPN container ended during the run; its kill switch stays in the pod's network namespace, so "
                   "the sandbox has no network now (nothing leaves past " + ("Tor" if profile["type"] == "tor" else
                                                                            "the VPN") + "); restart the start for a new one")
        say(message)
        log_record(a.log_dir, profile, {"tunnel": ready.get("tunnel")}, {}, {"failures": [message], "warnings": [],
                                                                             "notes": [], "event": "ended"},
                   getattr(a, "run_id", None))
    tunnel.follow(follow, on_end=ended)
    dns = (ready.get("tunnel") or {}).get("dns")
    if dns:
        a.vpn_dns = [str(ipaddress.ip_address(server)) for server in dns]
    hosts = ready.get("hosts") or {}
    unresolved = ready.get("unresolved") if isinstance(ready.get("unresolved"), dict) else {}
    if set(hosts) | set(unresolved) != set(names):
        LOG.warning("vpn", f"the VPN's lookup left out: {', '.join(sorted(set(names) - set(hosts) - set(unresolved)))}")
        raise ValueError("the VPN container returned an incomplete host list")
    # Names that did not resolve through the tunnel: the launcher decides by their kind (unresolved_names).
    a.vpn_unresolved = {name: {"error": str(value.get("error") or "failed"), "text": str(value.get("text") or "")[:300]}
                        for name, value in unresolved.items() if name in names and isinstance(value, dict)}
    return {name: sorted({str(ipaddress.ip_address(addr)) for addr in hosts[name]}) for name in names
            if name in hosts}


def rechecked(a, profile, ready, event, say, baseline=None, stop=None):
    """A check during the run (the container's "recheck" every checks.recheck seconds): judged against this host's
    own addresses as they are now, written to vpn.jsonl. A leak (traffic past the VPN) ends the run unless it was
    started with --vpn-check warn (the kill switch keeps everything else in: a tunnel that stalls is only said)."""
    if event.get("error"):
        say(f"the check during the run did not run: {event['error']}")
        return None
    tunnel = ready.get("tunnel") or {}
    tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
    # Tor: the Tor Project's answer decides (an address that is no Tor exit is a leak), so this host does not ask
    # check.torproject.org from its own address every few minutes beside the sandbox's Tor exit.
    try:
        host = {} if tailnet or profile["type"] == "tor" else (baseline or host_baseline)(check_settings(profile))
    except (OSError, ValueError) as exc:
        LOG.warning("vpn", f"{profile['name']}: the check during the run compares with none of this host's own "
                           "addresses (they could not be asked)", exc)
        host = {}
    verdict = evaluate(profile, tunnel, event.get("checks") or {}, host)
    log_record(getattr(a, "log_dir", None), profile, {"tunnel": tunnel, "checks": event.get("checks")}, host,
               {**verdict, "recheck": True}, getattr(a, "run_id", None))
    for line in verdict["failures"]:
        say(f"check during the run FAILED: {line}")
    if verdict["leaks"] and getattr(a, "vpn_check", None) != "warn":
        say("the run is stopped: traffic leaves past " + ("Tor" if profile["type"] == "tor" else "the VPN")
            + " (start with --vpn-check warn to only be told)")
        (stop or (lambda: os.kill(os.getpid(), signal.SIGTERM)))()
    return verdict


def container_name(pod):
    """The VPN container of the agent's pod POD (agent_up names it so; run.json records it)."""
    return f"{pod}-vpn"


def resolver_for_run(record, run=None):
    """For a run started with --vpn (run.json "vpn_container"): a resolver NAME -> [addresses] that asks the VPN's
    resolvers inside its running container (podman exec), so that a name allowed during the run (sandbox-ai net
    allow, an approved lookup) is not looked up past the VPN; None for any other run."""
    container = record.get("vpn_container") if isinstance(record, dict) else None
    if not isinstance(container, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,250}", container):
        return None
    podman = ["podman", *(["--remote", "--url", record["podman_url"]] if record.get("podman_url") else [])]

    def resolve(name):
        command = [*podman, "exec", "-i", container, "/usr/bin/python3", "-I", "/vpn/vpn_runtime.py", "resolve"]
        try:
            done = (run or subprocess.run)(command, input=json.dumps([name]), capture_output=True, text=True,
                                           timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            raise OSError(f"cannot ask the VPN's resolver: {exc}") from None
        try:
            answer = json.loads((done.stdout or "").strip().splitlines()[-1])
        except (ValueError, IndexError, RecursionError):
            answer = {"error": (done.stderr or "no answer").strip()[-300:]}
        if isinstance(answer, dict) and (answer.get("no_address") is True or str(answer.get("error") or "").startswith(
                "Cannot resolve allowed host ")):
            # NXDOMAIN or no address through the tunnel: definite, as the host's resolver says it (an older
            # container's vpn_runtime.py says it in words only)
            raise socket.gaierror(socket.EAI_NONAME, "no such name or no address through the VPN")
        if not isinstance(answer, dict) or answer.get("error") or not isinstance(answer.get("hosts"), dict):
            raise OSError(f"the VPN's resolver: {answer.get('error') if isinstance(answer, dict) else answer}")
        found = answer["hosts"].get(name) or []
        return sorted({str(ipaddress.ip_address(address)) for address in found})
    return resolve


# --- a tunnel of its own for requests from the host (sandbox-ai llm check|models|status) ------------------------

@contextlib.contextmanager
def channel(name, podman_url=None, say=None):
    """The profile NAME's tunnel in a container of its own (as vpn check), checked, serving requests: yields the
    Tunnel (request("resolve"|"connect"|"http", ...)); taken down at the end. A failed check raises."""
    profile = load_profile(name)
    podman = ["podman", *(["--remote", "--url", podman_url] if podman_url else [])]
    if podman_run([*podman, "image", "exists", image(profile)]).returncode != 0:
        raise ValueError(f"the image {image(profile)} is missing; build it with: {build_command(profile)}")
    say = say or (lambda text: None)
    import uuid  # here: only a start or a check names a container with it
    container = f"sandbox-ai-vpn-req-{uuid.uuid4().hex[:8]}"
    with profile_lock(profile, "a reading of an LLM server through it (sandbox-ai llm)", say):
        command = container_command(podman, container, profile, action="serve", network=launcher().POD_NETWORK)
        settings = dict(check_settings(profile), recheck=0)  # a short use: checked once, at the start
        data = dict(payload(profile, "serve"), checks=settings)
        tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
        baseline = in_background(lambda: {} if tailnet else baseline_of(settings, podman))
        tunnel = Tunnel(command, data, say)
        try:
            ready = tunnel.wait_ready(timeout=ready_timeout(profile))
            verdict = evaluate(profile, ready.get("tunnel") or {}, ready.get("checks") or {}, baseline())
            if verdict["failures"]:
                raise ValueError(f"VPN {profile['name']}: the checks failed (" + "; ".join(verdict["failures"]) + ")")
            yield tunnel
        finally:
            tunnel.close()
