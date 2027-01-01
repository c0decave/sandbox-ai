# Part 3 of 3 of sandbox/net.py: not a module. net.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of net.py.


# --- host ports relayed during the run (sandbox-ai net allow --allow-host-port) --------------------------------
#
# pasta forwards the host's loopback ports given at the start (--allow-host-port) and cannot add one later. A relay
# can: this host process listens on a Unix socket in the run's directory (mode 0700, hidden from the agent) and
# connects each connection to the host's 127.0.0.1:PORT, nothing else; the supervisor in the sandbox listens on
# 127.0.0.1:PORT there and joins the agent's connections (through the connection proxy) to that socket. Only the
# human starts one (this command); it ends with the run, or with `revoke`.

RELAY_WAIT = 5
RELAY_CONNECTIONS = 64


def relay_files(directory, port):
    return Path(directory) / f"relay-{int(port)}.sock", Path(directory) / f"relay-{int(port)}.json"


def host_connect(port, timeout=10):
    """A connection to this host's loopback PORT (127.0.0.1, else ::1)."""
    import socket
    error = None
    for address in ("127.0.0.1", "::1"):
        try:
            return socket.create_connection((address, port), timeout=timeout)
        except OSError as exc:
            error = exc
    raise error


def serve_relay(directory, port, pid, start, connect=host_connect, idle=1.0):
    """The host end of a relay: listen on DIRECTORY/relay-PORT.sock and join each connection to the host's
    loopback PORT, until the launcher PID (started at START) ends, the socket is removed or replaced (revoke), or
    SIGTERM. At most RELAY_CONNECTIONS at a time."""
    import socket
    sock_path, _ = relay_files(directory, port)
    join = launcher().RUNTIME.join_streams
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        # Through the directory's descriptor: socket paths are limited to 107 bytes, a HOME may be longer.
        with contextlib.suppress(FileNotFoundError):
            os.unlink(f"/proc/self/fd/{fd}/{sock_path.name}")
        listener.bind(f"/proc/self/fd/{fd}/{sock_path.name}")
        os.chmod(f"/proc/self/fd/{fd}/{sock_path.name}", 0o600)
        mine = os.stat(f"/proc/self/fd/{fd}/{sock_path.name}").st_ino
        listener.listen(32)
        listener.settimeout(idle)
        slots = threading.BoundedSemaphore(RELAY_CONNECTIONS)
        stopping = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: stopping.set()) if threading.current_thread() is threading.main_thread() else None

        def handle(connection):
            try:
                try:
                    upstream = connect(port)
                except OSError:
                    connection.close()  # nothing listens on the host's port (now)
                    return
                upstream.settimeout(None)
                connection.settimeout(None)
                join(connection, upstream)
            finally:
                slots.release()
        while not stopping.is_set():
            try:
                if os.stat(f"/proc/self/fd/{fd}/{sock_path.name}").st_ino != mine:
                    break  # replaced: another relay for this port
            except OSError:
                break  # removed: revoked, or the run directory went
            if ended(pid, start):
                break  # the run ended
            try:
                connection, _ = listener.accept()
            except socket.timeout:
                continue
            if not slots.acquire(blocking=False):
                connection.close()
                continue
            threading.Thread(target=handle, args=(connection,), daemon=True).start()
    finally:
        listener.close()
        with contextlib.suppress(OSError):
            if os.stat(f"/proc/self/fd/{fd}/{sock_path.name}").st_ino == mine:
                os.unlink(f"/proc/self/fd/{fd}/{sock_path.name}")
        os.close(fd)
    return 0


def relay_running(directory, port):
    """(pid, start) of the host relay for PORT of the run in DIRECTORY, or None."""
    _, info = relay_files(directory, port)
    try:
        data = json.loads(info.read_text())
        pid, start = int(data["pid"]), int(data["start"])
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    if ended(pid, start):
        return None
    cmdline = launcher().process_cmdline(pid, start, PROC) or []
    if b"--internal-relay" not in cmdline or os.fsencode(str(directory)) not in cmdline:
        return None  # another process has that PID now
    return pid, start


def start_relay(record, port, wait=RELAY_WAIT):
    """Start the host relay for PORT of RECORD's run (once: a running one is kept); its socket exists on return."""
    directory = Path(record["directory"])
    if relay_running(directory, port):
        return
    pid, start = launcher_process(record)
    sock_path, info = relay_files(directory, port)
    process = subprocess.Popen([sys.executable, "-I", str(HERE / "net.py"), "--internal-relay", str(directory),
                                str(int(port)), str(pid), str(start)],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               start_new_session=True, close_fds=True)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise ValueError(f"the relay for host port {port} did not start")
        if sock_path.exists():
            state = process_state(process.pid)
            info.write_text(json.dumps({"pid": process.pid, "start": state[1] if state else None, "port": int(port)}))
            info.chmod(0o600)
            return
        time.sleep(0.05)
    process.terminate()
    raise ValueError(f"the relay for host port {port} did not start within {wait:g} s")


def stop_relay(record, port):
    """End the host relay for PORT of RECORD's run, if one runs."""
    directory = Path(record["directory"])
    running = relay_running(directory, port)
    sock_path, info = relay_files(directory, port)
    with contextlib.suppress(OSError):
        sock_path.unlink()  # the relay sees it gone within a second
    if running:
        terminate(*running)
    with contextlib.suppress(OSError):
        info.unlink()


def stop(record, wait=STOP_WAIT, out=print, run_command=None):
    """End the one-off sandbox RECORD: SIGTERM to its launcher, which cleans up and exits; 0 once it ended. A session's
    run or an MCP server's is ended the way it is (`sandbox-ai stop NAME`, `sandbox-ai mcp stop NAME`), right here -
    what the older form only named (round 9); its exit status."""
    name = record.get("run")
    if record.get("session") or str(name).startswith("mcp-"):
        shown = launcher().printable(str(record.get("name") or record.get("session") or name))
        words = ["sandbox-ai", "stop", str(record.get("name") or record["session"])] if record.get("session") else \
            ["sandbox-ai", "mcp", "stop", str(name)[len("mcp-"):]]
        out(f"{name} is " + (f"the session {shown}" if record.get("session") else "an MCP server")
            + f": {launcher().printable(' '.join(words))}")
        return (run_command or fixes_module().run_one)(words, fixes_module().on_terminal())[0]
    pid, start = launcher_process(record)
    terminate(pid, start)
    deadline = time.monotonic() + wait
    while not ended(pid, start) and time.monotonic() < deadline:
        time.sleep(0.1)
    if ended(pid, start):
        out(f"{name}: stopped (its launcher, PID {pid}, cleaned up and ended)")
        return 0
    if not wait:
        out(f"{name}: asked its launcher (PID {pid}) to end; it cleans up first (see: sandbox-ai net list)")
        return 0
    out(f"{name}: asked its launcher (PID {pid}) to end, but it still runs after {wait:g} s (still cleaning up?); "
        "see: sandbox-ai net list")
    return 1


def port_number(value):
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("a port from 1 to 65535") from None
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("a port from 1 to 65535")
    return port


