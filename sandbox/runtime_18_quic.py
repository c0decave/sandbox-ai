# HTTP/3 (QUIC) through the connection proxy (0.2.84).
#
# Stage 1 (standard library, every backend, also without the gateway's parts): the firewall rejects UDP to port 443
# that the run does not allow with an ICMP port unreachable (QUIC_REJECT, launcher firewall_rules), so that a program
# that tries HTTP/3 first falls back to HTTPS over TCP at once, where the proxy sees it and the approvals work; the
# attempt is recorded as any refused packet (egress-denied.jsonl, named "quic": denied_note).
#
# Stage 2 (the parts of sandbox/quic.lock mounted read-only at QUIC_EXTRAS, a Podman run): UDP/443 goes to the proxy's
# QUIC_PORT (QuicListener), whose datagrams go to the gateway (sandbox/quic_gateway.py, a process of its own, started on
# first use: QuicGateway). The gateway puts the ClientHello together and the proxy runs a TCP connection's gates on it
# (quic_admit) without ever asking: what would be asked about or refused is dropped ("quic-refused") and the program
# uses TCP. Each admitted request stream comes back as HTTP/1.1 over a socket pair and goes through exchange()
# (handle_h3), so every HTTP rule, package gate, push and publish check, credential, spend and record applies as over
# TCP. QuicGateway.datagram is the one entry point for datagrams: the UDP relay calls it as QuicListener does.
#
# The gateway's code (aioquic, pylsqpack, OpenSSL: C parsers of what the agent sends) runs as a user of its own,
# QUIC_UID, never the proxy's (review 0.2.84 H2: as the proxy's user a memory bug there could write /run/sandbox-proxy/
# allow.json, clear the taint, read the injected keys and logins, signal the proxy). The proxy gives up changing users
# before the first QUIC connection (drop_to_proxy_user), so it starts a spawner while it still may (quic_spawner,
# proxy_main): the spawner becomes QUIC_UID for good and starts each gateway the proxy asks for, handed the gateway's
# channel as a descriptor (QuicSpawner). Both are processes of their own (python3 -I -S), not dumpable, no_new_privs,
# confined by Landlock (read-only the Python and the parts, nothing writable, no signal or abstract socket outside
# their domain), under a seccomp filter of their own (quic_filter: no socket() at all, socketpair of AF_UNIX only), and
# the firewall drops every packet of QUIC_UID. Nothing under /run/sandbox-proxy is theirs to read (0700, the proxy's).
# Where the user cannot be changed (no root: the tests), QuicGateway starts the gateway itself with the same filter
# and Landlock.

QUIC_PORT = 15002                                   # the proxy's UDP port for redirected QUIC (stage 2)
QUIC_REJECT = "udp dport 443 reject with icmpx type port-unreachable"  # stage 1: the output chain's end
QUIC_EXTRAS = Path("/sandbox/quic")                 # the gateway's third-party parts (quic_extras.py, read-only)
QUIC_GATEWAY_FILE = "quic_gateway.py"               # beside runtime.py (/sandbox/quic_gateway.py)
QUIC_RESTARTS = (3, 600)                            # the gateway is started at most 3 times in 10 minutes
QUIC_FLOW_IDLE = 120.0                              # s: a flow of the listener nobody spoke on is forgotten
QUIC_REFUSED = (30.0, 4096)                         # a refused flow's datagrams are swallowed 30 s; at most 4096 kept
QUIC_UID = 952                                      # the gateway's own user and group (no network: the firewall)


def denied_note(protocol, port):
    """What egress-denied.jsonl adds to a refused packet's record: {"quic": True} for UDP to port 443 (HTTP/3 the
    program falls back from), else {}."""
    try:
        return {"quic": True} if protocol == "udp" and int(port) == 443 else {}
    except (TypeError, ValueError):
        return {}


def quic_module():
    """sandbox/quic_gateway.py (beside this file), its standard library part: quic_initial, the channel's format."""
    return sibling_module("sandbox_ai_quic_gateway", QUIC_GATEWAY_FILE)


