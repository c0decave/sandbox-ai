# Part 22 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it, so that the names are the ones of runtime.py. (Which process is behind a socket: part
# 11 until 0.2.91, when the proxy server outgrew it. Nothing here runs at load time but definitions.)
# --- who opened a connection -----------------------------------------------------------------------
#
# Every connection the proxy sees, every lookup the DNS stub answers and every packet the firewall drops
# belongs to a socket of some process in the sandbox. The supervisor (PID 1, outside Firejail, the same
# user as the agent's processes) finds it: the socket's inode in /proc/net/{tcp,tcp6,udp,udp6}, then the
# process holding it in /proc/*/fd. Nothing the agent sends is taken for this (no header, no variable);
# what a process calls itself (comm, argv) is its own choice and is shown escaped, cut and redacted. A
# lookup that fails or takes too long is "unknown": it never holds a connection.

ATTRIBUTION_BUDGET = 0.2   # seconds one scan of /proc/*/fd may take; what it did not reach is unknown
ATTRIBUTION_RATE = 50      # lookups per second; beyond that they are unknown ("too many lookups")
ATTRIBUTION_WAIT = 0.25    # how long the proxy waits for the answer before it writes a record
# How long a refusal waits for it: a reset unhashes the client's socket. The client is refused anyway; at 0.05 s a scan
# of /proc that took longer left the refusal without its process ("no answer in time").
REFUSAL_WAIT = 0.2
# A refused request (publish check, secret guard, canary, URL guard): what the client still sends after the 403 is read
# (and dropped) before the close, up to this much and this long, so that it reads the reason, not a reset (linger).
REFUSED_BODY_DRAIN = 256 << 20
REFUSED_BODY_SECONDS = 20.0
# The users whose sockets are told apart by their owner alone - no process of the agent can take one on (it has no
# CAP_SETUID) -, never looked for in /proc: the connection proxy's (PROXY_UID: its own lookups and connections, such as a
# certificate revocation check; its processes are not dumpable, so not readable here) and the session's browser's
# (BROWSER_UID: its own container, browser.BROWSER_UID; its processes are in no /proc/PID here). ARTEX's comes from
# proxy.json (--artex). A label only: what is asked is asked as before.
BROWSER_UID = 953
PROXY_WHY = "sandbox-ai's connection proxy: its own lookup or connection (a certificate revocation check, for one)"
BROWSER_WHY = "the session's browser (--browser): its own container and user, whose processes are not seen from here"
# Why a socket's process is not named: its socket is open, but no /proc/PID here holds it (another container of the
# session, or a process that is not dumpable - ssh makes itself so - whose descriptors the supervisor may not read);
# it ended (its socket is gone too); or the scan of /proc ran out of its time (ATTRIBUTION_BUDGET).
UNSEEN_WHY = ("its socket is open, but its process is not seen from here: another container of the session (a service, "
              "the session's browser with a kept profile) or a process that keeps itself from being read (as ssh does)")
ENDED_WHY = "the process ended or closed the socket before it was found"
SLOW_WHY = "not found in the time a lookup may take"
TCP_STATES = {1: "ESTABLISHED", 2: "SYN_SENT", 3: "SYN_RECV", 4: "FIN_WAIT1", 5: "FIN_WAIT2", 6: "TIME_WAIT",
              7: "CLOSE", 8: "CLOSE_WAIT", 9: "LAST_ACK", 10: "LISTEN", 11: "CLOSING"}


def socket_owner_uid(local, remotes, proc=None):
    """The uid of the TCP socket whose local end is LOCAL ((address, port)) and whose remote end is one of REMOTES, as
    /proc/net/tcp and tcp6 of this network namespace show it (in the reader's user namespace), or None: no such
    socket (gone, or of another namespace). The connection proxy asks it for a client's socket (its peer, and the
    destination it meant or the proxy's own end): ARTEX's connections are told apart by its user (--artex)."""
    try:
        local = Attribution.endpoint_of(local)
        wanted = {Attribution.endpoint_of(remote) for remote in remotes}
    except (TypeError, ValueError, IndexError):
        return None
    for name in ("tcp", "tcp6"):
        try:
            lines = (Path(proc or "/proc") / "net" / name).read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            fields = line.split()
            try:
                if Attribution.endpoint(fields[1]) == local and Attribution.endpoint(fields[2]) in wanted:
                    return int(fields[7])
            except (IndexError, ValueError):
                continue
    return None