def seconds(value):
    number = float(value)
    if not 0 <= number <= 3600:
        raise argparse.ArgumentTypeError("0 to 3600 seconds")
    return number


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def parser(lean=False):
    """LEAN: allow and revoke without their options, which ask the launcher (its presets, nameservers and short
    options): for a command line that argparse never hands to them (`net list`, which the app asks every few
    seconds, loads no launcher)."""
    p = argparse.ArgumentParser(prog="sandbox-ai net", description=__doc__.split("\n\n")[0],
                                formatter_class=help_style, allow_abbrev=False,
                                epilog="\n".join(__doc__.split("\n\n")[1:3]))
    commands = p.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="running sandboxes and what each may reach, in short",
                                  description="The running sandboxes and what each may reach, one line each: its "
                                              "security mode, network profiles, VPN, approvals (questions waiting), "
                                              "the hosts added while it runs (sandbox-ai net allow, approvals) and "
                                              "the kill switch's cut, newest first (--wide: its run id and "
                                              "workspace too). The details of one: sandbox-ai net show RUN.")
    listing.add_argument("-j", "--json", action="store_true", help="as JSON, for scripts")
    listing.add_argument("-w", "--wide", "--no-trunc", dest="wide", action="store_true",
                         help="also each run's id and workspace (whole)")
    shown = commands.add_parser("show", help="what the sandbox may reach and why: from its start and during the run",
                                description="What a running sandbox may reach, and why: what its start opened, each "
                                            "with its source (the agent's provider, a network profile, a host set, the project "
                                            "file, the start's options, an approval \"always\", a toolchain, a Git "
                                            "login, an API key, --llm) and how long it holds; then what was allowed "
                                            "during the run (sandbox-ai net allow, approvals), the kill switch and "
                                            "the taint.")
    shown.add_argument("run", nargs="?")
    shown.add_argument("-j", "--json", action="store_true", help="as JSON, for scripts")
    shown.add_argument("-k", "--keep", action="store_true",
                       help="keep for the next starts what you gave the run since its start: into the project's "
                            ".sandbox-ai.json (trusted), as options (names and addresses you allowed with net allow or "
                            "approved always, wildcards, networks, DNS, host ports, devices, workspaces added; no Git "
                            "logins). Refused when the administrator's policy caps approvals below always")
    shown.add_argument("--keep-all", action="store_true",
                       help="--keep, and also the names and addresses approvals opened once or for the run")
    untainted = commands.add_parser("untaint", help="take back the run's taint",
                                               description="Take back the run's taint: the rules for tainted runs "
                                                           "no longer hold, until untrusted content enters it "
                                                           "again.")
    untainted.add_argument("run", nargs="?")
    resumed = commands.add_parser("resume-writes", help="lift the pause of the run's writes and pushes (the "
                                                        "privacy check)",
                                  description="Lift the pause of the run's writes and pushes: after repeated writes "
                                              "or pushes refused by the privacy check (3 in 5 minutes), every one it "
                                              "covers is refused for 15 minutes; this lets them be checked again now.")
    resumed.add_argument("run", nargs="?")
    peeking = commands.add_parser(
        "peek", help="whose HTTPS and HTTP the proxy reads the name of before it asks",
        description="Whose connections to HTTPS and HTTP (ports 443, 80) at an address nobody allowed reach the "
                    "connection proxy, which reads the name they send before it asks: it asks with that name, and "
                    "lets a released name or one below an allowed domain through unasked. A part that is off is "
                    "held at its SYN and asked \"address only\". Peeking answers those ports \"open\" at every "
                    "address, which a port scan reads as such: on for the agent, off for ARTEX at each start. The "
                    "MCP servers' own egress gate always reads the name first. Without on|off: shown.")
    peeking.add_argument("words", nargs="*", metavar="[RUN] [on|off]")
    peeking.add_argument("--part", choices=("agent", "artex"), help="the part to switch")
    peeking.add_argument("-j", "--json", action="store_true", help="as JSON, for scripts")
    cutting = commands.add_parser(
        "cut", help="the kill switch: cut a running sandbox's network",
        description="The kill switch: cut a running sandbox's network down at once. MODE: remote (the internet is "
                    "cut; only the local network and the host's ports it may reach stay), local (the local network "
                    "and the host's ports are cut; only the internet it may reach stays), api (only its model API "
                    "stays: its provider's hosts as the start opened them, or its --llm server), all (everything, "
                    "the model API too), off (lifted: it reaches again what it may reach). A cut never opens "
                    "anything; open connections it forbids are closed. Its firewall, its connection proxy and its "
                    "supervisor hold it, out of the agent's reach, until it is lifted or the run ends. It holds for "
                    "the run's MCP servers, helpers and team members too (each with a sandbox of its own), also those "
                    "that join later, unless --only. Every run's cut is kept apart: a server two runs share stays cut "
                    "while one of them is (only what every cut keeps stays reachable). A paused sandbox is cut as it "
                    "resumes. Runs started by a sandbox-ai older than 0.1.94 have no kill switch.")
    cutting.add_argument("words", nargs="+", metavar="[RUN] MODE",
                         help="the run (left out: the only one, or the only one for this directory) and the mode: "
                              "remote, local, api, all or off")
    cutting.add_argument("--all-runs", action="store_true",
                         help="every running sandbox of yours (the emergency stop: sandbox-ai net cut --all-runs all)")
    cutting.add_argument("--only", action="store_true",
                         help="this run alone, not its MCP servers, helpers and team members")
    cutting.add_argument("-j", "--json", action="store_true", help="as JSON, for scripts")
    stopped = commands.add_parser("stop", help="older form of `sandbox-ai stop NAME` (a run only)")
    stopped.add_argument("run")
    stopped.add_argument("--wait", type=seconds, default=STOP_WAIT, metavar="SECONDS",
                         help=f"how long to wait for it to end (default {STOP_WAIT}; 0: do not wait)")
    for name in ("allow", "revoke"):
        command = commands.add_parser(name, help=f"{name} destinations while the sandbox runs")
        if lean:
            continue
        command.add_argument("run", nargs="?")
        lists = launcher().ListOption  # several items in one value: "a.example, b.example" (LIST_OPTIONS)
        each = launcher().LIST_HELP
        command.add_argument("-A", "--allow-host", action=lists, default=[], metavar="HOST", type=str.lower,
                             help=f"pin HOST in the sandbox's /etc/hosts and allow TCP/443 to it; {each}")
        command.add_argument("-ad", "--allow-domain", action=lists, default=[], metavar="DOMAIN", type=str.lower,
                             help="DOMAIN and every name below it: --allow-host DOMAIN --allow-host '*.DOMAIN' in one, "
                                  f"with the same checks (no public suffix or hosting service); {each}")
        command.add_argument("-t", "--allow-tcp", action=lists, default=[], metavar="IP:PORT",
                             help=f"allow TCP to IP:PORT ([IPv6]:PORT); {each}")
        command.add_argument("-u", "--allow-udp", action=lists, default=[], metavar="IP:PORT",
                             help="allow UDP to IP:PORT ([IPv6]:PORT, IP:FIRST-LAST): through the UDP relay, which "
                                  f"records each datagram (the Connections view); {each}")
        command.add_argument("-a", "--allow-net", "--allow", dest="allow", action=lists, default=[],
                             metavar="IP_OR_CIDR", help=f"every port and protocol of an address or network (--allow: "
                                                        f"its older name); {each}")
        command.add_argument("-R", "--dns", action="store_true",
                             help="real DNS: the sandbox's DNS stub forwards every name to "
                                  f"{' and '.join(launcher().DEFAULT_NAMESERVERS)} (each lookup logged); addresses "
                                  "stay closed unless allowed as well")
        command.add_argument("-ns", "--nameserver", action=lists, default=[], metavar="IP",
                             help=f"this resolver instead of the defaults (implies --dns); {each}")
        command.add_argument("-P", "--allow-host-port", action=lists, default=[], item_type=port_number, metavar="PORT",
                             help="the host's 127.0.0.1:PORT (a local Git server, an LLM server), through a relay "
                                  f"that only you start (runs started with sandbox-ai 0.1.37 or newer); {each}")
        command.add_argument("-x", "--no-inspect", action=lists, default=[], metavar="HOST", type=str.lower,
                             help="pass the TLS of HOST (or *.DOMAIN) through unopened from now on, new connections only "
                                  "(as the start's --no-inspect: only the name is logged; held to the same checks: no "
                                  f"public Git host with the privacy check on, no host with a key or rules); {each}"
                             if name == "allow" else f"take back --no-inspect HOST given during the run; {each}")
        command.add_argument("-ux", "--upstream-ca", action="append", default=[], metavar="HOST=FILE",
                             help="check the certificate of HOST (or *.DOMAIN) against the CA in FILE (PEM, yours) as well "
                                  "as the system's CAs: for a server with a private CA - verified for real; the file is "
                                  "copied into the proxy's directory, never into the sandbox; new connections only"
                             if name == "allow" else "take back --upstream-ca HOST given during the run (the FILE part "
                                                     "is not read)")
        for kind, ref, where in (("env", "NAME", "your variable NAME"), ("file", "FILE", "FILE (yours, mode 0600)"),
                                 ("secret", "SECRET", "the secret SECRET of sandbox-ai secrets")):
            short = launcher().SHORT_OPTIONS.get(f"--git-token-{kind}")
            command.add_argument(*([short] if short else []), f"--git-token-{kind}", action="append", default=[],
                                 metavar=f"URL={ref}",
                                 help=f"a Git login for http(s)://[USER@]HOST[:PORT], the token from {where}; the "
                                      "run's connection proxy logs in with it on the wire at once, for clone, fetch "
                                      "and push (no token enters the sandbox; it wins over a login the run was "
                                      "started with for that server)" if name == "allow" else
                                      f"take back the Git login for URL (the {ref} part is not read)")
        if name == "allow":
            command.add_argument("--git-token-in-sandbox", action="store_true",
                                 help="a Git login the run's connection proxy cannot use (a run without the proxy, "
                                      "--no-inspect for that server, a run started by an older sandbox-ai) "
                                      "is put into the sandbox's session directory for its Git helper "
                                      "instead: the agent can read the token there. Without this such a login is "
                                      "refused")
        command.add_argument("-ky", "--api-key", action="append", default=[], metavar="HOST=NAME[=SECRET]",
                             help="an API key for HTTPS requests to HOST, from the secret SECRET (default NAME) of "
                                  "sandbox-ai secrets: as at a start, the connection proxy puts it in on the wire "
                                  "where the agent sends the placeholder $NAME stands for; the agent never sees "
                                  "it; HOST is allowed too (runs started with sandbox-ai 0.1.92 or newer)"
                             if name == "allow" else "take back the API key NAME given during the run")
        for preset, hosts in launcher().PRESETS.items():
            short = [launcher().SHORT_OPTIONS[f"--allow-{preset}"]] if f"--allow-{preset}" in launcher().SHORT_OPTIONS else []
            command.add_argument(*short, f"--allow-{preset}", action="append_const", const=preset, dest="presets",
                                 default=[], help=f"host set: {', '.join(hosts)} (TCP/443)")
        command.add_argument("-j", "--json", action="store_true",
                             help="as JSON, for the app and the web interface: {\"ok\": true, \"output\"}, or what it "
                                  "refused with what gives it ({\"ok\": false, \"error\", \"code\": restart|paused|"
                                  "fixes|refused, \"restart\", \"resume\"}) - nothing is asked then")
        if name == "allow":
            command.add_argument("-k", "--keep", action="store_true",
                                 help="also keep it for the next starts: the options go into the project's "
                                      ".sandbox-ai.json (only while that file is exactly what you trusted; the new "
                                      "file is trusted at once). Logins are kept as references, never as tokens")
            command.add_argument("-sw", "--allow-shared-wildcard", action=lists, default=[], metavar="'*.DOMAIN'",
                                 type=str.lower,
                                 help="a host wildcard below a shared service where anyone can rent a name "
                                      "(*.blob.core.windows.net): the agent could open any server anyone rents there "
                                      "and send data there; giving it here is your confirmation of that risk "
                                      "(--allow-host '*.DOMAIN' asks on a terminal, else it is refused). Refused in "
                                      "the modes high and paranoid and where the administrator's policy forbids it; "
                                      f"*.com and a country's suffix (*.co.uk) always; {each}")
            command.add_argument("-ys", "--yes", action="store_true",
                                 help="answer the risk question of a wildcard below a shared service given with "
                                      "--allow-host with yes, for scripts (as --allow-shared-wildcard)")
            command.add_argument("--public-only", action="store_true",
                                 help="--allow-host only: open just the public addresses of each name (one the agent "
                                      "chose may point at this host, your network or a VPN), as an answered lookup "
                                      "does; none is refused. With --keep it is remembered as an approval "
                                      "(approved.json: public addresses at every start), not in the project file")
    return p


def kept_options(args, ports):
    """The options of an allow command, as tokens for a project file (logins as their references). An
    --allow-domain is kept as given, not as the two --allow-host it stands for."""
    confirmed = getattr(args, "shared_confirmed", None) or ()
    tokens = [token for host in args.allow_host if host not in getattr(args, "domain_hosts", ())
              for token in ("--allow-shared-wildcard" if host in confirmed and shared_of([host]) else "--allow-host",
                            host)]
    tokens += [token for domain in dict.fromkeys(launcher().domain_of(value)
                                                 for value in getattr(args, "allow_domain", None) or [])
               for token in ("--allow-domain", domain)]
    tokens += [f"--allow-{preset}" for preset in dict.fromkeys(args.presets)]
    tokens += [token for value in args.allow_tcp for token in ("--allow-tcp", value)]
    tokens += [token for value in getattr(args, "allow_udp", None) or [] for token in ("--allow-udp", value)]
    tokens += [token for value in args.allow for token in ("--allow", value)]
    tokens += [token for value in args.nameserver for token in ("--nameserver", value)] or (["--dns"] if args.dns else [])
    tokens += [token for port in ports for token in ("--allow-host-port", str(port))]
    tokens += [token for kind in GIT_KINDS for value in getattr(args, f"git_token_{kind}", None) or []
               for token in (f"--git-token-{kind}", value)]  # (a token file: absolute by now, named_token_files)
    tokens += [token for value in getattr(args, "api_key", None) or [] for token in ("--api-key", value)]
    tokens += [token for value in dict.fromkeys(getattr(args, "no_inspect", None) or []) for token in ("--no-inspect", value)]
    # (the CA file as an absolute path: a later start from another folder reads it too)
    tokens += [token for host, path in (launcher().RUNTIME.upstream_ca_item(v) for v in getattr(args, "upstream_ca", None) or [])
               for token in ("--upstream-ca", f"{host}={os.path.abspath(os.path.expanduser(path))}")]
    return tokens


def restart_pairs(tokens):
    """TOKENS (kept_options') as a restart's words: OPTION VALUE pairs only, as the app and the web page send a
    restart back (restart_with) - a host set as its hosts, --dns left out (a run that needs a restart for a wildcard
    resolves for real already)."""
    words, items = [], iter(tokens)
    for token in items:
        preset = token[len("--allow-"):] if token.startswith("--allow-") else None
        if preset in launcher().PRESETS:
            words += [word for host in launcher().PRESETS[preset] for word in ("--allow-host", host)]
        elif token != "--dns":
            words += [token, next(items, "")]
    return words


HOST_NAME = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9][a-z0-9-]{0,62}")


def given_file(record):
    """What you allowed with `sandbox-ai net allow` during the run (run directory, outside the sandbox): what
    `net show --keep` keeps of the names and TCP targets; those approvals opened as well are not in it."""
    return Path(record["directory"]) / "given.json"


def given(record):
    """{"hosts": [...], "tcp": ["IP:PORT", ...]} of given_file, or empty lists."""
    try:
        data = json.loads(given_file(record).read_text())
    except (OSError, ValueError, RecursionError):
        data = {}
    data = data if isinstance(data, dict) else {}
    return {field: [v for v in data.get(field, []) if isinstance(v, str)] if isinstance(data.get(field), list) else []
            for field in ("hosts", "tcp")}


def tcp_text(address, port):
    """ADDRESS:PORT ([ADDRESS]:PORT for IPv6); a NAME (--allow-tcp NAME:PORT) as NAME:PORT, in lower case."""
    if launcher().TCP_NAME.fullmatch(f"{str(address).lower()}:{int(port)}"):
        return f"{str(address).lower().rstrip('.')}:{int(port)}"
    address = str(ipaddress.ip_address(str(address).strip("[]").split("%")[0]))
    return f"[{address}]:{int(port)}" if ":" in address else f"{address}:{int(port)}"


def released_now(args, hosts, wildcards, shared, ports):
    """What an allow (or revoke) command gave (took back) for the run, as keep's listing has it (source net allow):
    names, wildcards, TCP targets, networks, DNS, host ports - what a resume can release again (keep.RELEASED_KINDS).
    --public-only (a release from a question: the agent's names): its names keep their approval origin, so that a
    resume resolves them public only again (r4 M2)."""
    def item(kind, value, option, approval=False):
        return {"kind": kind, "value": value, "option": option, "source": "approval" if approval else "net allow",
                "scope": "run" if approval else None}
    agents = bool(getattr(args, "public_only", False))
    found = [item("host", host, ["--allow-host", host], agents) for host in hosts if not str(host).startswith("*.")]
    found += [item("wildcard", wildcard, ["--allow-shared-wildcard" if wildcard in shared else "--allow-host",
                                          wildcard]) for wildcard in wildcards]
    found += [item("address", str(value).lower(), ["--allow-tcp", str(value).lower()]) for value in args.allow_tcp]
    found += [item("network", str(value), ["--allow-net", str(value)]) for value in args.allow]
    found += [item("dns", str(value), ["--nameserver", str(value)]) for value in args.nameserver] or \
        ([item("dns", "real DNS", ["--dns"])] if args.dns else [])
    found += [item("host-port", str(port), ["--allow-host-port", str(port)]) for port in ports]
    return found