def quic_filter(machine=None):
    """The gateway's own system call filter (hex), which holds by itself whatever the proxy's is (SANDBOX_AI_SYSCALL_
    FILTER=off switches that one off; review 0.2.84 M1): what the sandbox's filter and the container's refuse (io_uring
    above all: its IORING_OP_SOCKET makes a socket no filter of socket() sees), no new namespace, a call the table does
    not know answered "no such call", and no socket() at all - only socketpair() of AF_UNIX: it reaches nothing but the
    proxy. "" where this machine has no table of its calls: then the gateway is not started (quic_serve; it refuses to
    run without a filter itself)."""
    policy = seccomp_policy("sandbox")
    refuse = {**policy["refuse"], **{name: "EPERM" for name in SECCOMP_CONTAINER}, "unshare": "EPERM",
              "socket": "EAFNOSUPPORT"}
    policy = {**policy, "profile": "quic-gateway", "refuse": refuse, "families": ["unix"], "netlink": None,
              "unknown": True}
    try:
        return seccomp_program(policy, machine).hex()
    except ValueError:
        return ""


def quic_ready(extras=QUIC_EXTRAS):
    """The gateway's parts are there (fetched whole: quic_extras.COMPLETE) and this Python can load them (cp311)."""
    return (Path(extras) / ".complete").is_file() and sys.version_info[:2] == (3, 11)


class QuicSpawner:
    """The proxy's end of the spawner (quic_gateway.py spawn; quic_spawner starts it): spawn(fd) starts a gateway as
    QUIC_UID on the channel FD and is its pid, kill(pid) ends one (the proxy, another user, may not signal it). ERROR:
    why there is none (then HTTP/3 stays off: quic_serve)."""

    def __init__(self, process=None, channel=None, error=None, info=None):
        self.process, self.channel, self.error, self.info = process, channel, error, info or {}
        self.lock = threading.Lock()

    def spawn(self, fd):
        g = quic_module()
        with self.lock:
            if self.channel is None:
                raise OSError(errno.EPIPE, self.error or "the HTTP/3 gateway's spawner ended")
            socket.send_fds(self.channel, [g.pack("n", {})], [fd])
            self.channel.settimeout(30)
            try:
                answer = g.receive(self.channel)
            except (OSError, ValueError) as exc:
                answer = ("!", {"error": f"no answer from the spawner: {exc}"})
            finally:
                self.channel.settimeout(None)
        if answer is None or answer[0] != "p" or not isinstance(answer[1].get("pid"), int):
            raise OSError(errno.ECHILD, (answer[1].get("error") if answer else None) or "the spawner ended")
        return answer[1]["pid"]

    def kill(self, pid):
        with self.lock, contextlib.suppress(OSError, AttributeError):
            self.channel.send(quic_module().pack("k", {"pid": pid}))

    def close(self):
        """The spawner ends (and the gateways it started) when its channel closes."""
        with self.lock:
            channel, self.channel = self.channel, None
        if channel is not None:
            channel.close()
        if self.process is not None:
            with contextlib.suppress(subprocess.TimeoutExpired, OSError):
                self.process.wait(5)


class SpawnedGateway:
    """A gateway the spawner started (QuicSpawner.spawn), as QuicGateway and stop_process use a Popen: poll() is None
    until it is ended (its channel closes when it ends by itself: QuicGateway.read), kill() asks the spawner."""

    def __init__(self, spawner, pid):
        self.spawner, self.pid, self.stdin, self.returncode = spawner, pid, None, None

    def poll(self):
        return self.returncode

    def kill(self):
        self.spawner.kill(self.pid)
        self.returncode = -signal.SIGKILL

    terminate = kill

    def wait(self, timeout=None):
        return self.returncode if self.returncode is not None else 0