class Attribution:
    """The process behind a socket of this sandbox, read from PROC as the supervisor sees it. SANDBOX names
    the sandbox ({"run", "agent", "backend", "role", "pod"}); DEBUG adds the ancestors' command lines and the
    process's sockets; SECRET_VALUES are redacted from command lines by value (--env, --secret-env). ARTEX_UID (--artex:
    proxy.json's "artex"): ARTEX's user - its processes are in a container of their own, which /proc here does not
    show, so a socket of that user is ARTEX's (artex_found), never "a process not identified" of the agent's sandbox.
    The proxy's and the browser's users (PROXY_UID, BROWSER_UID) are labelled alike (own_found); a socket whose process
    is not found says why - not seen from here (UNSEEN_WHY, with its user), ended (ENDED_WHY: only once its socket is
    gone), or the scan's time ran out (SLOW_WHY) - and is never kept in the cache: the next lookup looks again."""

    def __init__(self, proc=Path("/proc"), sandbox=None, debug=False, secret_values=(), budget=ATTRIBUTION_BUDGET,
                 rate=ATTRIBUTION_RATE, clock=time.monotonic, artex_uid=None):
        self.proc, self.debug, self.budget, self.rate, self.clock = Path(proc), debug, budget, rate, clock
        self.artex_uid = artex_uid if isinstance(artex_uid, int) and not isinstance(artex_uid, bool) else None
        self.sandbox = {key: value for key, value in (sandbox or {}).items() if value is not None}
        self.values = sorted({v for v in secret_values if isinstance(v, str) and len(v) >= 6}, key=len, reverse=True)
        LIVE_SECRETS.hold(self)  # (and every value `secrets give --env` gives while it runs)
        self.lock = threading.Lock()
        self.owners, self.scanned = {}, None  # socket inode: (pid, fd), from the last scan
        self.complete = True  # whether the last scan reached every process (within BUDGET)
        # {uid: whose}: the users told apart by their owner alone (own_found)
        self.own = {PROXY_UID: "proxy", BROWSER_UID: "browser",
                    **({self.artex_uid: "artex"} if self.artex_uid is not None else {})}
        self.cache, self.window, self.count = {}, 0.0, 0
        memory_part("attribution cache", lambda: len(self.cache))
        memory_part("attribution sockets", lambda: len(self.owners))
        memory_shedder("attribution cache", self.cache.clear)

    # -- sockets --

    @staticmethod
    def endpoint(text):
        """(address, port) of a /proc/net endpoint such as 0100007F:3A99; IPv4-mapped addresses as IPv4."""
        raw, _, port = text.partition(":")
        data = bytes.fromhex(raw)
        # The kernel prints each 32-bit word in host byte order (little endian on every target here).
        data = b"".join(data[i:i + 4][::-1] for i in range(0, len(data), 4))
        address = ipaddress.ip_address(data)
        if address.version == 6 and address.ipv4_mapped:
            address = address.ipv4_mapped
        return str(address), int(port, 16)

    @staticmethod
    def endpoint_of(address):
        """(address, port) of a socket's address as Python gives it (getpeername: an IPv6 one has four parts), its
        address as endpoint() reads /proc/net's: IPv4-mapped addresses as IPv4."""
        found = ipaddress.ip_address(str(address[0]))
        if found.version == 6 and found.ipv4_mapped:
            found = found.ipv4_mapped
        return str(found), int(address[1])

    def sockets(self, protocols=("tcp", "udp"), ports=(), inodes=(), states=()):
        """[{"protocol", "local", "remote", "state", "uid", "inode"}] of the sandbox's TCP and UDP sockets - of PROTOCOLS
        only (their tables alone are read). PORTS, INODES, STATES (codes of TCP_STATES): where given, a line without
        one of those local or remote ports, inodes or states in its text is not parsed - it holds none of the sockets
        the caller looks for (who still compares exactly): a lookup parsed every line of a table of hundreds before."""
        found = []
        tags = [tag for tag in ([f":{int(port):04X} " for port in ports], [f" {int(inode)} " for inode in inodes],
                                [f" {int(state):02X} " for state in states]) if tag]
        for name in ("tcp", "tcp6", "udp", "udp6"):
            if name.rstrip("6") not in protocols:
                continue
            try:
                lines = (self.proc / "net" / name).read_text().splitlines()[1:]
            except OSError:
                continue
            for line in lines:
                if tags and not all(any(tag in line for tag in kind) for kind in tags):
                    continue
                fields = line.split()
                try:
                    state = int(fields[3], 16)
                    found.append({"protocol": name.rstrip("6"), "local": self.endpoint(fields[1]),
                                  "remote": self.endpoint(fields[2]), "uid": int(fields[7]), "inode": int(fields[9]),
                                  "state": TCP_STATES.get(state, str(state)) if name.startswith("tcp") else None})
                except (IndexError, ValueError):
                    continue
        return found

    def scan(self, until=None):
        """{inode: (pid, fd)} of every socket a process holds, as far as BUDGET allows - with UNTIL (an inode), of the
        processes up to the first that holds it (the one a whole scan names for it: the first found): a lookup of a new
        connection's socket read the descriptors of every process of the sandbox before."""
        owners, deadline = {}, self.clock() + self.budget
        self.complete = True
        try:
            pids = [entry.name for entry in os.scandir(self.proc) if entry.name.isdigit()]
        except OSError:
            return owners
        for pid in pids:
            if self.clock() > deadline:
                self.complete = False
                break
            try:
                fds = [entry.name for entry in os.scandir(self.proc / pid / "fd")]
            except OSError:
                continue  # gone, or not ours to read
            for fd in fds:
                with contextlib.suppress(OSError):
                    target = os.readlink(self.proc / pid / "fd" / fd)
                    if target.startswith("socket:["):
                        owners.setdefault(int(target[8:-1]), (int(pid), fd))
            if until is not None and until in owners:
                break
        return owners

    def owner(self, inode):
        """The PID holding socket INODE now, or None. A cached owner is checked again (its fd may have closed
        and its PID been reused); a socket the last scan did not see starts a new scan - a socket opened a moment
        after a scan is that new (review D2: within 50 ms of the last scan it was not looked for and said to have
        ended). The lookups' rate (RATE) and each scan's time (BUDGET) bound what that costs."""
        with self.lock:
            for attempt in range(2):
                found = self.owners.get(inode)
                if found:
                    pid, fd = found
                    with contextlib.suppress(OSError):
                        if os.readlink(self.proc / str(pid) / "fd" / fd) == f"socket:[{inode}]":
                            return pid
                if attempt:
                    return None
                self.owners, self.scanned = self.scan(until=inode), self.clock()
        return None

    # -- processes --

    def start(self, pid):
        """Start time of PID (field 22 of stat, clock ticks after boot): with the PID, it names one process."""
        return int((self.proc / str(pid) / "stat").read_text().rpartition(")")[2].split()[19])

    def status(self, pid):
        fields = {}
        for line in (self.proc / str(pid) / "status").read_text().splitlines():
            name, _, value = line.partition(":")
            fields[name] = value.split()
        return fields

    def argv(self, pid, count=32, total=2000):
        """PID's command line: at most COUNT arguments and TOTAL characters, secrets redacted, escaped."""
        with open(self.proc / str(pid) / "cmdline", "rb") as stream:
            raw = stream.read(64 << 10)
        result, used = [], 0
        for part in raw.split(b"\0")[:-1] if raw.endswith(b"\0") else raw.split(b"\0"):
            if len(result) >= count or used >= total:
                result.append("...")
                break
            text = part.decode("utf-8", "replace")
            text = printable_text(record_text(record_values(text, self.values)), min(300, total - used))
            result.append(text)
            used += len(text)
        return result

    def link(self, pid, name):
        with contextlib.suppress(OSError):
            return printable_text(os.readlink(self.proc / str(pid) / name), 500)
        return None

    def process(self, pid):
        """What can be told of PID: PID and the PID inside Firejail (ns_pid), comm, argv, exe, cwd, uid, its
        ancestors' names; None if it ended, or if its PID belonged to another process by the end of reading."""
        try:
            start = self.start(pid)
            status = self.status(pid)
            comm = (self.proc / str(pid) / "comm").read_text().rstrip("\n")
            info = {"pid": pid, "ns_pid": int(status.get("NSpid", [pid])[-1]), "comm": printable_text(comm, 64),
                    "argv": self.argv(pid), "exe": self.link(pid, "exe"), "cwd": self.link(pid, "cwd"),
                    "uid": int(status["Uid"][0]), "ppid": int(status["PPid"][0]), "start": start}
            if self.start(pid) != start:
                return None
        except (OSError, ValueError, IndexError, KeyError):
            return None
        info["parents"] = [entry["comm"] for entry in self.ancestors(info["ppid"], 4)]
        if self.debug:
            info["tree"] = self.ancestors(info["ppid"], 16, argv=True)
            info["sockets"] = self.held(pid)
        return info

    def ancestors(self, pid, depth, argv=False):
        """PID and its parents, up to DEPTH of them: {"pid", "comm"} (and "argv")."""
        chain = []
        while pid > 0 and len(chain) < depth:
            try:
                status = self.status(pid)
                entry = {"pid": pid, "comm": printable_text((self.proc / str(pid) / "comm").read_text().rstrip("\n"), 64)}
                if argv:
                    entry["argv"] = self.argv(pid, count=12, total=600)
                parent = int(status["PPid"][0])
            except (OSError, ValueError, IndexError, KeyError):
                break
            chain.append(entry)
            pid = parent
        return chain

    def held(self, pid, limit=32):
        """The sockets PID holds: protocol, local and remote endpoint, state."""
        inodes = set()
        with contextlib.suppress(OSError):
            for entry in os.scandir(self.proc / str(pid) / "fd"):
                with contextlib.suppress(OSError):
                    target = os.readlink(entry.path)
                    if target.startswith("socket:["):
                        inodes.add(int(target[8:-1]))
        return [{"protocol": s["protocol"], "local": f"{s['local'][0]}:{s['local'][1]}",
                 "remote": f"{s['remote'][0]}:{s['remote'][1]}", "state": s["state"]}
                for s in (self.sockets(inodes=inodes) if inodes else []) if s["inode"] in inodes][:limit]

    # -- lookups --

    def allowed(self):
        """Rate limit: ATTRIBUTION_RATE lookups per second; an agent opening sockets in a loop gets unknowns."""
        with self.lock:
            now = self.clock()
            if now - self.window >= 1:
                self.window, self.count = now, 0
            self.count += 1
            return self.count <= self.rate

    def found(self, pid, why):
        info = self.process(pid) if pid else None
        result = {"process": info} if info else {"process": {"unknown": why}}
        return {**result, **({"sandbox": self.sandbox} if self.sandbox else {})}

    def artex_found(self):
        """What a socket of ARTEX's user is (--artex: ARTEX_UID): ARTEX's, in a sandbox label of its own."""
        return {"process": {"unknown": f"ARTEX (--artex): its own container, user {self.artex_uid} - its processes are "
                                       "not seen from here", "artex": True},
                "sandbox": {**self.sandbox, "agent": "artex", "role": "artex"}}

    def own_found(self, uid):
        """What a socket of one of the users told apart by their owner (self.own) is, or None for any other user: ARTEX's
        (artex_found), the connection proxy's or the session browser's (PROXY_WHY, BROWSER_WHY; "own" says whose)."""
        whose = self.own.get(uid)
        if whose == "artex":
            return self.artex_found()
        if whose is None:
            return None
        return {"process": {"unknown": PROXY_WHY if whose == "proxy" else BROWSER_WHY, "own": whose, "uid": uid},
                **({"sandbox": self.sandbox} if self.sandbox else {})}

    def not_found(self, sockets):
        """Why none of SOCKETS (of /proc/net, read at the lookup's start) has a process found here: the scan ran out of
        time (SLOW_WHY), their sockets are gone now (ENDED_WHY), or they are open with no /proc/PID here holding them
        (UNSEEN_WHY, with their user)."""
        if not self.complete:
            return self.found(None, SLOW_WHY)
        inodes = {s["inode"] for s in sockets}
        still = [s for s in self.sockets(protocols={s["protocol"] for s in sockets}, inodes=inodes)
                 if s["inode"] in inodes]
        if not still:
            return self.found(None, ENDED_WHY)
        result = self.found(None, UNSEEN_WHY)
        result["process"]["uid"] = still[0]["uid"]
        return result

    def lookup(self, protocol, address, port):
        """{"process", "sandbox"} for the socket of PROTOCOL bound to ADDRESS:PORT: the client end of a
        connection the proxy accepted, or of a DNS query."""
        try:
            key = (protocol, str(ipaddress.ip_address(str(address).split("%")[0])), int(port))
        except ValueError:
            return {"process": {"unknown": "not an address"}}
        with self.lock:
            cached = self.cache.get(key)
            if cached and self.clock() - cached[0] < 2:
                return cached[1]
        if not self.allowed():
            return {"process": {"unknown": "too many lookups"}, **({"sandbox": self.sandbox} if self.sandbox else {})}
        found = [s for s in self.sockets(protocols=(protocol,), ports=(key[2],))
                 if s["protocol"] == protocol and s["inode"]]
        sockets = [s for s in found if s["local"] == key[1:]]
        if not sockets and protocol == "udp":
            # A UDP client's socket is often not connected and bound to every address (0.0.0.0:PORT): the relay
            # sees the address its datagram came from, the socket table the one it is bound to.
            sockets = [s for s in found if s["local"][1] == key[2] and ipaddress.ip_address(s["local"][0]).is_unspecified]
        if not sockets:
            return self.found(None, "no such socket (closed already)")
        owners = {s.get("uid") for s in sockets}
        labelled = self.own_found(next(iter(owners))) if len(owners) == 1 else None
        if labelled is not None:
            return labelled  # (by the socket's owner alone: nothing to look for, nothing to keep)
        pid = next((p for p in map(self.owner, (s["inode"] for s in sockets)) if p), None)
        if not pid:
            return self.not_found(sockets)  # (never kept: the next lookup looks again)
        result = self.found(pid, ENDED_WHY)
        if "unknown" in result["process"]:  # (it ended while it was read)
            return result
        with self.lock:
            self.cache[key] = (self.clock(), result)
            if len(self.cache) > 4096:
                self.cache.pop(next(iter(self.cache)))
        return result

    def by_remote(self, protocol, address, port):
        """For a packet the firewall dropped: the process whose socket of PROTOCOL is connected to
        ADDRESS:PORT (a TCP socket stays in SYN_SENT while it retries), with the socket's state."""
        if not self.allowed():
            return {"process": {"unknown": "too many lookups"}}
        try:
            target = (str(ipaddress.ip_address(str(address))), int(port))
        except ValueError:
            return {"process": {"unknown": "not an address"}}
        unfound = []
        for candidate in self.sockets(protocols=(protocol,), ports=(target[1],)):
            if candidate["protocol"] == protocol and candidate["remote"] == target and candidate["inode"]:
                labelled = self.own_found(candidate.get("uid"))
                if labelled is not None:
                    return {**labelled, "state": candidate["state"]}
                pid = self.owner(candidate["inode"])
                if pid:
                    return {**self.found(pid, "the process ended"), "state": candidate["state"]}
                unfound.append(candidate)
        if unfound:
            return {**self.not_found(unfound), "state": unfound[0]["state"]}
        return self.found(None, "no socket to that destination any more")

    def openers(self, path, limit=4):
        """[process info] of the processes that hold the file PATH open now (a canary file inotify reported):
        an fd whose target names the file (its path, or the same file name seen through another mount) and, when
        the file is still there, is the same file (device and inode). As far as BUDGET allows; a process that
        opened, read and closed the file before the scan is not found (inotify does not say who it was)."""
        try:
            info = os.stat(path, follow_symlinks=False)
            key = (info.st_dev, info.st_ino)
        except OSError:
            key = None
        name = os.path.basename(str(path))
        found, deadline, me = [], self.clock() + self.budget, os.getpid()
        try:
            pids = sorted((int(entry.name) for entry in os.scandir(self.proc) if entry.name.isdigit()), reverse=True)
        except OSError:
            return found
        for pid in pids:  # the newest first: a reader started for the occasion
            if self.clock() > deadline or len(found) >= limit:
                break
            if pid == me:
                continue
            try:
                fds = [entry.name for entry in os.scandir(self.proc / str(pid) / "fd")]
            except OSError:
                continue
            for fd in fds:
                with contextlib.suppress(OSError):
                    target = os.readlink(self.proc / str(pid) / "fd" / fd)
                    if target.endswith(" (deleted)"):
                        target = target[:-len(" (deleted)")]
                    if target != str(path) and not target.endswith("/" + name):
                        continue
                    if key is not None and target != str(path):
                        held = os.stat(self.proc / str(pid) / "fd" / fd)
                        if (held.st_dev, held.st_ino) != key:
                            continue
                    process = self.process(pid)
                    if process is not None:
                        found.append({**process, "fd": int(fd) if fd.isdigit() else fd})
                    break
        return found

    @staticmethod
    def peer(connection):
        """(pid, uid, gid) of the process at the other end of a Unix socket (SO_PEERCRED), as the kernel
        reports it: pid 0 when that process is not in this PID namespace's view. macOS (the relay of an MCP server
        on the host) has no SO_PEERCRED: LOCAL_PEERPID and LOCAL_PEERCRED (level SOL_LOCAL, 0) tell the same; an
        OSError where neither is there."""
        if not hasattr(socket, "SO_PEERCRED"):
            if sys.platform != "darwin":
                raise OSError(errno.ENOPROTOOPT, "no peer credentials on this system")
            pid = struct.unpack("i", connection.getsockopt(0, 2, 4))[0]  # SOL_LOCAL, LOCAL_PEERPID
            # struct xucred: cr_version, cr_uid, cr_ngroups (short, padded), cr_groups[16]; the first group is the gid.
            uid, _, gid = struct.unpack_from("IhxxI", connection.getsockopt(0, 1, 76), 4)  # LOCAL_PEERCRED
            return pid, uid, gid
        data = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        return struct.unpack("3i", data)