def note_given(record, op, hosts, tcp):
    """Record HOSTS and TCP ([(address, port)]) as given (allow) or taken back (revoke) by you, under the run's
    lock; written whole and renamed into place."""
    import tempfile
    with hosts_lock(record):
        known = given(record)
        targets = [tcp_text(a, p) for a, p in tcp]
        if op == "allow":
            known["hosts"] = sorted(set(known["hosts"]) | set(hosts))
            known["tcp"] = sorted(set(known["tcp"]) | set(targets))
        else:
            known["hosts"] = sorted(set(known["hosts"]) - set(hosts))
            known["tcp"] = sorted(set(known["tcp"]) - set(targets))
        target = given_file(record)
        fd, temporary = tempfile.mkstemp(prefix=".given.", suffix=".tmp", dir=target.parent)
        try:
            with os.fdopen(fd, "w") as stream:
                stream.write(json.dumps(known))
            os.replace(temporary, target)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise


_approvals_module = None


def held_from_questions(record):
    """What was released from a question in the run RECORD and holds still (approvals.released_from_questions): a
    domain while its *.DOMAIN is among the run's wildcards, a name while it is allowed during the run (a revoke took
    neither back)."""
    found = approvals_module().released_from_questions(record)
    if not found:
        return {}
    wildcards, names = set(run_wildcards(record)), remembered(record)
    return {value: entry for value, entry in found.items()
            if (f"*.{entry['domain']}" in wildcards if entry.get("domain") else value in names)}


def approvals_module():
    global _approvals_module
    if _approvals_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_approvals_for_net", HERE / "approvals.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _approvals_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _approvals_module = loaded
    return _approvals_module


def approval_scopes(record):
    """{("host", NAME) | ("tcp", "IP:PORT"): (scope, automatic)} of what the questions of the run RECORD were answered
    "allow" with (their .done, written by the supervisor; a decision changed later included): the widest scope per
    destination, and whether only --ask allow gave it (AUTO_REASON) rather than a human."""
    found = {}
    directory = Path(record["directory"]) / "approvals"
    try:
        paths = sorted(directory.glob("*.done"))[:4096]
    except OSError:
        return found
    a = approvals_module()
    for done in paths:
        if not a.ID.fullmatch(done.stem):
            continue
        try:
            question = json.loads(done.with_suffix(".json").read_text()[:1 << 16])
            result = json.loads(done.read_text()[:1 << 16])
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(question, dict) or not isinstance(result, dict) or result.get("decision") != "allow" \
                or result.get("forgotten") or result.get("revoked") or result.get("scope") not in a.SCOPES:
            continue
        target = a.question_target(question)
        if not target:
            continue
        key = ("host", target["host"]) if "host" in target else ("tcp", target["tcp"])
        named = result.get("name")
        if isinstance(named, str) and a.HOST.fullmatch(named):
            # Allowed by its name: the name is what was given, never the address (r5 M1: it came back as
            # --allow-tcp ADDRESS:443 at every end of the session, past a revoke of the name).
            key = ("host", named.lower().rstrip("."))
        if str(result.get("reason") or "").startswith(a.RELEASED_REASON.split("{")[0]):
            continue  # the host's own answer for what the start released: the start has it, nothing of the run's
        if result.get("released") is True:
            continue  # closed by a release made meanwhile (net allow, a name): that release is what the run was given
        automatic = result.get("reason") == a.AUTO_REASON
        scope = result["scope"]
        known = found.get(key)
        if known is None or a.SCOPES.index(scope) > a.SCOPES.index(known[0]) or \
                (scope == known[0] and known[1] and not automatic):
            found[key] = (scope, automatic)
    return found


def run_items(record, result, paused=False):
    """(items, notes): what the running sandbox RECORD was given during the run (RESULT: its `show` state), one item
    per start option it becomes in the project file - {"kind" (host, wildcard, address, network, dns, host-port,
    device, workspace, mount), "value", "option" (the tokens; a workspace: ["workspace", PATH]), "source" (net allow,
    approval, auto-approval, unrecorded, devices add, workspace add), "scope" (once, run, always or None), "basic" (what
    `net show --keep` keeps: yours - net allow, approvals "always" -, and what only you can add), "never" (why it is
    never kept, or None)}. NOTES: what is said beside them (Git logins, API keys). RESULT comes from the supervisor,
    which runs beside the agent: every value is checked again before it goes into a file that is trusted at the next
    start, and each option is written with its own value. RESULT None: the supervisor could not be asked (the sandbox
    has ended or is paused): the TCP targets you allowed and the answered questions' stand for its state, and what
    only it knows (networks, DNS servers, host ports; addresses no question names) is left out (a note says so).
    PAUSED (RESULT None, the run is frozen, not gone): what its questions were answered with is read from the run's
    own approvals/*.done and trusted as they say - nothing changes a frozen run, and a decision taken back is in its
    .done (approvals deny, ask-again) - so an approval "for the run" is ticked and kept as in a running one; a run that
    ENDED is read more carefully (not ticked: only its supervisor knew whether it was taken back)."""
    l, notes, items = launcher(), [], []
    ended = result is None
    if ended:
        notes.append("the sandbox is paused: its own state was not read, so networks, DNS servers and host ports given "
                     "during the run are not listed (what approvals opened is, from their record)" if paused else
                     "the sandbox's own state was not read: networks, DNS servers and host ports given during the run "
                     "are not listed, and what approvals opened is not ticked")
        result = {}

    def item(kind, value, option, source="net allow", scope=None, basic=True, never=None):
        items.append({"kind": kind, "value": value, "option": list(option), "source": source, "scope": scope,
                      "basic": basic, "never": never})

    def address(value):
        return str(ipaddress.ip_address(str(value).split("%")[0]))
    names = remembered(record)
    started = set(record.get("allow_wildcards") or [])
    wildcards = [w for w in run_wildcards(record) if w not in started]
    every = list(started) + wildcards
    yours = given(record)
    try:
        always = approvals_module().approved_for(record["workspace"]) if record.get("workspace") else {}
    except (OSError, ValueError, KeyError):
        always = {}
    scopes = approval_scopes(record)

    def origin(key, value, mine):
        """(source, scope, basic) of a name or TCP target: yours (net allow), approved always for the project, or
        what its questions were answered with."""
        if value in mine:
            return "net allow", None, True
        if value in set(always.get(key) or []):
            return "approval", "always", True
        scope, automatic = scopes.get(("host" if key == "hosts" else "tcp", value), (None, False))
        if scope is None:
            return "unrecorded", None, False
        if ended and not paused and not automatic:  # (taken back since? only the supervisor knew: not ticked)
            return "approval", None, False
        return ("auto-approval" if automatic else "approval"), scope, scope == "always"
    named = set()
    for host in sorted(names):
        entry = names[host]
        named |= {bare(a) for a in (entry.get("addresses", []) if isinstance(entry, dict) else [])}
        if not HOST_NAME.fullmatch(str(host)):
            notes.append(f"{l.printable(str(host))[:100]}: not kept (not a host name)")
        elif not any(str(host).endswith(w[1:]) for w in every):  # below a wildcard: the wildcard is kept, not each
            source, scope, basic = origin("hosts", host, set(yours["hosts"]))
            item("host", host, ["--allow-host", host], source, scope, basic)
    confirmed = set(confirmed_shared(record))
    for wildcard in wildcards:
        try:
            l.RUNTIME.wildcard_suffix(wildcard)
            item("wildcard", wildcard, ["--allow-host", wildcard])
        except l.RUNTIME.SharedWildcardError:
            # Below a shared service: kept only where you confirmed its risk (your command's record, not the
            # supervisor's word), and kept so - as that confirmation.
            if wildcard not in confirmed:
                why = "below a shared service; you did not confirm it"
                notes.append(f"{l.printable(wildcard)}: not kept ({why})")
                item("wildcard", wildcard, ["--allow-shared-wildcard", wildcard], never=why)
                continue
            item("wildcard", wildcard, ["--allow-shared-wildcard", wildcard])
    for value in sorted({bare(n) for n in result.get("https", [])} - named, key=address_sort):
        if "/" not in value:  # a single address allowed by an approval: its port, not a whole network
            target = tcp_text(address(value), 443)
            source, scope, basic = origin("tcp", target, set(yours["tcp"]))
            item("address", target, ["--allow-tcp", target], source, scope, basic)
    reported = {(bare(a), int(p)) for a, p in result.get("tcp", [])}
    if ended:
        for target in [*yours["tcp"], *(value for kind, value in scopes if kind == "tcp")]:
            try:
                address_, _, port_ = target.rpartition(":")
                reported.add((address_.strip("[]"), int(port_)))
            except ValueError:
                continue
    for value, port in sorted(reported, key=lambda ap: (address_sort(ap[0]), ap[1])):
        value = address(value)
        if not 1 <= port <= 65535:
            raise ValueError(f"the sandbox reported port {port}")
        target = tcp_text(value, port)
        source, scope, basic = origin("tcp", target, set(yours["tcp"]))
        item("address", target, ["--allow-tcp", target], source, scope, basic)
    for net in sorted({bare(n) for n in result.get("nets", [])}, key=address_sort):
        value = str(ipaddress.ip_network(net, strict=False))
        item("network", value, ["--allow", value])
    servers = sorted({address(bare(n)) for n in result.get("dns", [])}, key=address_sort)
    if servers and set(servers) == set(l.DEFAULT_NAMESERVERS):
        item("dns", "real DNS", ["--dns"])
    else:
        for server in servers:
            item("dns", server, ["--nameserver", server])
    for port in sorted({int(p) for p in result.get("host_ports", []) if isinstance(p, int) and not isinstance(p, bool)}):
        if not 1 <= port <= 65535:
            raise ValueError(f"the sandbox reported port {port}")
        item("host-port", str(port), ["--allow-host-port", str(port)])
    tls = result.get("tls") if isinstance(result.get("tls"), dict) else {}
    if tls.get("no_inspect") or tls.get("upstream_ca"):
        # (a kind of its own would change every list that names the kinds: keep.KINDS, the app's lists - said, not listed)
        notes.append("what was passed unopened or given a CA of yours during the run ("
                     + ", ".join(str(h) for h in [*(tls.get("no_inspect") or []), *(tls.get("upstream_ca") or [])])
                     + ") is not kept by net show --keep (the CA file's place is not known here): net allow --no-inspect "
                       "HOST --keep and net allow --upstream-ca HOST=FILE --keep keep them")
    try:
        added = l.load_devices_module().added(record)
    except (OSError, ValueError, KeyError):
        added = []
    for value in added:
        if isinstance(value, str) and (value.startswith("/dev/") or value.startswith("usb:")) and value.isprintable():
            item("device", value, ["--device", value], source="devices add")
    checks = record.get("workspace_checks") or {}
    for entry in load_workspaces_module().added_workspaces(record):
        host = str(entry.get("host"))
        if entry.get("kind", "dir") == "file":
            why = "a project file names directories as workspaces"
            notes.append(f"{entry['host']} is a file added during the run: not kept ({why})")
            item("mount", host, ["workspace", host], source="workspace add", never=why)
            continue
        if entry.get("named"):
            notes.append(f"{entry['host']} is kept as a workspace, without its name {entry['sandbox']} (a project file's "
                         "workspaces are named after their directories)")
        if entry.get("mode") == "ro" and not checks.get("read_only"):
            notes.append(f"{entry['host']} was added read-only: not kept (a project file has no read-only workspace "
                         "of its own; start with --workspace-ro, or add it again with --ro)")
            item("mount", host, ["workspace", host], source="workspace add",
                 never="added read-only: a project file has no read-only workspace of its own")
            continue
        if os.path.isabs(host) and "," not in host and host.isprintable():
            item("workspace", host, ["workspace", host], source="workspace add")
    if git_logins(record):
        notes.append("Git logins added during the run are not kept (tokens never go into a project file): start with "
                     "--git-token-env / --git-token-secret, or add one with sandbox-ai git-logins")
    keys = [entry for entry in added_api_keys(record) if isinstance(entry.get("host"), str)]
    if keys:
        # (Their hosts are kept above, --allow-host: said, or the next start reaches them without its keys.)
        notes.append("API keys given during the run are not kept: start with " + " ".join(
            f"--api-key {entry['host']}={entry['name']}" + (f"={entry['secret']}" if isinstance(
                entry.get("secret"), str) and entry["secret"] != entry["name"] else "") for entry in keys)
            + ", or give them with --keep (sandbox-ai secrets give RUN NAME --api-key HOST --keep)")
    return items, notes