def quic_spawner(extras=QUIC_EXTRAS, script=None, python=None, uid=QUIC_UID):
    """The spawner of the HTTP/3 gateways (quic_gateway.py spawn), started while this process may still change users
    (proxy_main: before drop_to_proxy_user): it becomes UID and answers with its user. A QuicSpawner - with ERROR set
    where it could not be had (no filter for this machine, the user not taken, it ended): then HTTP/3 stays off."""
    program = quic_filter()
    if not program:
        return QuicSpawner(error=f"this machine ({os.uname().machine}) has no table of system calls for the gateway's "
                                 "system call filter")
    script = Path(script) if script else Path(__file__).resolve().with_name(QUIC_GATEWAY_FILE)
    mine, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        process = subprocess.Popen([*(python or [sys.executable]), "-I", "-S", str(script), "spawn",
                                    str(theirs.fileno()), str(extras), str(int(uid))], pass_fds=(theirs.fileno(),),
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, cwd="/",
                                   env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    except OSError as exc:
        mine.close()
        return QuicSpawner(error=f"its spawner did not start: {exc}")
    finally:
        theirs.close()
    answer = None
    mine.settimeout(30)
    with contextlib.suppress(OSError, ValueError):
        mine.send(quic_module().pack("s", {"filter": program}))
        answer = quic_module().receive(mine)
    mine.settimeout(None)
    if answer is None or answer[0] != "+" or answer[1].get("uid") != int(uid):
        error = (answer[1].get("error") if answer else None) or "its spawner ended at its start"
        mine.close()
        stop_process(process)
        return QuicSpawner(error=f"the gateway's own user {uid} could not be set up: {error}")
    return QuicSpawner(process, mine, info=answer[1])


class QuicGateway:
    """The proxy's side of the HTTP/3 gateway (sandbox/quic_gateway.py): the process, started on the first QUIC
    connection (at most QUIC_RESTARTS[0] times in QUIC_RESTARTS[1] s; after that QUIC is off for the run and OFF is
    called - the listener closes its port, so the kernel answers QUIC with port unreachable, as in stage 1), and the
    flows it carries. datagram() is the entry point for every datagram of the agent's programs to UDP/443; SEND(flow,
    data) sends one back, FORGET(flow) is told when a flow ended."""

    def __init__(self, server, send=None, forget=None, off=None, extras=QUIC_EXTRAS, script=None, python=None,
                 spawner=None):
        self.server, self.send, self.forget, self.off = server, send, forget, off
        self.spawner = spawner  # (QuicSpawner: the gateway as QUIC_UID; None: started here, as this process's user)
        self.extras = Path(extras)
        self.script = Path(script) if script else Path(__file__).resolve().with_name(QUIC_GATEWAY_FILE)
        self.python = list(python or [sys.executable])
        self.lock, self.starting = threading.Lock(), threading.Lock()
        self.process = self.channel = None
        self.isolation = {}
        self.starts, self.closed = [], False
        self.flows = {}    # flow -> {"src", "dst", "state", "checked", and once admitted "number", "name", ...}
        self.refused = {}  # flow -> until when its datagrams are swallowed (refused or dropped: not in FLOWS)
        self.streams = {}  # (flow, stream) -> the connection number of the request's record

    # -- the entry point --

    def datagram(self, flow, src, dst, data):
        """DATA from the program at SRC (address, port) to DST (address, port; None: not known - the listener behind a
        redirect: the server name's pinned address is taken). True if the gateway took it (a QUIC flow), False if it is
        no QUIC connection the gateway carries (the caller drops it)."""
        with self.lock:
            known = self.flows.get(flow)
            if known is None:
                if self.refused.get(flow, 0) > time.monotonic():  # (its retransmissions: closed already)
                    return True
                self.refused.pop(flow, None)
                if self.closed or len(self.flows) >= quic_module().QUIC_FLOWS or quic_module().quic_initial(data) is None:
                    return False
                known = self.flows[flow] = {"src": src, "dst": dst, "state": "hello", "checked": time.monotonic()}
        if known["state"] == "open" and time.monotonic() - known["checked"] > 1.0:
            known["checked"] = time.monotonic()
            reason = self.server.quic_revoked(known)
            if reason:  # (the kill switch, a destination taken back: the open QUIC connection ends as a TCP one does)
                self.drop(flow, reason)
                return True
        with self.starting:  # (two listeners' threads: one start)
            started = self.running() or self.start()
        if not started:
            with self.lock:
                self.flows.pop(flow, None)
            return False
        return self.post("d", {"flow": flow}, data)

    def drop(self, flow, reason=None):
        """End FLOW (dropped: the program gets nothing more on it and falls back to TCP)."""
        with self.lock:
            known = self.flows.get(flow)
            if known is None:
                return
            self.forget_refused(flow)
        self.post("r", {"flow": flow})
        if reason and known.get("number"):
            self.server.log({"connection": known["number"], "event": "quic-closed", "protocol": "h3",
                             "host": known.get("name"), "reason": reason})

    def forget_refused(self, flow):
        """FLOW out of the table of flows (it counts no more against QUIC_FLOWS: review 0.2.84 L1), its datagrams
        swallowed for QUIC_REFUSED[0] s - the gateway answered it with a CONNECTION_CLOSE. Called with the lock held."""
        self.flows.pop(flow, None)
        now = time.monotonic()
        if len(self.refused) >= QUIC_REFUSED[1]:
            self.refused = {f: until for f, until in self.refused.items() if until > now}
            while len(self.refused) >= QUIC_REFUSED[1]:
                self.refused.pop(next(iter(self.refused)))
        self.refused[flow] = now + QUIC_REFUSED[0]

    # -- the process --

    def running(self):
        return self.process is not None and self.process.poll() is None and self.channel is not None

    def start(self):
        now = time.monotonic()
        with self.lock:
            if self.closed:
                return False
            self.starts = [t for t in self.starts if now - t < QUIC_RESTARTS[1]]
            if len(self.starts) >= QUIC_RESTARTS[0]:
                self.closed = True
            else:
                self.starts.append(now)
        if self.closed:
            self.server.log({"event": "quic-gateway", "error": f"the HTTP/3 gateway ended {QUIC_RESTARTS[0]} times "
                             f"in {QUIC_RESTARTS[1] // 60} minutes: QUIC is off for this run (HTTPS over TCP works)"})
            if self.off is not None:
                self.off()
            return False
        mine, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        try:
            if self.spawner is not None:
                process = SpawnedGateway(self.spawner, self.spawner.spawn(theirs.fileno()))
            else:
                process = subprocess.Popen([*self.python, "-I", "-S", str(self.script), str(theirs.fileno()),
                                            str(self.extras)], pass_fds=(theirs.fileno(),), stdin=subprocess.DEVNULL,
                                           stdout=subprocess.DEVNULL, cwd="/",
                                           env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
        except OSError as exc:
            mine.close()
            self.server.log({"event": "quic-gateway", "error": f"the HTTP/3 gateway did not start: {exc}"})
            return False
        finally:
            theirs.close()
        key = (Path(self.server.run_dir) / "leaf.key").read_text()
        mine.send(quic_module().pack("s", {"key": key, "filter": quic_filter()}))
        answer = None
        mine.settimeout(30)
        with contextlib.suppress(OSError, ValueError):
            answer = quic_module().receive(mine)
        mine.settimeout(None)
        if answer is None or answer[0] != "+":
            error = (answer[1].get("error") if answer else None) or "it ended at its start"
            self.server.log({"event": "quic-gateway", "error": f"the HTTP/3 gateway did not start: {error}"})
            stop_process(process)
            mine.close()
            return False
        self.process, self.channel = process, mine
        self.isolation = {key: answer[1].get(key) for key in ("uid", "landlock")}  # (what it said of itself)
        threading.Thread(target=self.read, args=(mine, process), name="quic-gateway", daemon=True).start()
        return True

    def post(self, kind, fields, payload=b""):
        channel = self.channel
        if channel is None:
            return False
        try:
            channel.send(quic_module().pack(kind, fields, payload))
            return True
        except OSError:
            return False

    def read(self, channel, process):
        """The gateway's messages, until it ends: then its flows are dropped (the programs fall back to TCP) and it is
        started again by the next QUIC connection."""
        g = quic_module()
        while True:
            try:
                message = g.receive(channel, fds=1)
            except (OSError, ValueError):
                message = None
            if message is None:
                break
            kind, fields, payload, fds = message
            try:
                self.dispatch(kind, fields, payload, fds)
            except Exception as exc:  # noqa: BLE001 - one bad message must not end the reader
                for fd in fds:
                    with contextlib.suppress(OSError):
                        os.close(fd)
                self.server.log({"event": "quic-gateway", "error": f"{type(exc).__name__}: {exc}"})
        with self.lock:
            if self.channel is channel:
                self.process = self.channel = None
            flows, self.flows = self.flows, {}
        with contextlib.suppress(OSError):
            channel.close()
        stop_process(process)
        self.server.log({"event": "quic-gateway", "error": "the HTTP/3 gateway ended", "flows": len(flows)})
        for flow in flows:
            if self.forget is not None:
                self.forget(flow)

    def dispatch(self, kind, fields, payload, fds):
        flow = fields.get("flow")
        if kind == "o":
            if self.send is not None and (flow in self.flows or flow in self.refused):
                self.send(flow, payload)
        elif kind == "h":
            threading.Thread(target=self.admit, args=(flow, fields, payload), name="quic-admit", daemon=True).start()
        elif kind == "s":
            if not fds:
                raise ValueError("a stream without its socket")
            sock = socket.socket(fileno=fds[0])
            for extra in fds[1:]:
                os.close(extra)
            known = self.flows.get(flow)
            if known is None or known.get("state") != "open":
                sock.close()
                return
            threading.Thread(target=self.server.handle_h3, args=(sock, {**fields, "quic": known}, self),
                             name="h3", daemon=True).start()
        elif kind == "e":
            self.stream_ended(flow, fields)
        elif kind == "c":
            with self.lock:
                known = self.flows.pop(flow, None)
            if known is not None and known.get("state") == "hello" and fields.get("reason"):
                self.server.log({"event": "quic-refused", "protocol": "quic", "reason": fields["reason"],
                                 **({"source": endpoint_text(known["src"])} if known.get("src") else {})})
            if self.forget is not None:
                self.forget(flow)
        for fd in fds if kind != "s" else ():
            os.close(fd)

    def admit(self, flow, fields, hello):
        known = self.flows.get(flow)
        if known is None:
            return
        try:
            admitted = self.server.quic_admit(hello, {**fields, "src": known.get("src"), "dst": known.get("dst")})
        except Exception as exc:  # noqa: BLE001 - a flow that cannot be judged is refused
            self.server.log({"event": "quic-refused", "protocol": "quic", "error": f"{type(exc).__name__}: {exc}"})
            admitted = None
        if admitted is None:
            with self.lock:
                if flow in self.flows:
                    self.forget_refused(flow)
            self.post("r", {"flow": flow})
            return
        with self.lock:
            if flow not in self.flows:
                return
            known.update(admitted, state="open", checked=time.monotonic())
        self.post("a", {"flow": flow, "certificate": admitted["certificate"]})

    def stream_ended(self, flow, fields):
        number = self.streams.pop((flow, fields.get("stream")), None)
        known = self.flows.get(flow) or {}
        h3 = {"quic_conn": known.get("number"), "stream": fields.get("stream"),
              **{part: (fields.get("frames") or {}).get(part, []) for part in ("request", "response")},
              **({"reset": fields["reset"]} if fields.get("reset") is not None else {}),
              **({"frames_cut": True} if fields.get("frames_cut") else {})}
        entry = {**({"connection": number} if number else {}), "protocol": "h3", "host": known.get("name"), "h3": h3}
        if fields.get("refused") and number is None:  # (refused by the gateway itself: never handed over)
            self.server.log({**entry, "destination": known.get("destination"), "event": "denied",
                             "reason": f"a malformed HTTP/3 request: {fields['refused']}"})
        else:
            self.server.log({**entry, "event": "h3-stream",
                             **({"reason": fields["refused"]} if fields.get("refused") else {})})


def endpoint_text(pair):
    address, port = pair[0], pair[1]
    return f"[{address}]:{port}" if ":" in str(address) else f"{address}:{port}"


class QuicListener:
    """Stage 2's own UDP port (QUIC_PORT on 127.0.0.1 and ::1), where the firewall redirects UDP/443: each program's
    socket (its source address and port) is one flow of GATEWAY. The original destination is not known behind a
    redirect (SO_ORIGINAL_DST is TCP's): the gateway's admission takes the server name's pinned address. DESTINATION
    (source -> (address, port) or None) is the way to know it where something else does (the tests)."""

    def __init__(self, gateway, port=QUIC_PORT, addresses=("127.0.0.1", "::1"), destination=None):
        self.gateway, self.sockets, self.closed, self.destination = gateway, [], False, destination
        self.lock = threading.Lock()
        self.flows, self.peers, self.numbers = {}, {}, itertools.count(1)
        for address in addresses:
            family = socket.AF_INET6 if ":" in address else socket.AF_INET
            try:
                sock = socket.socket(family, socket.SOCK_DGRAM)
                sock.bind((address, port))
            except OSError:
                if family == socket.AF_INET:
                    raise
                continue
            self.sockets.append(sock)

    def start(self):
        for sock in self.sockets:
            threading.Thread(target=self.serve, args=(sock,), name="quic-listener", daemon=True).start()

    def serve(self, sock):
        while not self.closed:
            try:
                data, source = sock.recvfrom(65535)
            except OSError:
                return
            if source is None:  # (the socket closed meanwhile: QUIC off)
                return
            key = (sock.fileno(), source[:2])
            with self.lock:
                flow = self.flows.get(key)
                new = flow is None
                if new:
                    flow = next(self.numbers)
                    self.flows[key] = flow
                self.peers[flow] = (sock, source, time.monotonic())
            target = self.destination(source[:2]) if self.destination is not None else None
            if not self.gateway.datagram(flow, source[:2], target, data) and new:
                self.forget(flow)
            if new:
                self.expire()

    def send(self, flow, data):
        with self.lock:
            peer = self.peers.get(flow)
        if peer is not None:
            with contextlib.suppress(OSError):
                peer[0].sendto(data, peer[1])

    def forget(self, flow):
        with self.lock:
            peer = self.peers.pop(flow, None)
            if peer is not None:
                self.flows.pop((peer[0].fileno(), peer[1][:2]), None)

    def expire(self):
        now = time.monotonic()
        with self.lock:
            old = [flow for flow, peer in self.peers.items() if now - peer[2] > QUIC_FLOW_IDLE]
        for flow in old:
            self.forget(flow)

    def close(self):
        """QUIC off: the port closes, the kernel answers port unreachable (stage 1's fall back to TCP)."""
        self.closed = True
        for sock in self.sockets:
            with contextlib.suppress(OSError):
                sock.close()


def quic_serve(server, config, extras=QUIC_EXTRAS, spawner=None):
    """Stage 2 where proxy.json has "quic" ({"port"}) and the gateway's parts are there: the listener (now) and the
    gateway (on first use), as SERVER.quic - started by SPAWNER (quic_spawner: the sandbox's proxy) as QUIC_UID, or
    here where there is none (the tests). None otherwise (the firewall's redirect then meets a closed port: the kernel
    answers port unreachable, as in stage 1), and where SPAWNER could not be had (its ERROR is said)."""
    found = config.get("quic")
    if not isinstance(found, dict) or not quic_ready(extras):
        return None
    if not quic_filter():
        server.log({"event": "quic-gateway", "error": f"HTTP/3 stays off: this machine ({os.uname().machine}) has no "
                    "table of system calls for the gateway's system call filter (HTTPS over TCP works)"})
        return None
    if spawner is not None and spawner.error:
        server.log({"event": "quic-gateway", "error": f"HTTP/3 stays off: {spawner.error} (HTTPS over TCP works)"})
        return None
    gateway = QuicGateway(server, extras=extras, spawner=spawner)
    try:
        listener = QuicListener(gateway, int(found.get("port", QUIC_PORT)))
    except OSError as exc:
        server.log({"event": "quic-gateway", "error": f"its UDP port could not be opened: {exc}"})
        return None
    gateway.send, gateway.forget, gateway.off = listener.send, listener.forget, listener.close
    server.quic = gateway
    listener.start()
    return gateway


class ProxyServerQuic:
    """ProxyServer's QUIC methods (copied into it below: runtime.py's parts make one class)."""

    def quic_address(self, name):
        """The address of the run's pinned NAME a QUIC connection to it reaches (the first the allow-list opens), or
        None: a name the run did not pin is no QUIC destination (its program asks over TCP)."""
        found = []
        with contextlib.suppress(Exception):
            found += sorted(self.rules.pinned.get(name, ()))
        with contextlib.suppress(Exception):
            with self.lock:
                pins = self.__dict__.get("hosts_pins")
                if pins is None or pins.path != Path(self.hosts_file):
                    pins = self.__dict__["hosts_pins"] = HostsPins(self.hosts_file)
            found += [a for a in pins().get(name, ()) if a not in found]
        allowed = [a for a in found if allowed_destination(self.allow(), a, 443)]
        return (allowed or found or [None])[0]

    def quic_name_asks(self, first, name, address, port):
        """True where name_gate would ASK about NAME on ADDRESS:PORT (an address the human opened itself, the name new
        on it): QUIC never asks, the program asks over TCP."""
        if maybe_address(name) or not self.directly_open(address, port) or self.released_name(name):
            return False
        if self.decision_scope("address-names", address)[1] == "allow":
            return False
        return self.asker is not None and self.config.get("ask_names") is not False

    def quic_admit(self, hello, meta):
        """The gates of a TCP connection (handle) on a QUIC connection's ClientHello HELLO (the handshake message; META:
        "flow", "version", "dcid", "src", "dst" - None behind a redirect: the name's pinned address). Never asks: what
        would be asked about or refused is dropped and recorded as "quic-refused", and the program uses HTTPS over TCP,
        where the question is asked. The upstream is dialled and verified now (a mirrored certificate depends on it).
        {"certificate": PEM for the gateway, "number", "name", "address", "port", "mirror", "spare"} or None."""
        import ssl
        first = quic_module().tls_record(hello)
        with self.lock:
            self.counter += 1
            number = self.counter
        record = {"connection": number, "protocol": "quic",
                  "quic": {"version": f"{int(meta.get('version') or 0):#x}", "dcid": str(meta.get("dcid", ""))[:40]}}
        if meta.get("src"):
            record["source"] = endpoint_text(meta["src"])

        def refused(reason, **fields):
            self.log({**record, "event": "quic-refused", "reason": reason, **fields})
            return None
        kind, name = client_hello_sni(first)
        name = str(name or "").lower().rstrip(".") if kind == "tls" else ""
        if not name or maybe_address(name):
            return refused("a QUIC connection without a server name (HTTPS over TCP is judged as any)")
        record["host"] = printable_text(name, 253)
        hello_facts = self.client_hello(first)
        if hello_facts and hello_facts.get("alpn"):
            record["alpn"] = hello_facts["alpn"]
        address, port = (meta["dst"][0], int(meta["dst"][1])) if meta.get("dst") else (self.quic_address(name), 443)
        if address is None:
            return refused(f"{name} is no host this run pinned (QUIC reaches pinned hosts only; over TCP it is asked "
                           "about)")
        record["destination"] = endpoint_text((address, port))
        record.update(self.names_of(address))
        cut = self.allow().get("cut")
        if not cut_allows(cut, address, port) or not cut_name_allows(cut, address, port, name):
            return refused(cut_reason(cut))
        listed = self.dns_listed(address=address, way="address") or self.dns_listed(host=question_name(name), way="sni")
        if listed:
            return refused(listed.get("reason") or "on a DNS list", **{k: v for k, v in listed.items() if k != "reason"})
        if not allowed_destination(self.allow(), address, port):
            return refused("not allowed by the network options; QUIC asks nothing - the program's HTTPS over TCP is "
                           "asked about")
        if self.named_only(address, port) and self.stranger(first):
            return refused(self.stranger_reason(address, printable_text(name, 253)))
        if self.quic_name_asks(first, name, address, port):
            return refused(f"the name {printable_text(name, 253)} is new on {address}, which you opened yourself: it is "
                           "asked about over TCP")
        if host_matches(name, self.no_inspect_hosts()):
            return refused("--no-inspect: passed through unopened over TCP only")
        ours, theirs = socket.socketpair()
        try:
            if canary_sni(self, ours, name, record):
                return None
        finally:
            for sock in (ours, theirs):
                with contextlib.suppress(OSError):
                    sock.close()
        mirror, unverified, server = None, False, None
        try:
            raw = self.connect((address, port), timeout=30)
            no_delay(raw)
            server = self.upstream_tls(raw, name, address, port, record)
        except ssl.SSLCertVerificationError as exc:
            if isinstance(record.get("by_name"), dict) or self.guard_value("untrusted-certs", name)[1] == "ask":
                return refused(f"the certificate of {name} is not trusted ({certificate_failure(exc)}): asked about "
                               "over TCP")
            carried = self.unverified_upstream(exc, address, port, name, record)
            if carried is None:
                return refused(f"the certificate of {name} is not trusted ({certificate_failure(exc)})")
            server, allowed, facts = carried
            unverified, mirror = True, (None if allowed else facts)
        except (ssl.SSLError, OSError) as exc:
            return refused(f"the server could not be reached over TLS: {printable_text(str(exc), 200)}",
                           **upstream_failure(exc))
        try:
            certificate = server_certificate(self.run_dir, name) if mirror is None else mirror_certificate(
                self.run_dir, name, mirror.get("names") or (), mirror.get("common_name"), mirror.get("sha256"))
            pem = Path(certificate).read_text()
        except (OSError, ValueError, RuntimeError) as exc:
            with contextlib.suppress(OSError):
                server.close()
            return refused(f"no certificate for {name}: {exc}")
        self.log({**record, "event": "quic", **({"mirrored": True} if mirror is not None else {})})
        return {"certificate": pem, "number": number, "name": name, "address": address, "port": port,
                "destination": record["destination"], "mirror": mirror is not None, "unverified": unverified,
                "spare": [server]}

    def quic_revoked(self, flow):
        """Why the open QUIC connection FLOW (quic_admit's facts) may not go on - the kill switch, its destination taken
        back -, or None."""
        address, port, name = flow.get("address"), flow.get("port") or 443, flow.get("name")
        if address is None:
            return None
        cut = self.allow().get("cut")
        if not cut_allows(cut, address, port) or not cut_name_allows(cut, address, port, name):
            return cut_reason(cut)
        if not allowed_destination(self.allow(), address, port):
            return "its destination is no longer allowed"
        return None

    def handle_h3(self, sock, meta, gateway=None):
        """One HTTP/3 request stream, as HTTP/1.1 on SOCK (the gateway's socket pair): judged and sent on by exchange()
        as a request over TCP is - its record has "protocol": "h3" and "h3" (the QUIC connection's record, the
        stream, the HEADERS frame as received). META: the gateway's "flow", "stream", "frames" and "quic" (the flow)."""
        import ssl
        flow = meta.get("quic") or {}
        name, address, port = flow.get("name"), flow.get("address"), flow.get("port") or 443
        with self.lock:
            self.counter += 1
            number = self.counter
        record = {"connection": number, "protocol": "h3", "destination": flow.get("destination"), "host": name,
                  **({"source": endpoint_text(flow["src"])} if flow.get("src") else {}),
                  "h3": {"quic_conn": flow.get("number"), "stream": meta.get("stream"),
                         "request": (meta.get("frames") or [])[:1]}}
        if gateway is not None:
            gateway.streams[(meta.get("flow"), meta.get("stream"))] = number
        upstream = None
        tracked = self.track(number, sock, address, port)
        tracked["name"] = name
        # (as handle() marks a TCP connection: on an address open for the run's names alone, exchange() refuses a
        # request whose :authority names another site than the server name the admission judged - review 0.2.84 H1;
        # by_name and once never apply: quic_admit drops what would need them, the program asks over TCP)
        tracked["named"] = bool(address is not None and self.named_only(address, port))
        try:
            reason = self.quic_revoked(flow)
            if reason:
                self.log({**record, "event": "denied", "reason": reason})
                return
            spare = flow.get("spare") or []
            with self.lock:
                upstream = spare.pop() if spare else None
            key = (address, port, str(name).lower())
            if upstream is None and not flow.get("unverified"):
                upstream = self.pool_take(key)
            if upstream is not None:  # (a TLS socket already: its duplicate for the kill switch, as handle() keeps one)
                with contextlib.suppress(OSError, ValueError):
                    tracked["sockets"].append(socket.socket(fileno=os.dup(upstream.fileno())))
            else:
                raw = self.connect((address, port), timeout=30)
                no_delay(raw)
                self.track_upstream(tracked, raw)
                if flow.get("unverified"):  # (its certificate did not verify at the admission: as then, never pooled)
                    upstream = self.unverified_context().wrap_socket(raw, server_hostname=name)
                    upstream.unverified = True
                else:
                    upstream = self.upstream_tls(raw, name, address, port, record)
            upstream.settimeout(IDLE_TIMEOUT)
            sock.settimeout(IDLE_TIMEOUT)
            try:
                idle = self.exchange(Stream(sock), sock, upstream, "https", name, record)
            finally:
                if not getattr(upstream, "unverified", False):
                    self.remember_session(key, upstream)
            if idle and not self.stopped.is_set() and self.pool_park(key, upstream):
                upstream.parked = True
        except (ssl.SSLError, OSError) as exc:
            self.log({**record, "event": "error", "error": f"{type(exc).__name__}: {exc}", **upstream_failure(exc)})
        except Exception as exc:  # noqa: BLE001 - one broken stream must not stop the proxy
            self.log({**record, "event": "error", "error": f"{type(exc).__name__}: {exc}"})
        finally:
            for open_one in (sock, upstream):
                if open_one is not None and not getattr(open_one, "parked", False):
                    with contextlib.suppress(OSError):
                        open_one.close()
            self.untrack(number)


for _name, _value in list(vars(ProxyServerQuic).items()):
    if not _name.startswith("__"):
        setattr(ProxyServer, _name, _value)
del _name, _value