def running_options(record, result, everything=False):
    """(options, workspaces, notes): what the running sandbox RECORD was given during the run (RESULT: its `show`
    state), as start options for its project file (run_items). By default only what you gave: the names and TCP
    targets you allowed with `sandbox-ai net allow` (given.json) or approved "always" for the project (approved.json),
    and what only you can add (host wildcards, networks, nameservers, host ports, devices, workspaces added with
    `sandbox-ai workspace add`); the names and addresses approvals opened "once" or for the run, and addresses with no
    record of who opened them, are left out (a note lists them). EVERYTHING (--keep-all): those too. Git logins are
    never kept (their tokens stay out of project files)."""
    items, notes = run_items(record, result)
    tokens, workspaces, left = [], [], []
    for entry in items:
        if entry["never"]:
            continue
        if entry["kind"] == "workspace":
            workspaces.append(entry["value"])
        else:
            (tokens if everything or entry["basic"] else left).extend(entry["option"])
    if left:
        notes.append("left out (opened by an approval answered once or for the run, or with no record that you "
                     f"allowed it; --keep-all keeps them too): {' '.join(left)}")
    return tokens, workspaces, notes


_workspaces_module = None


def load_workspaces_module():
    global _workspaces_module
    if _workspaces_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_workspaces_for_net", HERE / "workspaces.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _workspaces_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _workspaces_module = loaded
    return _workspaces_module


_keep_module = None


def keep_module():
    """keep.py (what a start got during its run, saved into its project file at its stop), with this module."""
    global _keep_module
    if _keep_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_keep_for_net", HERE / "keep.py")
        with LOADING:
            if _keep_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                here = sys.modules.get(__name__)
                if here is not None and getattr(here, "keep_in_project", None) is keep_in_project:
                    loaded._modules["net"] = here
                _keep_module = loaded
    return _keep_module


def keep_allowed():
    """ValueError unless the administrator's policy lets what is allowed during a run be kept for later starts
    (max_approval_scope always): net show --keep and net allow --keep, checked before anything changes."""
    widest = approvals_module().policy_scope()
    if widest != "always":
        raise ValueError(f"--keep: the administrator's policy approves at most for {widest}, so what was "
                         "allowed during the run is not kept for later starts (nothing was written)")


def own_port(record, ports):
    """As at the start (dsh_web_port, a service's ports): a port of PORTS that the sandbox of RECORD listens on
    itself - DSH's web UI (its session browser reaches it there), a --service - is never relayed from the host: the
    relay's redirect would take the sandbox's 127.0.0.1:PORT, and the browser and the agent would reach the host's
    port instead. ValueError naming what listens there."""
    name = launcher().printable(record.get("run", "?"))
    browser = record.get("browser") if isinstance(record.get("browser"), dict) else {}
    for port in sorted(ports):
        if (browser.get("cdp") or browser.get("bidi")) and port == 9222:  # browser.CDP_PORT
            control = "Chromium's DevTools" if browser.get("cdp") else "its WebDriver BiDi"
            raise ValueError(f"--allow-host-port {port}: the browser's control port ({control}) is there in {name} "
                             "(the agent drives the sandbox's browser through it; a relay would hand the agent the "
                             "host's port instead); another port reaches the host's")
        # Tor Browser's SocksPort: the Tor container's, ready in every Tor start of this version (run.json
        # "tor_browser_socks") and used by Tor Browser - a relay there would take it from Tor Browser.
        tor_browser = record.get("tor_browser_socks") or (browser.get("socks_port", 9150)
                                                         if browser.get("kind") == "torbrowser" else None)
        if tor_browser and port == tor_browser:
            raise ValueError(f"--allow-host-port {port}: Tor Browser's SocksPort is there in {name} (the Tor "
                             "container's, for Tor Browser alone; a relay would take it from Tor Browser); another "
                             "port reaches the host's")
        if record.get("dsh_web_port") == port:
            raise ValueError(f"--allow-host-port {port}: DeepSeek Harness' web UI listens there in {name} (the "
                             "sandbox's own loopback port; a relay would take it from DSH); another port reaches "
                             "the host's")
        for service in record.get("services") or []:
            if isinstance(service, dict) and port in (service.get("ports") or []):
                raise ValueError(f"--allow-host-port {port}: the service {launcher().printable(service.get('name'))} "
                                 f"listens there in {name} (the sandbox's own port); another port reaches the host's")


def new_project_file_note(record):
    """" (a new project file, for AGENT: ...)" when keep_in_project is about to make the project file of the run
    RECORD (there is none yet): a project file is for one agent - another one's start there is refused with "is for
    AGENT" until it is started with --no-config. "" when the file is there (or the run names no workspace)."""
    workspace = record.get("workspace")
    if not workspace:
        return ""
    try:
        if launcher().config_key(Path(workspace) / launcher().CONFIG_NAME).exists():
            return ""
    except (OSError, ValueError):
        return ""
    agent = launcher().printable(str(record.get("agent")))
    return f" (a new project file, for {agent}: another agent starts in this project with --no-config)"


def keep_in_project(record, tokens, write=True, workspaces=(), preview=None, change=None, replace=()):
    """keep_in_project_locked under the trust store's lock: reading the project file, adding to it, writing it and
    trusting the result are one step. Two keeps at once (the app's Allow always on two rows, two terminals, the web
    interface) read the same bytes before: the second write took the first's options away, both said "kept", and the
    first's trust left the second's file "changed since it was trusted" (review 2026-12-05 r4). The lock lies in the
    configuration folder (never in the project's folder, which the agent writes) and is reentrant: trust_config takes
    it too."""
    return trusting(lambda: keep_in_project_locked(record, tokens, write, workspaces, preview, change, replace))


def untrusted(path, undone):
    """The refusal for the project file PATH that is not what you trusted (nothing was UNDONE: kept, taken out); its
    .untrusted is PATH, for the offer (trusting)."""
    error = ValueError(f"{path} is not what you trusted (changed since, or never trusted): review it and run "
                       f"sandbox-ai wizard trust {shlex.quote(str(path))} first; nothing was {undone}")
    error.untrusted = path
    return error


def trusting(work):
    """WORK() under the trust store's lock. Refused for a project file that is not what you trusted (untrusted): on
    a terminal the file is shown and trusted right there (fixes.trust_offered: `sandbox-ai wizard trust PATH`, which
    asks itself - outside the lock, which it takes too), then WORK() once more (dead-end audit r4, Q10)."""
    l = launcher()
    for attempt in (1, 2):
        try:
            with l.settings_lock(l.config_store()):
                return work()
        except ValueError as exc:
            if attempt == 2 or getattr(exc, "untrusted", None) is None or \
                    not fixes_module().trust_offered(exc.untrusted):
                raise


def keep_in_project_locked(record, tokens, write=True, workspaces=(), preview=None, change=None, replace=()):
    """Add TOKENS (options) to the run's project file, WORKSPACE/.sandbox-ai.json, and trust the result: only while
    the file is exactly what you trusted (an agent's change is never trusted along), or a new one for the run's
    agent. Returns (path, [added options]); ValueError otherwise. WRITE False only checks (before the run changes:
    a refused --keep changes nothing; the write checks again). PREVIEW(path, added) is called before the write
    with exactly what it adds. CHANGE(document): another change of the document (an exception rule in its "rules",
    approvals.rule_exception), made in place; it returns what it added ([] for nothing). REPLACE: options of one value
    (--memory, --cpus, --pids) whose value in the file is replaced by the one added, not kept beside it."""
    import hashlib
    l = launcher()
    workspace = record.get("workspace")
    if not workspace:
        raise ValueError("the run does not name its workspace (started by an older sandbox-ai): add the options "
                         "to .sandbox-ai.json yourself, then: sandbox-ai wizard trust FILE")
    # The project file of the run's first workspace (/work), never one of its further workspaces: the one its
    # start read (load_project_config), so that the next start of this project reads what is kept here.
    path = l.config_key(Path(workspace) / l.CONFIG_NAME)
    trusted = l.trusted_configs()
    if path.is_symlink():
        raise ValueError(f"{path} is a symlink; refusing to write through it")
    if path.exists():
        data = l.read_config_bytes(path)
        if trusted.get(str(path)) != hashlib.sha256(data).hexdigest():
            raise untrusted(path, "kept")
        try:
            document = json.loads(data.decode())
        except (ValueError, RecursionError):
            raise ValueError(f"{path}: invalid JSON") from None
        if not isinstance(document, dict) or not isinstance(document.get("options", []), list):
            raise ValueError(f"{path}: not a project configuration")
        if document.get("agent") != record.get("agent"):
            raise ValueError(f"{path} is for {document.get('agent')}, this run is {record.get('agent')}: nothing "
                             "was kept")
    else:
        if str(path) in trusted:
            raise ValueError(f"the trusted {path} is missing: restore it or run sandbox-ai wizard forget "
                             f"{shlex.quote(str(path))} first")
        document = {"version": 1, "agent": record.get("agent"), "options": []}
    if not write:
        return path, []
    options, added = list(document.get("options", [])), []
    listed = list(document.get("workspaces", []))
    for workspace in workspaces:
        if workspace not in listed and workspace != str(record.get("workspace")):
            listed.append(workspace)
            added += ["workspace", workspace]
    if listed:
        document["workspaces"] = listed
    index = 0
    flags_alone = {"--dns"} | {f"--allow-{preset}" for preset in launcher().PRESETS}
    while index < len(tokens):
        flag = tokens[index]
        takes_value = flag not in flags_alone and index + 1 < len(tokens)
        pair = tokens[index:index + 2] if takes_value else [flag]
        present = any(options[i:i + len(pair)] == pair for i in range(len(options)))
        if flag == "--decide" and len(pair) == 2:
            # A start takes the LATER of one key (decide_given): kept again after another value of its key, the one
            # kept now is the last - the earlier ones of the key go, never "already has it" for a pair a later one
            # overrides.
            key = pair[1].partition("=")[0]
            same = [i for i in range(len(options) - 1) if options[i] == "--decide" and
                    str(options[i + 1]).partition("=")[0] == key]
            present = bool(same) and options[same[-1]:same[-1] + 2] == pair
            if same and not present:
                options = [token for i, token in enumerate(options)
                           if not any(i in (j, j + 1) for j in same)]
        if not present:
            if flag in replace:
                kept, skip = [], False
                for i, token in enumerate(options):
                    if skip:
                        skip = False
                    elif token == flag and i + 1 < len(options):
                        skip = True
                    elif not token.startswith(flag + "="):
                        kept.append(token)
                options = kept
            options += pair
            added += pair
        index += len(pair)
    if change is not None:
        added += change(document)
    if not added:
        return path, []
    if preview is not None:
        preview(path, added)
    document["options"] = options
    data = (json.dumps(document, indent=2) + "\n").encode()
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{os.urandom(4).hex()}.tmp")
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    except OSError as exc:
        # (a read-only folder, a full disk, a missing right: it holds for this run only - never "kept" in silence)
        raise ValueError(f"not kept: {l.printable(str(path))} cannot be written ({l.printable(exc.strerror or str(exc))})"
                         f" - what you allowed holds for this run only and is not part of its next start; "
                         f"make the folder writable and keep it again, or add to the file: "
                         f"{l.printable(' '.join(added))}") from None
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
    l.trust_config(path, hashlib.sha256(data).hexdigest())
    return path, added


def drop_from_project(workspace, domain):
    """drop_from_project_locked under the trust store's lock (as keep_in_project: no keep at the same time is lost)."""
    return trusting(lambda: drop_from_project_locked(workspace, domain))


def drop_from_project_locked(workspace, domain):
    """Take --allow-domain DOMAIN (a domain released always from a question: approvals forget PROJECT domain:D) out of
    WORKSPACE/.sandbox-ai.json - below a shared service also its --allow-shared-wildcard '*.DOMAIN' and --allow-host
    DOMAIN - and trust the result: only while the file is exactly what you trusted (as keep_in_project writes it).
    True if it held it; False without a file or without it; ValueError otherwise (nothing changes)."""
    import hashlib
    l = launcher()
    path = l.config_key(Path(workspace) / l.CONFIG_NAME)
    if path.is_symlink():
        raise ValueError(f"{path} is a symlink; refusing to write through it")
    if not path.exists():
        return False
    data = l.read_config_bytes(path)
    if l.trusted_configs().get(str(path)) != hashlib.sha256(data).hexdigest():
        raise untrusted(path, "taken out")
    try:
        document = json.loads(data.decode())
    except (ValueError, RecursionError):
        raise ValueError(f"{path}: invalid JSON") from None
    options = document.get("options") if isinstance(document, dict) else None
    if not isinstance(options, list):
        raise ValueError(f"{path}: not a project configuration")
    shared = any(options[i:i + 2] == ["--allow-shared-wildcard", f"*.{domain}"] for i in range(len(options)))
    pairs = [["--allow-domain", domain], ["--allow-shared-wildcard", f"*.{domain}"]] + \
        ([["--allow-host", domain]] if shared else [])
    kept, index = [], 0
    while index < len(options):
        token = options[index]
        if options[index:index + 2] in pairs:
            index += 2
            continue
        if isinstance(token, str) and any(token == f"{flag}={value}" for flag, value in pairs):
            index += 1
            continue
        kept.append(token)
        index += 1
    if kept == options:
        return False
    document["options"] = kept
    written = (json.dumps(document, indent=2) + "\n").encode()
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{os.urandom(4).hex()}.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(written)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
    l.trust_config(path, hashlib.sha256(written).hexdigest())
    return True


def telemetry_refusal(record, args):
    """ValueError for `net allow` ARGS that would open the telemetry of a run's agent whose telemetry is never
    switchable (Hermes, Qwen Code, DSH, Goose, OpenHands, nanobot, Letta Code) where the run has no connection proxy to refuse it: one of its telemetry
    hosts (also through a wildcard) or a public network (as the start refuses them: the agent's check_telemetry,
    the launcher's check_telemetry_unproxied). With the proxy its rules refuse those hosts whatever is opened."""
    agent = record.get("agent")
    names = launcher().UNSWITCHABLE_TELEMETRY
    if agent not in names or record.get("proxy") is not False:
        return
    module = launcher().load_hermes_module() if agent == "hermes" else launcher().agent_module(agent)
    opened = module.telemetry_hosts_in(getattr(args, "allow_host", None) or [])
    if opened:
        raise ValueError(f"{names[agent]}'s telemetry is always off: {', '.join(opened)} is never opened for "
                         f"{names[agent]}, and this run has no connection proxy to refuse it")
    launcher().check_telemetry_unproxied(argparse.Namespace(
        agent=agent, no_proxy=True, offline=False, allow=list(getattr(args, "allow", None) or []),
        allow_tcp=[tcp_text(a, p) for a, p in tcp_given(getattr(args, "allow_tcp", None))[0]]))


def inside_subnet(record, request):
    """Refuse destinations inside the sandbox's own --subnet/--subnet6 (run.json): they would reach its link,
    gateway or DNS forwarder, not what was meant (the launcher refuses them at the start too)."""
    for value in record.get("subnets") or []:
        own = ipaddress.ip_network(value, strict=False)
        wanted = list(request["nets"]) + list(request["https"]) + [a for a, _ in request["tcp"]]
        for dest in wanted:
            net = ipaddress.ip_network(dest, strict=False)
            if net.version == own.version and net.overlaps(own):
                raise ValueError(f"{dest} lies inside the sandbox's own network {own}; it would not reach that "
                                 "destination")


def own_address_refusal(record, request, given_nets=(), own=None):
    """The refusal (with the restart that gives it, restart_refusal) of an allow of the run RECORD that names an address
    of this computer exactly (OWN, else launcher.host_addresses) - an --allow-net of that one address (GIVEN_NETS: the
    values as typed), an --allow-tcp or --allow-udp pair of REQUEST - where the run's sandbox has that very address:
    Podman's default network on this Linux host (pasta gives the sandbox this computer's own address) without a network
    of its own for that IP version (run.json "subnets", --network, --ip). Its connections there stay inside the
    sandbox, where nothing listens: every port would be refused while the allow said done (the user 2026-12-30:
    "allow-net ... sollte jetzt nicht der ganze host also alle ports erreichbar sein"). A new start with the same
    option gets a network of its own (launcher.own_address_subnets), where pasta makes those connections on this
    computer. None where nothing of that holds."""
    if not isinstance(record, dict) or record.get("backend") != "podman" or record.get("podman_url") or \
            sys.platform != "linux" or launcher().machine_record(record) or record.get("vpn_profile"):
        return None
    try:  # (long names: -o and the other short forms as their options)
        words = launcher().canonical_options([str(word) for word in record.get("start_options") or []])
    except Exception:  # noqa: BLE001 - options not read: as given
        words = [str(word) for word in record.get("start_options") or []]
    if any(word.split("=", 1)[0] in ("--network", "--offline") for word in words):
        return None
    versions = set()
    for value in record.get("subnets") or []:
        with contextlib.suppress(ValueError):
            versions.add(ipaddress.ip_network(str(value), strict=False).version)
    versions |= {4 for word in words if word.split("=", 1)[0] == "--ip"}
    versions |= {6 for word in words if word.split("=", 1)[0] == "--ip6"}
    named = []
    for value in given_nets:
        with contextlib.suppress(ValueError):
            net = ipaddress.ip_network(str(value), strict=False)
            if net.num_addresses == 1:
                named.append((["--allow-net", str(value)], net.network_address))
    for option, key in (("--allow-tcp", "tcp"), ("--allow-udp", "udp")):
        for address, port in request.get(key) or []:
            with contextlib.suppress(ValueError, TypeError):
                ip = ipaddress.ip_address(str(address))
                named.append(([option, f"[{ip}]:{int(port)}" if ip.version == 6 else f"{ip}:{int(port)}"], ip))
    if not named:
        return None
    mine = set()
    for address in (launcher().host_addresses() if own is None else own):
        with contextlib.suppress(ValueError):
            mine.add(ipaddress.ip_address(str(address)))
    hits = [(words_given, ip) for words_given, ip in named if ip in mine and ip.version not in versions]
    if not hits:
        return None
    shown = ", ".join(" ".join(words_given) for words_given, _ in hits)
    address = hits[0][1]
    return restart_refusal(
        f"{shown}: {address} is this computer's own address, which Podman's network gives "
        f"{launcher().printable(record.get('run', '?'))} too - its connections there stay inside the sandbox, where "
        "nothing listens, so every port would stay closed; a new start with it gets a network of its own, where they "
        "reach this computer (its conversation continues)", record,
        [word for words_given, _ in hits for word in words_given])


def relay_main(argv):
    """--internal-relay DIRECTORY PORT PID START: the host end of a relay (start_relay runs it)."""
    if len(argv) != 4:
        print("usage: net.py --internal-relay DIRECTORY PORT PID START", file=sys.stderr)
        return 2
    directory, port, pid, start = argv[0], int(argv[1]), int(argv[2]), int(argv[3])
    if not 1 <= port <= 65535 or not ours(directory):
        return 2
    return serve_relay(directory, port, pid, start)


def change_network(record, args, request, network, ports):
    """The network part of an allow or revoke (PORTS: the host ports relayed); the supervisor's answer. A relay
    started for it is stopped again when the supervisor refuses."""
    # macOS: the supervisor in podman machine's VM connects to the Mac's port itself (runtime.PortRelay
    # upstream); no host relay, whose socket would not cross the VM's shared folders.
    relayed = [] if launcher().machine_record(record) else ports
    if relayed and args.command == "allow":
        for port in relayed:
            start_relay(record, port)  # the host end first: the sandbox's end connects to its socket
    try:
        result = ask(record["directory"], request if network else {"op": "show"})
    except ValueError:
        if relayed and args.command == "allow":
            for port in relayed:
                if port not in (ask(record["directory"], {"op": "show"}).get("host_ports") or []):
                    stop_relay(record, port)
        raise
    if relayed and args.command == "revoke":
        for port in relayed:
            stop_relay(record, port)
    return result


def started_hosts_refusal(record, hosts):
    """The refusal of `net revoke --allow-host HOSTS` for names the run RECORD did not get during the run: what opened
    each at its start (run.json "reach": its options, its project file, an approval "always", its resume) and that it
    stays until the run ends - with the restart without them where the start's own options gave them all (asked
    once on a terminal, code "restart" for the app and the web: `resume START --restart --drop-option
    --allow-host=HOST`). Dead-end round R15: "HOST was not allowed during this run" said nothing of the way."""
    reach = record.get("reach") if isinstance(record.get("reach"), list) else []
    sources = {}
    for entry in reach:
        if isinstance(entry, dict) and entry.get("kind") == "https" and entry.get("what") in hosts:
            sources.setdefault(entry["what"], str(entry.get("source") or ""))
    shown = ", ".join(printable(host) for host in hosts)
    if not sources or set(sources) != set(hosts):
        return ValueError(f"{shown} was not allowed during this run")
    words = {"option": "its options", "project": "its project file", "approved": "an approval \"always\" of the "
             "project", "again": "released again at its resume", "provider": "the agent's provider"}
    why = "; ".join(f"{printable(host)}: {words.get(sources[host], 'its start')}" for host in hosts)
    text = f"{shown} was opened by its start ({why}) and stays open until the run ends"
    if set(sources.values()) == {"option"}:
        return restart_refusal(text + "; a restart without it takes it away (its conversation continues)", record,
                               [word for host in hosts for word in ("--drop-option", f"--allow-host={host}")])
    project = record.get("workspace")
    if set(sources.values()) == {"approved"} and isinstance(project, str) and project:
        if fixes_module().choice_asked(f"forget the approval \"always\" of {shown} for {printable(project)} (its later "
                                       "starts ask again)"):
            failed = [host for host in hosts if fixes_module().run_one(
                ["sandbox-ai", "approvals", "forget", project, host], True)[0] != 0]
            if not failed:
                return ValueError(text + "; its later starts ask again")
        return ValueError(text)
    if set(sources.values()) == {"again"}:
        with contextlib.suppress(Exception):  # noqa: BLE001 - the refusal is what matters
            keep_module().note_released(record, [{"kind": "host", "value": host} for host in hosts], drop=True)
        return ValueError(text + "; its next resume does not release it again")
    return ValueError(text)


# The start options that give what `net revoke` takes back, by the kind of reach() (run.json "reach"): each value as
# (option, its value) - a wildcard *.D is --allow-host *.D, --allow-shared-wildcard *.D or --allow-domain D.
STARTED_OPTIONS = {"wildcard": lambda value: [("--allow-host", value), ("--allow-shared-wildcard", value),
                                              ("--allow-domain", value[2:])],
                   "tcp": lambda value: [("--allow-tcp", value)],
                   "host-port": lambda value: [("--allow-host-port", value)]}


def started_refusal(message, record, kind, values):
    """The refusal MESSAGE of `net revoke` for VALUES (of KIND: "wildcard", "tcp", "host-port") the run RECORD got at its
    start: with the restart without them - `resume START --restart --drop-option OPTION=VALUE ...`, asked once on a
    terminal, code "restart" for the app and the web - where its own options gave each one (run.json "reach" says
    "option", "start_options" holds it); else MESSAGE alone. Dead-end round R25: a host name had that way (R15), a
    wildcard and a TCP target only "it stays until the run ends"."""
    reach = record.get("reach") if isinstance(record.get("reach"), list) else []
    sources = {entry.get("what"): entry.get("source") for entry in reach
               if isinstance(entry, dict) and entry.get("kind") == kind}
    try:
        given = launcher().canonical_options([str(word) for word in record.get("start_options") or []])
    except Exception:  # noqa: BLE001 - the options not read: the refusal alone
        given = []
    pairs = set()
    for index, word in enumerate(given):
        option, equals, value = word.partition("=")
        if equals:
            pairs.add((option, value))
        elif index + 1 < len(given):
            pairs.add((word, given[index + 1]))
    words = []
    for value in values:
        found = next((pair for pair in STARTED_OPTIONS[kind](value) if pair in pairs), None)
        if sources.get(value) != "option" or found is None:
            return ValueError(message)
        words += ["--drop-option", f"{found[0]}={found[1]}"]
    return restart_refusal(message + "; a restart without it takes it away (its conversation continues)", record,
                           words)


def destination_word(made, argv):
    """What `net allow|revoke` says of a destination given as a word ("net allow api example.com": argparse said
    "unrecognized arguments: example.com" under net's usage, cli review R5): the option that gives it, the command
    line with it; None when the words parse."""
    try:
        parsed, extra = made.parse_known_args(argv)
    except SystemExit:
        return None  # (an error of its own: argparse says it)
    words = [word for word in extra if not word.startswith("-")]
    if not words:
        return None
    given = [w for w in [getattr(parsed, "run", None), *words] if w]
    word = next((w for w in given if re.search(r"[.:\[]", w)), words[0])  # (a name with a dot, an address: it)
    option = "--allow-tcp" if re.fullmatch(r"(\d{1,3}(\.\d{1,3}){3}|\[[0-9A-Fa-f:]+\]):\d+", word) else "--allow-host"
    shown = launcher().printable
    rest = [w for w in argv[1:] if w != word]
    return (f"{shown(word)}: a destination is given with {option} (one RUN at most): sandbox-ai net {argv[0]} "
            f"{option} {shown(word)} {' '.join(shown(w) for w in rest)}".rstrip())


def main(argv, out=print, resolver=resolve, brief=False, prog="net", command=None, err=None):
    """BRIEF: an allow or revoke says what it gave or took back, without the table of everything the run was given
    (git-logins give, secrets give: net show and their list --run have it). PROG: the command a refusal names
    ("sandbox-ai PROG: ..."); COMMAND: the one a stopped start's hint is for (STOPPED_HINTS; default net ...). ERR:
    where its refusal goes (default standard error) - a command that calls this one makes it part of its own answer
    (agents add: the app shows no standard error)."""
    if argv[:1] == ["--internal-relay"]:
        return relay_main(argv[1:])
    # The first word names the command (the parser has no option but --help before it): only allow and revoke need
    # their options.
    if argv[:1] == ["peek"]:  # [RUN] [on|off] before or after --part PART (argparse takes no words after it)
        words, options, rest = [], [], iter(argv[1:])
        for word in rest:
            options += [word, next(rest, "")] if word == "--part" else [word] if word.startswith("-") else []
            words += [] if word.startswith("-") else [word]
        argv = ["peek", *words, *options]
    made = parser(lean=argv[:1] in (["list"], ["show"], ["untaint"], ["resume-writes"], ["stop"], ["cut"], ["peek"]))
    if argv[:1] in (["allow"], ["revoke"]) and not any(word in ("-h", "--help") for word in argv):
        said = destination_word(made, argv)
        if said:
            print(f"sandbox-ai net {argv[0]}: {said}", file=sys.stderr)
            return 2
    args = made.parse_args(argv)
    said = None
    if args.command in ("allow", "revoke") and args.json:
        # (one JSON object for a program: what it did, or live_refusal's - the restart or resume that gives it)
        said, printing = [], out
        out = said.append
    if args.command == "peek":  # [RUN] [on|off]
        args.state = args.words.pop() if args.words and args.words[-1] in ("on", "off") else None
        args.run = args.words[0] if len(args.words) == 1 else None
    # --allow-domain D is --allow-host D '*.D' from here on, as at the start (the launcher's expand_domains).
    args.domain_hosts = launcher().expand_domains(args) if getattr(args, "allow_domain", None) else []
    # --allow-shared-wildcard '*.D' is --allow-host '*.D', its risk confirmed (the launcher's expand_shared_wildcards).
    args.shared_confirmed = set()
    if hasattr(args, "allow_host"):
        launcher().expand_shared_wildcards(args)
    try:
        runs = running()
        if args.command == "list":
            if args.json:
                # "cut": the kill switch's mode (None: none); "killswitch": the run has one (sandbox-ai 0.1.94 on).
                out(json.dumps([{"run": name, "name": r.get("name"), "agent": r.get("agent"),
                                 "workspace": r.get("workspace"), "started": r.get("started"),
                                 "session": r.get("session"), "kind": r.get("kind"), "cut": r.get("cut"),
                                 "killswitch": bool(r.get("net_cut"))} for name, r in runs.items()], indent=2))
                return 0
            list_table(runs, out, wide=args.wide)
            return 0
        if args.command == "cut":
            if len(args.words) > (1 if args.all_runs else 2):
                raise ValueError("give [RUN] MODE" if not args.all_runs else "--all-runs takes the MODE alone")
            mode = args.words[-1]
            if mode not in (*CUT_MODES, "off"):
                raise ValueError(f"no kill switch mode {printable(mode)}: remote, local, api, all or off" +
                                 (f" (sandbox-ai net cut [RUN] MODE: the mode comes last, e.g. net cut "
                                  f"{printable(mode)} api)" if len(args.words) == 1 and not args.all_runs else ""))
            if args.all_runs:  # (the app's emergency stop): the orphaned runs too, once the running ones are cut
                return cut_with_orphans(runs, None, mode, orphan_targets, out, every=True, as_json=args.json)
            try:
                record = choose(runs, args.words[0] if len(args.words) == 2 else None, command="net cut")
            except NotRunning as exc:
                orphan = orphan_record(exc.entry)  # its supervisor gone, its sandbox runs on: reached all the same
                if orphan is None:
                    raise
                if mode == "off":
                    raise ValueError(orphaned_text(exc.entry, "net cut off")) from None
                return cut_with_orphans(runs, orphan, mode, [orphan], out, alone=args.only, as_json=args.json)
            return cut_runs(runs, record, mode, out, alone=args.only, as_json=args.json)
        if args.command == "peek" and (len(args.words) > 1 or (args.state is None) != (args.part is None)):
            raise ValueError("give [RUN] [--part agent|artex on|off]" if len(args.words) > 1 or args.state is None
                             else "give the part: --part agent or --part artex")
        try:
            record = choose(runs, args.run, command=command or f"net {args.command}")
        except NotRunning as exc:
            orphan = orphan_record(exc.entry) if args.command == "show" and not (
                getattr(args, "keep", False) or getattr(args, "keep_all", False)) else None
            if orphan is None:
                raise
            return show_orphan(orphan, out, as_json=args.json)  # what it may reach: read where it is kept
        if args.command == "stop":
            if sys.stderr.isatty() and not os.environ.get("SANDBOX_AI_NO_DEPRECATION"):
                print(f"note: sandbox-ai net stop is the older form; sandbox-ai stop "
                      f"{launcher().printable(record.get('name') or record.get('run', args.run))} ends any start "
                      "(also sessions and MCP servers)", file=sys.stderr)
            keep_module().at_stop(record.get("run", args.run), out=out)  # what it got, into its project file
            return stop(record, args.wait, out)
        if args.command == "show":
            if getattr(args, "keep", False) or getattr(args, "keep_all", False):
                keep_allowed()
            result = ask(record["directory"], {"op": "show"})
            show(result, out, names=remembered(record), run=record.get("run", args.run), as_json=args.json,
                 logins=git_logins(record), wildcards=run_wildcards(record), api_keys=added_api_keys(record),
                 variables=given_variables(record), kept=run_kept(record),
                 title=who(record, args.run), started=record.get("reach"), mode=record.get("mode"),
                 from_questions=held_from_questions(record),
                 added_wildcards=[w for w in run_wildcards(record) if w not in (record.get("allow_wildcards") or [])])
            if getattr(args, "keep", False) or getattr(args, "keep_all", False):
                tokens, workspaces, notes = running_options(record, result, everything=args.keep_all)
                said = (lambda line: print(line, file=sys.stderr)) if args.json else out  # the JSON stays JSON
                for note in notes:
                    said(f"note: {launcher().printable(note)}")

                def preview(path, added):
                    said(f"{record.get('run', args.run)}: writing into {launcher().printable(path)}:")
                    pairs, index = [], 0
                    while index < len(added):  # an option alone (--dns, --allow-PRESET) or with its value
                        alone = added[index] == "--dns" or index + 1 >= len(added) or added[index + 1].startswith("--")
                        pairs.append(added[index:index + (1 if alone else 2)])
                        index += len(pairs[-1])
                    for pair in pairs:
                        said(f"  {launcher().printable(' '.join(pair))}")
                made = new_project_file_note(record)
                path, added = keep_in_project(record, tokens, workspaces=workspaces, preview=preview)
                shown_added = " ".join(added)
                said(f"{record.get('run', args.run)}: " + (f"kept in {launcher().printable(path)} (trusted): "
                                                            f"{launcher().printable(shown_added)}{made}" if added else
                                                            f"{launcher().printable(path)} already has it all"))
            return 0
        if args.command == "resume-writes":
            answer = ask(record["directory"], {"op": "resume-writes"})
            was = answer.get("was") if isinstance(answer.get("was"), dict) else None
            out(f"{launcher().printable(record.get('run', args.run))}: " + (
                f"the pause of its writes (until {launcher().printable(str(was.get('until', '?')))}) is lifted: they "
                "are checked again" if was else "its writes were not paused (a pause is lifted all the same)"))
            return 0
        if args.command == "peek":
            answer = ask(record["directory"], {"op": "peek", **({"part": args.part, "on": args.state == "on"}
                                                                 if args.state else {})})
            peek = answer.get("peek") if isinstance(answer.get("peek"), dict) else {}
            if args.json:
                out(json.dumps({"run": record.get("run", args.run), "peek": peek, "changed": bool(answer.get("changed"))}))
                return 0
            shown = ", ".join(f"{'ARTEX' if part == 'artex' else part} {'on' if on else 'off'}"
                              for part, on in peek.items())
            out(f"{launcher().printable(record.get('run', args.run))}: the name before the question: " +
                (shown or "off (every connection is asked about by its address: --address-by-name ask)"))
            return 0
        if args.command == "untaint":
            answer = ask(record["directory"], {"op": "untaint"})
            was = answer.get("was") if isinstance(answer.get("was"), dict) else {}
            out(f"{launcher().printable(record.get('run', args.run))}: " + (
                f"taint taken back ({tainted_text(was)})" if was.get("tainted") else "was not tainted"))
            return 0
        if getattr(args, "git_token_file", None):
            args.git_token_file = named_token_files(args.git_token_file)
        logins = git_requests(args)
        notes = []
        if logins:
            options = sorted({f"--git-token-{kind}" for kind, _ in logins})
            forbidden = [o for o in options if o in (launcher().load_policy().get("forbid") or [])]
            if forbidden:
                raise ValueError(f"{' '.join(forbidden)} is forbidden by the administrator's policy")
            if args.command == "allow":
                # Where each login goes: to the run's connection proxy (no token in the sandbox) wherever it can log
                # in; into the sandbox's session directory (for its Git helper: the agent can read the token) only
                # where it cannot, and only when the human says so.
                shown_run = launcher().printable(record.get("run", args.run))
                for kind, credential in logins:
                    why = proxy_login_refusal(record, credential)
                    credential["where"] = "proxy" if why is None else "sandbox"
                    if why is None:
                        continue
                    if not record.get("runtime_git_tokens"):
                        raise restart_refusal(
                            f"{shown_run} takes no Git login during the run: {why}, and it was started with "
                            "--token-proxy or by a sandbox-ai older than 0.1.37 (no Git helper for one in the "
                            "sandbox); start it again with the --git-token-* option", record,
                            [word for kind in ("env", "file", "secret")
                             for value in getattr(args, f"git_token_{kind}", None) or []
                             for word in (f"--git-token-{kind}", value)])
                    if not getattr(args, "git_token_in_sandbox", False) and not fixes_module().choice_asked(
                            f"{who(record, args.run)} cannot be given the Git login for "
                            f"{printable(credential['url'])} through its connection proxy ({why}): put it into the "
                            "sandbox's session directory instead, where the agent can read the token"):
                        raise ValueError(
                            f"{who(record, args.run)} cannot be given the Git login for {printable(credential['url'])} "
                            f"through its connection proxy: {why}. It can only be put into the sandbox's session "
                            "directory for its Git helper, where the agent can read the token: to give it so, add "
                            "--in-sandbox (sandbox-ai git-logins give ... --in-sandbox; net allow: "
                            "--git-token-in-sandbox); or start it again with the login")
                for kind, credential in logins:
                    if kind == "file":
                        check_token_file(record, credential["file"])
                notes = git_network(args, logins)
        keys = api_key_requests(args, record) if args.api_key else []
        if keys and args.command == "allow":
            # Read every key before anything changes: a missing secret refuses the whole command. Its host is allowed
            # with it (a key for a host the sandbox cannot reach would go nowhere).
            key_entries = launcher().api_key_entries(argparse.Namespace(api_key=args.api_key))
            if len(launcher().RUNTIME.checked_api_keys(key_entries)) != len(key_entries):  # as the supervisor checks
                raise ValueError("--api-key: a key of at most 4096 characters, usable in a header")
            args.allow_host = list(dict.fromkeys(args.allow_host + [host for host, _, _ in keys
                                                                    if host not in remembered(record)]))
        through = vpn_resolver(record) if resolver is resolve else None
        public_only = getattr(args, "public_only", False)
        # A domain released from a question (--allow-domain D, or below a shared service --allow-host D with its
        # --allow-shared-wildcard '*.D') is the agent's choice too: its apex only to public addresses (r4 M3). Any
        # other wildcard is not.
        if public_only and (args.allow_tcp or getattr(args, "allow_udp", None) or args.allow or
                            args.presets or args.dns or
                            args.nameserver or getattr(args, "allow_host_port", None) or logins or args.api_key or
                            not args.allow_host or any(h.startswith("*.") and h[2:] not in args.allow_host
                                                       for h in args.allow_host)):
            raise ValueError("--public-only goes with --allow-host NAME or --allow-domain DOMAIN alone (no other "
                             "wildcard, no other option)")
        # (names alone, --public-only --keep: remembered as approvals; a domain is kept in the project file)
        as_approvals = public_only and not any(h.startswith("*.") for h in args.allow_host)
        chosen = resolve_with(through) if through else resolver
        if args.command == "allow":
            confirm_shared(args)  # --allow-host '*.D' below a shared service: --yes, or asked on a terminal
        apexes = {h[2:] for h in args.allow_host if h.startswith("*.")}
        request, names, hosts = request_for(args, args.command, public_resolver(chosen, notes, apexes) if public_only
                                            else chosen, own=run_own(record) if args.allow_tcp or public_only else (),
                                            opened=launcher().load_approvals_module().open_run(record))
        tls = tls_request(args, record)
        request.update(tls)
        wildcards = request.pop("wildcards", [])
        shared = request.pop("shared_wildcards", [])
        ports = request.get("host_ports", [])
        key_hosts = sorted({host for host, _, _ in keys}) if args.command == "allow" else []
        if key_hosts:
            # The hosts of the keys given (as the start's --api-key: modes._beyond_provider) and their addresses: what
            # a strict mode opens for them alone (runtime.mode_refusal, against the keys its proxy has).
            request["api_key_hosts"] = key_hosts
            request["api_key_https"] = sorted({address for host in key_hosts for address in names.get(host, [])}
                                              | set(launcher().host_networks(key_hosts)))
        network = request["nets"] or request["https"] or request["tcp"] or request.get("udp") or request.get("dns") or \
            hosts or ports or tls or request.get("follow_tcp")
        if request.get("udp") and args.command == "allow" and tor_record(record):
            raise ValueError(f"--allow-udp: {launcher().printable(record.get('run', args.run))} runs behind a Tor profile, "
                             "and Tor carries no UDP at all")
        if not (network or logins or wildcards or keys):
            raise ValueError(f"nothing to {args.command}: give --allow-host, --allow-domain, --allow-tcp, --allow-udp, --allow-net, "
                             "--dns, --allow-host-port, a host set (--allow-github ...), a --git-token-* login, an "
                             "--api-key, --no-inspect or --upstream-ca")
        if ports and args.command == "allow":
            if "--allow-host-port" in (launcher().load_policy().get("forbid") or []):
                raise ValueError("--allow-host-port is forbidden by the administrator's policy")
            web = sorted(set(ports) & set(launcher().web_service_ports()))
            if web:  # as at the start: the web interface controls every sandbox
                raise ValueError(f"--allow-host-port {web[0]}: the web interface (sandbox-ai web) listens there; no "
                                 "sandbox may reach it")
            own_port(record, ports)
            if not record.get("host_relay"):
                raise restart_refusal(f"{launcher().printable(record.get('run', args.run))} cannot relay host ports: it "
                                      "was started by a sandbox-ai older than 0.1.37; start it again with "
                                      "--allow-host-port", record,
                                      [word for port in ports for word in ("--allow-host-port", str(port))])
            if tor_record(record) and not record.get("vpn_bypass_host_ports"):
                # As at the start: a host port lies past Tor (vpn.check_tor_host_ports).
                raise ValueError(f"{launcher().printable(record.get('run', args.run))}: " + launcher().load_vpn_module()
                                 .host_ports_past_tor(sorted(ports), "--vpn", record["vpn_profile"]))
        if args.command == "allow":
            telemetry_refusal(record, args)
            inside_subnet(record, request)
            own = own_address_refusal(record, request, args.allow)
            if own is not None:  # (said with the restart that gives it - never a done that leaves every port closed)
                raise own
            # The run's security mode (run.json): what it refuses at the start stays closed during the run. The
            # supervisor checks it as well.
            own_hosts = [h for h in args.allow_host if h not in args.domain_hosts and h not in shared
                         and h not in key_hosts]
            wanted = (["--allow-shared-wildcard"] if shared else []) + \
                (["--allow"] if args.allow else []) + (["--allow-host"] if own_hosts else []) + \
                (["--allow-domain"] if args.allow_domain else []) + \
                (["--allow-tcp"] if args.allow_tcp else []) + (["--allow-udp"] if request.get("udp") else []) + \
                [f"--allow-{p}" for p in dict.fromkeys(args.presets)] + \
                (["--dns"] if request.get("dns") else []) + (["--allow-host-port"] if ports else []) + \
                (["--api-key"] if keys else []) + (["--no-inspect"] if tls.get("no_inspect") else [])
            refused = launcher().MODES.runtime_refusal(record.get("mode"), wanted, record.get("run", args.run))
            run_mode = record.get("mode") if isinstance(record.get("mode"), dict) else {}
            if not refused and shared and "--allow-shared-wildcard" not in (run_mode.get("refuses") or []):
                # A run whose mode record predates --allow-shared-wildcard: what it stands for, --allow-host, decides.
                refused = launcher().MODES.runtime_refusal(record.get("mode"), ["--allow-host"],
                                                           record.get("run", args.run))
            if not refused and args.domain_hosts:
                # A run whose mode record predates --allow-domain: what it stands for, --allow-host, decides.
                refused = launcher().MODES.runtime_refusal(record.get("mode"), ["--allow-host"],
                                                           record.get("run", args.run))
            if refused:
                raise ValueError(refused)
        if wildcards:
            change_wildcards(record, args.command, wildcards, apply=False, shared=shared,
                             options=restart_pairs(kept_options(args, ports)) if args.command == "allow" else None)
        if args.command == "revoke" and request["tcp"]:
            # A TCP target the run did not get during it - opened by its start (its options, or released again at its
            # resume) - cannot be taken back while it runs: the revoke changed nothing there and said nothing (r5 M2).
            # Refused as a name is; its session does not release it again at its next resume.
            try:
                state = ask(record["directory"], {"op": "show"}) or {}
                # (a supervisor that does not say what it holds: nothing is refused)
                given_now = {(str(a), int(p)) for a, p in state["tcp"]} if isinstance(state.get("tcp"), list) else None
            except (ValueError, OSError, TypeError):
                given_now = None
            started = [tcp_text(a, p) for a, p in request["tcp"]
                       if given_now is not None and (str(a), int(p)) not in given_now]
            if started:
                forgotten = keep_module().note_released(record, [
                    {"kind": "address", "value": value} for value in started], drop=True)
                raise started_refusal(f"{', '.join(started)} was opened by its start (its options, or released again "
                                      "at its resume) and stays open until the run ends" + (
                                          "; its next resume does not release it again" if forgotten else ""),
                                      record, "tcp", started)
        if args.command == "revoke" and ports:
            # A host port the run did not get during it - forwarded by its start (pasta's -T, its --allow-host-port) -
            # is no relay of the supervisor's: the revoke changed nothing there and said nothing while the port stayed
            # reachable (review r2 F3). Refused as a TCP target of the start is, with the restart without it.
            try:
                state = ask(record["directory"], {"op": "show"}) or {}
                relayed = {int(p) for p in state["host_ports"]} if isinstance(state.get("host_ports"), list) else None
            except (ValueError, OSError, TypeError):
                relayed = None
            missing = [port for port in ports if relayed is not None and port not in relayed]
            reach = record.get("reach") if isinstance(record.get("reach"), list) else []
            forwarded = {str(entry.get("what")) for entry in reach
                         if isinstance(entry, dict) and entry.get("kind") == "host-port"}
            started = [str(port) for port in missing if str(port) in forwarded]
            if started:
                forgotten = keep_module().note_released(record, [
                    {"kind": "host-port", "value": value} for value in started], drop=True)
                raise started_refusal(f"host port {', '.join(started)} was forwarded by its start (its options, or "
                                      "released again at its resume) and stays reachable until the run ends" + (
                                          "; its next resume does not release it again" if forgotten else ""),
                                      record, "host-port", started)
            if missing:
                raise ValueError(f"host port {', '.join(map(str, missing))} was not relayed during this run")
        if args.command == "revoke" and hosts:
            # The addresses these names had when they were allowed, minus those another name allowed during
            # the run still needs (a CDN serves many names from one address).
            known = remembered(record)
            missing = [host for host in hosts if host not in known and host not in launcher().HOST_NETWORKS]
            if missing:
                raise started_hosts_refusal(record, missing)
            kept = {a for host, entry in known.items() if host not in hosts for a in entry.get("addresses", [])}
            mine = {a for host in hosts for a in known.get(host, {}).get("addresses", [])}
            request["https"] = sorted((set(request["https"]) | {f"{a}/32" if ":" not in a else f"{a}/128" for a in mine})
                                      - {f"{a}/32" if ":" not in a else f"{a}/128" for a in kept})
        if args.command == "revoke" and request.get("follow_tcp"):
            # --allow-tcp NAME:PORT: the addresses the run pinned for the name (its start's, a net allow's) closed on
            # that port; what it followed to beyond them the supervisor closes (NameFollow.change).
            pinned = launcher().RUNTIME.HostsPins(Path(record["session_dir"]) / "hosts")()
            request["tcp"] += [[a, port] for name, ports in request["follow_tcp"].items() for port in ports
                               for a in pinned.get(name, []) if [a, port] not in request["tcp"]]
        if getattr(args, "keep", False):
            keep_allowed()  # as net show --keep: before anything changes
            if as_approvals:
                if not record.get("workspace"):
                    raise ValueError("the run does not name its workspace (started by an older sandbox-ai): nothing "
                                     "can be remembered for it")
            else:
                keep_in_project(record, [], write=False)  # a --keep that cannot be done changes nothing
        if logins and args.command == "allow":
            # Read every token before anything changes: a missing variable or secret refuses the whole command.
            tokens = {credential["url"]: launcher().git_token_value(credential, kind) for kind, credential in logins}
        if logins and args.command == "revoke":  # refused before anything changes, the network too
            missing = {credential["url"] for _, credential in logins} - {entry["url"] for entry in git_logins(record)}
            if missing:
                raise ValueError(f"no Git login for {', '.join(sorted(missing))} was added during this run")
        name = who(record, args.run)
        # The credentials first, then the network: a login or key that cannot be written changes nothing else, and
        # one written before a network change that fails is put back as it was (restore) - never half of a command.
        restore = []
        try:
            if logins:
                # A login given for a server replaces the one given for it before, wherever that one was (the
                # proxy's, the sandbox's); a revoke takes it from both.
                giving = args.command == "allow"
                urls = {credential["url"] for _, credential in logins}
                inside = [credential for _, credential in logins if giving and credential.get("where") == "sandbox"]
                through = [credential for _, credential in logins if giving and credential.get("where") == "proxy"]
                before = sandbox_git_logins(record)
                if inside or any(entry["url"] in urls for entry in before):
                    file = Path(record["session_dir"]) / launcher().RUNTIME_GIT_TOKENS
                    existed = file.exists()
                    write_git_logins(record, [entry for entry in before if entry["url"] not in urls] + [
                        {"url": credential["url"], "user": credential["user"], "token": tokens[credential["url"]]}
                        for credential in inside])
                    restore.append(lambda: write_git_logins(record, before) if existed else file.unlink())
                    # The agent can read these tokens: the run's secret guard knows them from now on (and no longer
                    # those taken back); put back with the logins when the command fails.
                    register_sandbox_logins(record)
                    restore.append(lambda: register_sandbox_logins(record))
                if proxy_git_file(record) is not None and (through or any(
                        entry["url"] in urls for entry in proxy_git_logins(record))):
                    with git_logins_lock(record):  # read, give and keep as one step: two at once lose no login
                        proxy_before = proxy_git_logins(record)

                        def give_back_logins(previous=proxy_before):
                            with git_logins_lock(record):
                                write_proxy_git_logins(record, previous)
                        # Before the write: the supervisor may have the logins already when the run's own list
                        # cannot be kept (a full disk) - given back as they were then, never left unlisted.
                        restore.append(give_back_logins)
                        write_proxy_git_logins(
                            record, [entry for entry in proxy_before if entry["url"] not in urls] + [
                                {**{key: credential[key] for key in ("url", "user", "host", "port", "loopback")},
                                 "token": tokens[credential["url"]]} for credential in through],
                            options={f"--git-token-{kind}" for kind, _ in logins})
            if keys:
                names_given = {key_name for _, key_name, _ in keys}
                if args.command == "allow":
                    key_entries = [{**entry, "secret": secret}
                                   for entry, (_, _, secret) in zip(key_entries, keys)]
                with api_keys_lock(record):  # read, give and keep as one step: two at once lose no key
                    keys_before = added_api_keys(record)
                    kept_keys = [entry for entry in keys_before if entry["name"] not in names_given]

                    def give_back_keys(previous=keys_before):
                        with api_keys_lock(record):
                            write_api_keys(record, previous)
                    # Before the write: the supervisor may have the keys already when the run's own list cannot be
                    # kept (a full disk) - they are given back as they were then, never left with the proxy unlisted.
                    restore.append(give_back_keys)
                    write_api_keys(record, kept_keys + (key_entries if args.command == "allow" else []))
            result = change_network(record, args, request, network, ports)
            if isinstance(result, dict) and isinstance(result.get("notes"), list):
                # (what the supervisor says of the change: a registry now unopened, which the package guard no longer sees)
                notes.extend(str(note)[:600] for note in result.get("notes")[:8])
            if isinstance(result, dict) and result.get("open_kept"):  # (a run without the proxy: runtime.end_direct)
                notes.append("a connection open now to what was taken back stays open until it ends ("
                             f"{launcher().printable(str(result['open_kept']))[:300]})")
        except BaseException:
            if args.command == "allow":  # (a revoke keeps what it took back: the safe half)
                for undo in reversed(restore):
                    with contextlib.suppress(ValueError, OSError):
                        undo()
            raise
        # What changed, in launcher.log: names and addresses, ports, presets, how many logins and keys (never theirs).
        addresses = {h: " ".join(names.get(h, []) if isinstance(names, dict) else []) or "no address" for h in hosts}
        LOG.info("net", f"{args.command} for {name} (run {record.get('run')}): done: " + "; ".join(part for part in (
            "hosts " + ", ".join(f"{h} ({shown})" for h, shown in addresses.items()) if hosts else "",
            f"wildcards {', '.join(wildcards)}" if wildcards else "",
            f"TCP {', '.join(args.allow_tcp)}" if args.allow_tcp else "",
            f"UDP {', '.join(getattr(args, 'allow_udp', None) or [])}" if getattr(args, "allow_udp", None) else "",
            f"addresses {', '.join(args.allow)}" if args.allow else "",
            f"presets {', '.join(dict.fromkeys(args.presets))}" if args.presets else "",
            f"host ports {', '.join(map(str, ports))}" if ports else "", "DNS" if request.get("dns") else "",
            f"TLS unopened {', '.join(tls['no_inspect'])}" if tls.get("no_inspect") else "",
            f"upstream CA for {', '.join(tls['upstream_ca'])}" if tls.get("upstream_ca") else "",
            f"{len(logins)} Git logins" if logins else "", f"API keys {', '.join(k for _, k, _ in keys)}"
            if keys else "") if part) + (f"; notes: {'; '.join(notes)}" if notes else ""))
        if args.command == "allow":
            update_hosts(record, names)
        elif hosts:
            update_hosts(record, {}, remove=hosts)
        if hosts or args.allow_tcp:  # what `net show --keep` keeps (given.json): you gave it, no approval did
            note_given(record, args.command, hosts, [pair for found in tcp_given(args.allow_tcp) for pair in found])
        if args.command == "revoke" or not getattr(args, "keep", False):
            # Kept with its session at once (a revoke: dropped): its next resume offers it again however the run ends.
            with contextlib.suppress(Exception):  # noqa: BLE001 - what was allowed holds for the run whatever this does
                if keep_module().note_released(record, released_now(args, hosts, wildcards, shared, ports),
                                               drop=args.command == "revoke") is None:
                    out(f"{name}: " + approvals_module().NOT_KEPT)
        if args.command == "revoke" and (hosts or args.allow_tcp or args.allow):
            # The answered questions that gave it are marked taken back: no later end of the run reads them back as
            # given (keep.remember_left trusts approvals/*.done; review 2026-12-21 r1 H1).
            with contextlib.suppress(Exception):  # noqa: BLE001 - the revoke holds whatever this does
                approvals_module().mark_taken_back(record, hosts, args.allow_tcp, args.allow)
        if wildcards:
            now = change_wildcards(record, args.command, wildcards, shared=shared)
            out(f"{name}: host wildcards: {', '.join(now) or 'none'}" + (
                "; the names opened below them stay open for the run (revoke them by name)"
                if args.command == "revoke" else "; each name below them is opened as its connection proves it "
                "(real DNS: HTTPS on port 443; other ports and plain HTTP are asked about)" if real_dns(record)
                else "; each name below them is opened as it is looked up"))
        for _, credential in logins:
            if args.command != "allow":
                out(f"{name}: Git login for {printable(credential['url'])} taken back")
            elif credential.get("where") == "proxy":
                out(f"{name}: Git login for {printable(credential['url'])} (user {printable(credential['user'])}): its "
                    "connection proxy logs in with it on the wire until the run ends (clone, fetch, push; it wins over "
                    "a login the run was started with for that server); the token does not enter the sandbox")
            else:
                out(f"{name}: Git login for {printable(credential['url'])} (user {printable(credential['user'])}): its "
                    "Git logs in with it until the run ends - IN THE SANDBOX: the token is in its session directory, "
                    "where the agent can read it (its connection proxy cannot log in there)")
        for host in tls.get("no_inspect", []):
            out(f"{name}: " + (f"{host}: its TLS passes unopened from now on (new connections; nothing the proxy checks "
                               "sees what goes there)" if args.command == "allow" else
                               f"{host}: its TLS is opened again (new connections)"))
        for host in tls.get("upstream_ca", []):
            out(f"{name}: " + (f"{host}: its certificate is checked against {upstream_names(args, host)} as well as the "
                               "system's CAs (new connections; the file stays on the host)" if args.command == "allow" else
                               f"{host}: no CA of yours is checked for it any more (new connections)"))
        for host, key_name, _ in keys:
            if args.command == "allow":
                out(f"{name}: API key {key_name} for {host}: in the sandbox, "
                    f"export {key_name}={launcher().API_KEY_PLACEHOLDER.format(name=key_name)} (the placeholder; the "
                    "proxy puts the key in on the wire, the agent never sees it)")
            else:
                out(f"{name}: API key {key_name} taken back")
        if not brief:
            show(result, out, names=remembered(record), run=record.get("run"), logins=git_logins(record),
                 wildcards=run_wildcards(record), api_keys=added_api_keys(record), title=name,
                 # (the start's own table is net show's; "started by an older sandbox-ai" only for a run without one)
                 started=() if isinstance(record.get("reach"), list) else None)
        for note in notes:
            out(f"note: {launcher().printable(note)}")
        if args.command == "allow" and (args.dns or args.nameserver):
            # What the human believes after "allow DNS" (user 2026-12-10: "Auflösen freigeben", yet the agent said it
            # did not work): names resolve, nothing else opens - the connection to an address is the next question.
            out(f"{name}: real DNS lookups only: the agent's lookups are answered (each one logged), the addresses they "
                "give stay closed - its connection to one is asked about as any other (sandbox-ai approvals list), or "
                "release the name itself: sandbox-ai net allow --allow-host NAME (HTTPS, port 443)")
        if args.command == "allow":
            for host in args.allow_host:  # (an address as a host: HTTPS alone, as for a name - never silent)
                if re.fullmatch(r"[0-9.]+", host) and len(host.split(".")) == 4 and \
                        all(part.isdigit() and int(part) < 256 for part in host.split(".")):
                    out(f"{name}: note: --allow-host {host} opens HTTPS (port 443) only; every port: --allow-net "
                        f"{host} (one port: --allow-tcp {host}:PORT)")
            options = (" ".join(f"--allow-shared-wildcard {h}" if h in shared else f"--allow-host {h}"
                                for h in args.allow_host if h not in args.domain_hosts)
                       + "".join(f" --allow-domain {d}" for d in dict.fromkeys(launcher().domain_of(v)
                                                                                for v in args.allow_domain))
                       + "".join(f" --allow-{p}" for p in args.presets)
                       + "".join(f" --allow-tcp {v}" for v in args.allow_tcp)
                       + "".join(f" --allow {v}" for v in args.allow)
                       + ("".join(f" --nameserver {v}" for v in args.nameserver) or (" --dns" if args.dns else ""))
                       + "".join(f" --allow-host-port {v}" for v in ports)
                       + "".join(f" --git-token-{kind} {value}" for kind in GIT_KINDS
                                 for value in getattr(args, f"git_token_{kind}", None) or [])
                       + "".join(f" --api-key {value}" for value in args.api_key)
                       + "".join(f" --no-inspect {value}" for value in args.no_inspect)
                       + "".join(f" --upstream-ca {value}" for value in args.upstream_ca)
                       ).strip()
            if getattr(args, "keep", False) and as_approvals:
                # As an answered lookup "always": its public addresses at every later start (remembered_pins).
                for host in hosts:
                    approvals_module().remember(record["workspace"], host=host,
                                                details={"kind": "dns", "verified": "lookup",
                                                         "asked": f"net allow --allow-host {host} --public-only"})
                out(f"{name}: allowed always for this project, its public addresses at every start: "
                    f"{', '.join(hosts)} (sandbox-ai approvals remembered; approvals forget)")
            elif getattr(args, "keep", False):
                made = new_project_file_note(record)
                path, added = keep_in_project(record, kept_options(args, ports))
                if added:
                    out(f"{name}: kept in {launcher().printable(path)} (trusted): {' '.join(added)}{made}")
                else:
                    out(f"{name}: {launcher().printable(path)} already has it")
            elif public_only:
                # (the one result line; how to keep it is a note of what worked: debug mode only - quiet on success)
                out(f"{name}: allowed until the sandbox ends (its public addresses)")
                launcher().LOG.note(f"  add --keep to allow it always for this project, as an approval", out)
            else:
                out(f"{name}: allowed until the sandbox ends")
                launcher().LOG.note(f"  to keep it, start with: {options} (or add --keep: into the project's "
                                    ".sandbox-ai.json)", out)
        if said is not None:
            printing(json.dumps({"ok": True, "output": "\n".join(str(line) for line in said)}))
        return 0
    except (ValueError, OSError) as exc:  # OSError: a run directory or socket gone meanwhile; never a traceback
        where = getattr(exc, "filename", None)
        text = f"{exc.strerror}: {where}" if getattr(exc, "strerror", None) and where else \
            getattr(exc, "strerror", None) or exc
        if said is not None:  # (for a program: the refusal with what gives it - asked there, never here)
            printing(json.dumps({**launcher().live_refusal(exc), "error": launcher().printable(str(text))}))
            return 1
        (err or (lambda line: print(line, file=sys.stderr)))(f"sandbox-ai {prog}: {text}")
        if getattr(exc, "restart", None) and err is None and not getattr(locals().get("args"), "json", False):
            # (only a new start gives it: asked once on a terminal - No first - and that start run right here)
            status = fixes_module().restart_offered(exc)
            if status is not None:
                return status
        return 1
