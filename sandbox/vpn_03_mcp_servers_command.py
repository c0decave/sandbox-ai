# Part 3 of 3 of sandbox/vpn.py: not a module. vpn.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of vpn.py.


# --- MCP servers -------------------------------------------------------------------------------------------------

def mcp_container(server):
    return f"sandbox-ai-vpn-mcp-{server}"


# How an MCP server's network is proven, not only asked for (mcp.server_network decides it):
#   - an image server's VPN container is checked when it is up (bring_up), its ID is handed to the bridge
#     (MCP_VPN_ID), and each connection's container is created by mcp_guard: the VPN container (by that ID) must run
#     with its kill switch in place, the server's container is created - not started - and must name exactly that ID
#     as its network namespace (podman inspect: HostConfig.NetworkMode), else it is removed unstarted; after its start
#     the VPN container is checked once more (the same start, the kill switch), else the server's container is
#     removed. The VPN container's end stops the whole server (mcp_wrapper).
#   - a command server or helper runs in a pod of its own with the VPN container in it (agent_up): after its start
#     check_pod_vpn proves that the VPN container and the server's container share the pod's network namespace
#     (both container:INFRA-ID) and that the kill switch is in place, else the server is stopped (mcp.py).
MCP_VPN_ID = "SANDBOX_AI_MCP_VPN_ID"  # the bridge's environment: the full ID of its VPN container
# The wrapper's and the bridge's environment (= mcp_egress.EGRESS_ENV): the server's egress (JSON: kind, hosts,
# allow_private, allow_tcp, hosts_file) - its VPN container loads the rules (payload "mcp_egress"), each connection
# checks them before the server runs (check_vpn_egress). Not there: a server that reaches no network.
MCP_EGRESS = "SANDBOX_AI_MCP_EGRESS"
GUARD_WAIT = 15  # seconds mcp_guard waits for a server's container to run before it checks the VPN container again
CONTAINER_ID = LazyRegex(r"[0-9a-f]{64}")
# Options of `podman run|create` that choose or widen a container's network; an MCP server's run line has only its
# one --network=container:ID (mcp_guard refuses any other).
NETWORK_OPTIONS = ("--network", "--net", "--pod", "--pod-id-file", "--publish", "-p", "--publish-all", "-P", "--dns",
                   "--dns-option", "--dns-search", "--add-host", "--http-proxy", "--expose", "--network-alias",
                   "--mac-address", "--ip", "--ip6")


def egress_problem(profile, server=None):
    """Why the VPN profile PROFILE cannot be the way out of an MCP server that reaches the network (or None): a
    Tailscale profile without an exit node carries only the tailnet, and everything else would leave from your own
    address (it has no kill switch)."""
    if profile.get("type") == "tailscale" and not (profile.get("tailscale") or {}).get("exit_node"):
        return (f"the VPN profile {profile.get('name')} (Tailscale without an exit node) carries only the tailnet: "
                + (f"MCP server {server}" if server else "an MCP server") + " would reach everything else from your "
                "own address. Give it an exit node (sandbox-ai vpn add ... --tailscale --exit-node HOST)")
    return None


def checked_podman(run, command, timeout=60):
    """COMMAND (a podman call of a VPN check) run with RUN; a podman that does not answer within TIMEOUT seconds or
    cannot be run is a ValueError, as any other failed check: the callers stop what was not proven on ValueError
    (subprocess.TimeoutExpired went past them: a server left running unproven, a traceback)."""
    try:
        return (run or podman_run)(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ValueError(f"podman did not answer within {timeout} s ({' '.join(command[1:4])})") from None
    except OSError as exc:
        raise ValueError(f"podman cannot be run: {exc}") from None


def inspect_fields(podman, refs, fields, run=None):
    """[{field: value}] of the containers REFS (IDs or names), as `podman container inspect` says them; ValueError
    when one is not there."""
    template = "|".join("{{" + field + "}}" for field in fields.values())
    done = checked_podman(run, [*podman, "container", "inspect", "--format", template, *refs])
    lines = (done.stdout or "").strip().splitlines()
    if done.returncode != 0 or len(lines) != len(refs):
        raise ValueError(f"podman cannot inspect {' '.join(refs)}: {(done.stderr or '').strip()[-300:] or 'no answer'}")
    found = []
    for line in lines:
        values = line.split("|")
        if len(values) != len(fields):
            raise ValueError(f"podman's answer for {' '.join(refs)} is not understood")
        found.append(dict(zip(fields, values)))
    return found


VPN_FIELDS = {"id": ".Id", "running": ".State.Running", "started": ".State.StartedAt", "network": ".HostConfig.NetworkMode",
              "profile": 'index .Config.Labels "sandbox-ai.vpn-profile"'}


def check_vpn_container(podman, ref, profile_name=None, run=None, killswitch=True):
    """The VPN container REF (its ID, or its name) as an MCP server may join it: running, of the profile
    PROFILE_NAME where given, with its kill switch in place (vpn_runtime.py killswitch, run in it). Returns its
    inspect fields (VPN_FIELDS: id, started, network, ...); ValueError for anything else - nothing may start in it.
    KILLSWITCH false (a service in an agent's pod behind a Tailscale profile without an exit node, which loads none:
    only the tailnet goes through it) leaves the kill switch unchecked; every MCP path checks it."""
    try:
        state = inspect_fields(podman, [ref], VPN_FIELDS, run)[0]
    except ValueError as exc:
        raise ValueError(f"the VPN container {ref} is not there ({exc})") from None
    if not CONTAINER_ID.fullmatch(state["id"]) or (CONTAINER_ID.fullmatch(ref) and state["id"] != ref):
        raise ValueError(f"the VPN container {ref} is not the one checked (its ID is {state['id'][:12]})")
    if state["running"] != "true":
        raise ValueError(f"the VPN container {ref} does not run")
    if profile_name is not None and state["profile"] != profile_name:
        raise ValueError(f"the container {ref} is not the VPN of the profile {profile_name} (it says "
                         f"{state['profile'] or 'no profile'})")
    if not killswitch:
        return state
    # The table is listed with the container's nft and judged HERE (runtime().killswitch_problem, this version's
    # rules): the runtime file a running container has mounted can be an older one (a bind-mounted file keeps the
    # inode it had when the container started; an update replaces it), which knew no "killswitch" command - every
    # check of such a container failed and restarted its servers again and again.
    done = checked_podman(run, [*podman, "exec", state["id"], "nft", "list", "table", "inet", runtime().TABLE])
    problem = runtime().killswitch_problem(done.stdout if done.returncode == 0 else "")
    if problem is not None:
        detail = (done.stderr or "").strip()[-300:] if done.returncode != 0 else ""
        raise ValueError(f"the kill switch of the VPN container {ref} is not in place: {problem}"
                         + (f" ({detail})" if detail else ""))
    return state


def egress_of(environ):
    """The MCP server's egress from ENVIRON (MCP_EGRESS), or None; ValueError for one that cannot be read."""
    text = environ.get(MCP_EGRESS)
    if not text:
        return None
    try:
        egress = json.loads(text)
    except (ValueError, RecursionError):
        egress = None
    if not isinstance(egress, dict) or egress.get("kind") not in runtime().EGRESS_KINDS:
        raise ValueError(f"the MCP server's egress ({MCP_EGRESS}) is not readable: nothing starts")
    return egress


def check_vpn_egress(podman, ref, kind, run=None):
    """The egress table of an MCP server (vpn_runtime.load_mcp_egress) is in place in the VPN container REF, as KIND
    needs it; ValueError otherwise - the server does not run in its namespace."""
    done = checked_podman(run, [*podman, "exec", ref, "nft", "list", "table", "inet", runtime().EGRESS_TABLE])
    problem = runtime().egress_problem(done.stdout if done.returncode == 0 else "", kind)
    if problem:
        raise ValueError(f"the VPN container {ref[:12]}: {problem}")


def check_pod_vpn(podman, pod, profile_name=None, run=None, member=None, killswitch=True, member_running=True):
    """A command server's (or helper's) pod POD as its launcher made it with --vpn (agent_up): its VPN container
    POD-vpn runs, of PROFILE_NAME, with its kill switch in place, and the server's container POD-agent runs in the
    same network namespace - both name the pod's infra container (container:INFRA-ID). ValueError otherwise.
    MEMBER: another container of the pod to prove so (a service container beside the agent), for POD-agent.
    KILLSWITCH: see check_vpn_container (false only for a service behind a profile that has none). MEMBER_RUNNING
    false: the member is proven before its start (created and initialised: it must not run yet)."""
    done = checked_podman(run, [*podman, "pod", "inspect", "--format", "{{.InfraContainerID}}", pod])
    infra = (done.stdout or "").strip()
    if done.returncode != 0 or not CONTAINER_ID.fullmatch(infra):
        raise ValueError(f"the pod {pod} is not there or has no infra container: "
                         f"{(done.stderr or '').strip()[-300:] or infra or 'no answer'}")
    vpn = check_vpn_container(podman, container_name(pod), profile_name, run, killswitch)
    member = member or f"{pod}-agent"
    server = inspect_fields(podman, [member], VPN_FIELDS, run)[0]
    if server["running"] != ("true" if member_running else "false"):
        raise ValueError(f"the container {member} does not run" if member_running else
                         f"the container {member} runs already, before it was checked")
    expected = f"container:{infra}"
    for what, state in (("VPN container", vpn), ("server's container", server)):
        if state["network"] != expected:
            raise ValueError(f"the {what} of {pod} is not in the pod's network namespace (its network is "
                             f"{state['network'] or 'none said'}, not {expected})")
    return {"infra": infra, "vpn": vpn["id"], "server": server["id"]}


def guarded_options(command, name):
    """The options of an MCP server's podman run line COMMAND ([podman, run, OPTION..., IMAGE]) with its one network
    option: exactly --network=container:NAME, and nothing else that chooses or widens a network (NETWORK_OPTIONS).
    Returns (podman, options, image, index of that option); ValueError otherwise."""
    try:
        at = command.index("run")
    except ValueError:
        raise ValueError("an MCP server's command must be a podman run line") from None
    podman, options, image = command[:at], command[at + 1:-1], command[-1:]
    if not podman or Path(podman[0]).name != "podman" or not image or image[0].startswith("-"):
        raise ValueError("an MCP server's command must be a podman run line ending in its image")
    wanted = f"--network=container:{name}"
    indexes = []
    for index, token in enumerate(options):
        if not token.startswith("-"):
            raise ValueError(f"an MCP server's run line takes every option as --NAME=VALUE ({token!r})")
        option = token.split("=", 1)[0]
        if option in NETWORK_OPTIONS:
            if token != wanted:
                raise ValueError(f"an MCP server behind a VPN runs with exactly {wanted}, not {token}")
            indexes.append(index)
    if len(indexes) != 1:
        raise ValueError(f"an MCP server behind a VPN runs with exactly one {wanted}")
    return podman, options, image[0], indexes[0]


def mcp_guard(name, command, environ=None, run=None, popen=None, say=None):
    """--internal-mcp-guard NAME -- COMMAND: one connection's container of an MCP image server behind the VPN
    container NAME, fail-closed (see MCP_VPN_ID above). COMMAND is its podman run line with --network=container:NAME
    (guarded_options). Returns the server's exit status; ValueError when anything is not as checked (no container
    of it is left behind then)."""
    environ = os.environ if environ is None else environ
    run = run or podman_run
    say = say or (lambda text: print(f"sandbox-ai mcp: vpn: {text}", file=sys.stderr, flush=True))
    vpn_id = environ.get(MCP_VPN_ID, "")
    if not CONTAINER_ID.fullmatch(vpn_id):
        raise ValueError(f"no VPN container was handed to this MCP server ({MCP_VPN_ID}): nothing starts")
    podman, options, image, at = guarded_options(command, name)
    egress = egress_of(environ)

    def leave(signum, _frame):  # stopped before the server runs: the finally below removes what was created
        raise SystemExit(128 + signum)
    signals = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
    previous = {sig: signal.getsignal(sig) for sig in signals}
    with contextlib.suppress(ValueError):  # (not the main thread: tests)
        for sig in signals:
            signal.signal(sig, leave)
    try:
        return guarded_start(podman, options, image, at, vpn_id, run, popen, say, egress)
    finally:
        with contextlib.suppress(ValueError, TypeError):
            for sig, handler in previous.items():
                signal.signal(sig, handler)


def guarded_start(podman, options, image, at, vpn_id, run, popen, say, egress=None):
    """mcp_guard once the run line is checked: the VPN container checked (with EGRESS, the server's egress rules in
    it too), the server's container created in its namespace, inspected, started, the VPN container checked again;
    removed at the end, whatever happened."""
    before = check_vpn_container(podman, vpn_id, run=run)
    if egress is not None:
        try:
            check_vpn_egress(podman, vpn_id, egress["kind"], run)
        except ValueError as exc:
            say(f"MCP server refused: {exc}")
            raise
    options = [*options[:at], f"--network=container:{vpn_id}", *options[at + 1:]]
    created = run([*podman, "create", *options, image], capture_output=True, text=True, timeout=120)
    server = ((created.stdout or "").strip().splitlines() or [""])[-1]
    if created.returncode != 0 or not CONTAINER_ID.fullmatch(server):
        raise ValueError(f"podman create failed: {(created.stderr or '').strip()[-300:] or server or 'no answer'}")
    process, started, watch = None, [False], None
    session = egress is not None and egress.get("kind") == "session"

    def remove():
        run([*podman, "rm", "--force", "--time", "0", server], capture_output=True, timeout=60)
    try:
        network = inspect_fields(podman, [server], {"network": ".HostConfig.NetworkMode"}, run)[0]["network"]
        if network != f"container:{vpn_id}":
            raise ValueError(f"the server's container would run in the network {network!r}, not in its VPN "
                             f"container's (container:{vpn_id[:12]}): removed unstarted")
        if session:
            # An egress-all server of its session: its lookups go to the stub of this watch (the VPN container's
            # table redirects them to 127.0.0.1:53), whose questions the session's gate answers - looked up through
            # the tunnel, asked where the session does not allow them. Up before the server looks anything up.
            watch = started_watch(podman, vpn_id, egress, popen, session=True)
            if watch is None or not watch.dns:
                raise ValueError("the DNS stub of the server's VPN container did not start: removed unstarted")
        process = (popen or subprocess.Popen)([*podman, "start", "--attach", "--interactive", server])
        forward = lambda signum, _frame: process.send_signal(signum)  # noqa: E731  (podman proxies it on)
        with contextlib.suppress(ValueError):  # (not the main thread: tests)
            for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                signal.signal(sig, forward)
        # Once it runs (or within a few seconds), its VPN container again: the same start, the kill switch in place.
        deadline = time.monotonic() + GUARD_WAIT
        while process.poll() is None and time.monotonic() < deadline:
            with contextlib.suppress(ValueError):
                if inspect_fields(podman, [server], {"running": ".State.Running"}, run)[0]["running"] == "true":
                    started[0] = True
                    break
            time.sleep(0.1)
        after = check_vpn_container(podman, vpn_id, run=run)
        if after["started"] != before["started"]:
            raise ValueError(f"the VPN container {vpn_id[:12]} was started again meanwhile (a namespace without "
                             "its tunnel): the server is stopped")
        if egress is not None and egress.get("log") and not session:
            # What its rules refuse in the VPN container's namespace, logged; what you release while it runs, opened
            # there (mcp_egress.Watch; the names looked up through the tunnel, never past it).
            watch = started_watch(podman, vpn_id, egress, popen)
        return process.wait()
    except BaseException as exc:
        if process is not None and process.poll() is None:
            process.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(timeout=10)
        if isinstance(exc, ValueError):
            # Once it ran, a VPN container gone meanwhile ended it (said as the wrapper says it); before, refused.
            say(f"{exc}: MCP server stopped" if started[0] else f"MCP server refused: {exc}")
        raise
    finally:
        if watch is not None:
            watch.close()
        remove()


def started_watch(podman, vpn_id, egress, popen, session=False):
    """The watch (mcp_egress.Watch) of one connection's egress rules in the VPN container VPN_ID: what they refuse
    logged, what you release opened, the names looked up through the tunnel, never past it. SESSION (an egress-all
    server of its session): with the DNS stub on 127.0.0.1:53 there and the session's gate that answers it."""
    module = egress_watch_module()
    lookup = lambda name, _port: resolver_for_run({"vpn_container": vpn_id})(name)  # noqa: E731
    command = [*podman, "exec", "-i", vpn_id, "/usr/bin/python3", "-I", "/vpn/vpn_runtime.py", "egress-watch",
               *(["--dns-gate", "--dns-local"] if session else [])]
    if not session:
        return module.Watch.started(egress, command, popen=popen, lookup=lookup)
    return module.Watch.started(egress, command, popen=popen, lookup=lookup, gate=module.session_gate(egress, lookup),
                                cut=module.cut_source(egress))


_egress_watch = None


def egress_watch_module():
    """mcp_egress.py (its Watch of a connection's egress rules), loaded once."""
    global _egress_watch
    if _egress_watch is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_egress_for_vpn", HERE / "mcp_egress.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _egress_watch = module
    return _egress_watch


def mcp_wrapper(profile_name, container, owner, command, lent_by=None):
    """--internal-mcp-vpn: the VPN container of an MCP image server (its own network namespace), checked, then the
    server's bridge, whose connections' containers join that namespace (mcp_guard: by the container's ID, checked).
    The tunnel lives as long as the bridge; a failed check stops the server, and so does the end of the VPN
    container. LENT_BY (--internal-mcp-borrow): the VPN container borrows the tunnel of that run (its start's, which
    holds the profile: no lock here, no second tunnel of the key); the run's end ends it, and the server with it."""
    profile = load_profile(profile_name)
    problem = egress_problem(profile)
    if problem:
        raise ValueError(problem)
    egress = egress_of(os.environ)
    names = [runtime().egress_host(host)[0] for host in egress.get("hosts") or []] \
        if egress is not None and egress["kind"] in runtime().EGRESS_PINNED_KINDS else []
    if lent_by is not None and not lends(profile):
        raise ValueError(f"the VPN profile {profile_name} ({profile['type']}) is not lent: the server brings up a "
                         "tunnel of its own")
    podman = ["podman"]
    # One line per message: the log reader (mcp.py --internal-log) takes lines that start with the relay's
    # markers as its records, and a message can carry what the VPN's server sent.
    say = lambda text: print("sandbox-ai mcp: vpn: " + launcher().printable(text).replace("\n", "\\n"),  # noqa: E731
                             file=sys.stderr, flush=True)
    found = podman_run([*podman, "container", "inspect", "--format", "{{json .Config.Labels}}", container],
                       capture_output=True, text=True)
    if found.returncode == 0:
        try:
            labels = json.loads(found.stdout.strip() or "null") or {}
        except (ValueError, RecursionError):
            labels = {}
        if not isinstance(labels, dict) or labels.get("sandbox-ai.vpn-owner") != owner:
            raise ValueError(f"a container named {container} exists and was not created here")
        podman_run([*podman, "rm", "--force", "--time", "0", container], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    held = contextlib.nullcontext() if lent_by is not None else \
        profile_lock(profile, f"the MCP server {container.removeprefix('sandbox-ai-vpn-mcp-')}", say)
    with held:
        network = launcher().POD_NETWORK
        # (this host's Podman: on macOS podman machine's VM, where the start's lender has its socket in a volume)
        lend = ("borrower", check_run(lent_by), sys.platform == "darwin") if lent_by is not None else None
        tunnel, ready, _ = bring_up(profile, container_command(podman, container, profile, network=network,
                                                               labels=[f"sandbox-ai.vpn-owner={owner}"], lend=lend),
                                    sorted(set(names)), say, mcp=True, borrow=lent_by, egress=egress)
        child = None
        try:
            # Its ID, checked as each connection checks it: the bridge's containers join this container, not
            # whatever has its name later.
            checked = check_vpn_container(podman, container, profile["name"])
            if egress is not None:
                mcp_egress_ready(podman, checked["id"], egress, ready, say)
            child = subprocess.Popen(command, env={**os.environ, MCP_VPN_ID: checked["id"]})
            stop = lambda signum, _frame: child.send_signal(signum)  # noqa: E731
            for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                signal.signal(sig, stop)
            server = argparse.Namespace(log_dir=None, run_id=None, vpn_check=None)  # a leak stops the server

            def end(why):
                if child.poll() is None:  # (not when the server ended first and the tunnel follows it)
                    say(f"{why}: MCP server stopped")
                    child.terminate()

            def follow(event):
                if event.get("event") == "down":
                    # The kill switch keeps everything in; the server has no way out left: it ends.
                    end(f"the tunnel went down ({event.get('message')})")
                elif event.get("event") == "recheck":
                    rechecked(server, profile, ready, event, say, stop=child.terminate)
            tunnel.follow(follow, on_end=lambda: end("the VPN container ended"))
            return child.wait()
        finally:
            if child and child.poll() is None:
                child.terminate()
            tunnel.close()
            podman_run([*podman, "rm", "--force", "--time", "0", container], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)


def mcp_egress_ready(podman, vpn_id, egress, ready, say, run=None):
    """The VPN container VPN_ID of an MCP server came up with the server's EGRESS rules (its ready event says so, its
    table is there); an allowlist server's /etc/hosts written from the hosts it pinned through the tunnel. ValueError
    otherwise: the server does not start."""
    said = (ready.get("tunnel") or {}).get("egress")
    if not isinstance(said, dict) or said.get("kind") != egress["kind"]:
        raise ValueError("the VPN container did not load the MCP server's egress rules (an older runtime?): "
                         "the server does not start")
    check_vpn_egress(podman, vpn_id, egress["kind"], run)
    for line in said.get("dropped") or []:
        say(f"not pinned (a private address, refused): {line}" if egress["kind"] == "hosts" else
            f"not pinned (a cloud's metadata service, refused): {line}")
    if egress["kind"] in runtime().EGRESS_PINNED_KINDS:
        names = said.get("pins") if isinstance(said.get("pins"), dict) else {}
        path = Path(egress["hosts_file"])
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{os.getpid()}")
        temporary.write_text(runtime().egress_hosts_file({
            str(name): [str(ipaddress.ip_address(address)) for address in addresses]
            for name, addresses in names.items() if runtime().EGRESS_HOST.fullmatch(f"{name}:1")}))
        temporary.chmod(0o644)
        os.replace(temporary, path)


# --- sandbox-ai vpn ----------------------------------------------------------------------------------------------

def store_secret(name, value):
    secret_store().store().set(name, value)


def drop_secrets(profile):
    store = secret_store()
    names = set()
    if profile["type"] == "wireguard":
        names.add(profile["wireguard"]["private_key_secret"])
        names.update((profile["wireguard"].get("preshared_key_secrets") or {}).values())
    if profile["type"] == "openvpn" and profile["openvpn"].get("auth_secret_owned"):
        names.add(profile["openvpn"]["auth_secret"])
    if profile["type"] == "tor" and profile["tor"].get("bridges_secret_owned"):
        names.add(profile["tor"]["bridges_secret"])
    for name in names:
        with contextlib.suppress(ValueError, OSError, subprocess.SubprocessError):
            store.store().delete(name)
            store.FileStore().delete(name)


def new_profile(args, kind, **fields):
    profile = {"version": 1, "name": args.name, "type": kind, "provider": args.provider,
               "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **fields}
    if args.dns:
        profile["dns"] = [str(ipaddress.ip_address(v)) for v in args.dns]
    if args.check_url or args.no_dns_probe:
        profile["checks"] = {**({"urls": [check_url(u) for u in args.check_url]} if args.check_url else {}),
                             **({"dns_probe": None} if args.no_dns_probe else {})}
    return profile


def read_configuration(path, what):
    """The text of the configuration file PATH (WHAT: its kind, for the message); ValueError says why it is none."""
    path = Path(path).expanduser()
    try:
        return path.read_bytes()[:FILE_LIMIT + 1].decode("utf-8")
    except IsADirectoryError:
        raise ValueError(f"{path} is a directory, not a {what} file") from None
    except UnicodeDecodeError:
        raise ValueError(f"{path} is not a {what} file (not text)") from None
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc.strerror or exc}") from None


def need_podman(podman):
    """ValueError when the Podman of PODMAN (its argv) is not installed here (not for a remote engine's client)."""
    if podman and podman[0] == "podman" and "--remote" not in podman and not shutil.which("podman"):
        # (named with its package line - fixes.tool_fix - instead of "sandbox-ai doctor says what to install")
        fixes_module().need_tools(["podman"], "Podman is not installed here; this needs it", about="sandbox-ai vpn")


def add_wireguard(args, out):
    text = read_configuration(args.wireguard, "WireGuard (wg-quick)")
    wireguard, values, notes = parse_wireguard(text)
    wireguard["private_key_secret"] = secret_name(args.name, "KEY")
    wireguard["preshared_key_secrets"] = {index: secret_name(args.name, f"PSK{index}")
                                          for index in values["preshared_keys"]}
    dns = wireguard.pop("dns")
    profile = new_profile(args, "wireguard", wireguard=wireguard, public_key=public_key(values["private_key"]))
    profile.setdefault("dns", dns)
    if not profile["provider"]:
        profile["provider"] = "mullvad" if "10.64.0.1" in dns else "proton" if "10.2.0.1" in dns else None
    store_secret(wireguard["private_key_secret"], values["private_key"])
    for index, value in values["preshared_keys"].items():
        store_secret(wireguard["preshared_key_secrets"][index], value)
    for note in notes:
        out(f"note: {note}")
    out(f"the keys are kept in sandbox-ai secrets ({wireguard['private_key_secret']}); you can delete "
        f"{args.wireguard} now")
    return profile


def add_openvpn(args, out):
    path = Path(args.openvpn).expanduser()
    try:
        data = path.read_bytes()
    except IsADirectoryError:
        raise ValueError(f"{path} is a directory, not an OpenVPN (.ovpn) file") from None
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc.strerror or exc}") from None
    if len(data) > FILE_LIMIT:
        raise ValueError(f"{path} is larger than {FILE_LIMIT >> 20} MiB")
    config, info, credentials, notes = parse_openvpn(data.decode("utf-8", "replace"), path.parent)
    auth_secret, owned = args.auth_secret, False
    if credentials and not auth_secret:
        if len(credentials) != 2:
            raise ValueError("auth-user-pass: expected a user name and a password")
        auth_secret, owned = secret_name(args.name, "AUTH"), True
    if info["auth"] and not auth_secret:
        raise ValueError("the configuration asks for a user name and password: keep them as USER:PASSWORD with "
                         "`sandbox-ai secrets set NAME` and add --auth-secret NAME")
    if auth_secret:
        secret_store().check_name(auth_secret)
    # The configuration holds the client's key: sealed with the secret store's key, as a secret is kept (a store
    # without a primary password asks for one on a terminal, else says how; SANDBOX_AI_SECRETS_PLAIN=1: plain).
    config_file = f"{args.name}.ovpn"
    store = secret_store()
    private_dir(profiles_dir())
    store.write_file(profiles_dir() / config_file, f"vpn/{config_file}", config.encode())
    if owned:
        try:
            store_secret(auth_secret, f"{credentials[0]}:{credentials[1]}")
        except BaseException:
            store.wipe_file(profiles_dir() / config_file)
            raise
        out(f"note: the user name and password were moved to sandbox-ai secrets ({auth_secret})")
    for note in notes:
        out(f"note: {note}")
    return new_profile(args, "openvpn", openvpn={
        "config_file": config_file, "remotes": info["remotes"], "auth": info["auth"], "auth_secret": auth_secret,
        "auth_secret_owned": owned, "full": not args.split}, **({"dns": info["dns"]} if info["dns"] and not args.dns
                                                                  else {}))


def add_mullvad(args, out, client=None, prompt=getpass.getpass):
    client = client or Mullvad()
    account = read_account(args.account_secret, prompt)
    private = generate_private_key()
    relays, gateways = client.relays()
    relay = choose_relay(relays, args.location)
    token = client.token(account)
    device = client.create_device(token, public_key(private))
    ipv6 = not args.no_ipv6
    addresses = [a for a in device["addresses"] if ipv6 or ipaddress.ip_interface(a).version == 4]
    dns = [gateways.get("ipv4") or MULLVAD_DNS[0]] + ([gateways.get("ipv6") or MULLVAD_DNS[1]] if ipv6 else [])
    endpoint = relay["ipv6"] if args.endpoint_ipv6 and relay.get("ipv6") else relay["ipv4"]
    wireguard = {"addresses": addresses, "mtu": None, "listen_port": None,
                 "private_key_secret": secret_name(args.name, "KEY"), "preshared_key_secrets": {},
                 "peers": [{"public_key": relay["public_key"], "allowed_ips": ["0.0.0.0/0"] + (["::/0"] if ipv6 else []),
                            "endpoint": {"host": endpoint, "port": MULLVAD_PORT}, "keepalive": None,
                            "preshared": False}]}
    args.provider = "mullvad"
    profile = new_profile(args, "wireguard", wireguard=wireguard, public_key=public_key(private),
                          mullvad={"device": device["name"], "device_id": device["id"], "relay": relay["hostname"],
                                   "location": relay["location"], "account_secret": args.account_secret})
    profile.setdefault("dns", dns)
    store_secret(wireguard["private_key_secret"], private)
    out(f"Mullvad device {device['name'] or device['id']} registered; relay {relay['hostname']} ({relay['location']})")
    return profile


def profile_users(name, run=None):
    """What uses profile NAME now: the running containers labelled with it (sandbox-ai.vpn-profile, 0.1.92 or newer:
    agents, MCP servers, runs whose launcher is gone) and the running sandboxes whose run.json names it."""
    found = set()
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        done = (run or podman_run)(["podman", "ps", "--filter", f"label=sandbox-ai.vpn-profile={name}", "--format",
                                    "{{.Names}}"], capture_output=True, text=True, timeout=30)
        if done.returncode == 0:
            found |= {line.strip() for line in done.stdout.splitlines() if line.strip()}
    try:
        spec = importlib.util.spec_from_file_location("sandbox_net_for_vpn", HERE / "net.py")
        net = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(net)
        runs = net.running()
    except Exception:  # noqa: BLE001 - nothing known: nothing refused
        runs = {}
    found |= {str(record.get("name") or run_id) for run_id, record in runs.items()
              if isinstance(record, dict) and record.get("vpn_profile") == name}
    return sorted(found)


def rotate(name, account_secret=None, out=print, client=None, prompt=getpass.getpass, in_use=None):
    """sandbox-ai vpn rotate NAME: a Mullvad profile's device gets a new WireGuard key (the old one stops working at
    Mullvad at once); the new private key replaces the old in sandbox-ai secrets, the profile takes the device's
    addresses. Not while a sandbox uses the profile."""
    profile = load_profile(name)
    mullvad = profile.get("mullvad") or {}
    if profile["type"] != "wireguard" or profile.get("provider") != "mullvad" or not mullvad.get("device_id"):
        hint = {"wireguard": "a new key comes from its provider's site (then: sandbox-ai vpn add NAME --wireguard FILE "
                             "--force)",
                "openvpn": "a new configuration comes from its provider (then: sandbox-ai vpn add NAME --openvpn FILE "
                           "--force)",
                "tailscale": "Tailscale renews its node key itself (tailscale up, or a new auth key)",
                "tor": "Tor has no key to rotate"}.get(profile["type"], "")
        raise ValueError(f"{name} is not a Mullvad profile: only those get a new key here; {hint}")
    using = (in_use or profile_users)(name)
    if using:
        raise ValueError(f"{name} is in use by {', '.join(using)}: a new key would cut its tunnel at once; rotate it "
                         "when they have ended")
    client = client or Mullvad()
    with profile_lock(profile, "sandbox-ai vpn rotate"):
        account = read_account(account_secret or mullvad.get("account_secret"), prompt)
        private = generate_private_key()
        token = client.token(account)
        addresses = client.rotate_key(token, mullvad["device_id"], public_key(private))
        ipv6 = any(ipaddress.ip_interface(a).version == 6 for a in profile["wireguard"].get("addresses") or [])
        try:
            store_secret(profile["wireguard"]["private_key_secret"], private)
        except Exception as exc:  # noqa: BLE001 - the old key is void at Mullvad already: say what to do
            raise ValueError(f"Mullvad took the new key, but it could not be kept ({exc}): the profile cannot "
                             f"connect until it is added again (sandbox-ai vpn add {name} --mullvad --force)") from None
        addresses = [a for a in addresses if ipv6 or ipaddress.ip_interface(a).version == 4]
        if addresses:
            profile["wireguard"]["addresses"] = addresses
        else:
            out(f"note: Mullvad sent no readable tunnel address; {name} keeps its addresses "
                f"({', '.join(profile['wireguard'].get('addresses') or [])})")
        profile["public_key"] = public_key(private)
        profile["rotated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        save_profile(profile)
    out(f"{name}: new WireGuard key for Mullvad device {mullvad.get('device') or mullvad['device_id']}; "
        f"addresses {', '.join(profile['wireguard']['addresses'])}")
    return 0


def add_tailscale(args, out):
    if args.auth_key_secret:
        secret_store().check_name(args.auth_key_secret)
    if args.exit_node and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:-]{0,252}", args.exit_node):
        raise ValueError("--exit-node expects a node name or tailnet address")
    if args.login_server:
        parts = urllib.parse.urlsplit(args.login_server)
        if parts.scheme != "https" or not parts.hostname or parts.username:
            raise ValueError("--login-server expects an https URL (Headscale, for one)")
    hostname = args.hostname or f"sandbox-ai-{args.name}".lower().replace("_", "-")
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", hostname):
        raise ValueError("--hostname: letters, digits and '-'")
    allow = [str(ipaddress.ip_network(n, strict=False)) for n in (args.tailnet_allow or runtime().TAILNET)]
    if args.ephemeral and not args.auth_key_secret:
        raise ValueError("--ephemeral needs --auth-key-secret: an ephemeral node logs in anew at every start")
    profile = new_profile(args, "tailscale", tailscale={
        "auth_key_secret": args.auth_key_secret, "exit_node": args.exit_node, "login_server": args.login_server,
        "hostname": hostname, "ephemeral": bool(args.ephemeral), "tailnet_allow": allow})
    profile["provider"] = args.provider or ("headscale" if args.login_server else "tailscale")
    if not args.auth_key_secret:
        out("note: no auth key: the first start shows a login URL")
    return profile


def add_tor(args, out):
    """A Tor profile: bridges (obfs4 or plain lines) from a private file, kept in sandbox-ai secrets, or from a
    secret of yours; exit countries; a SocksPort on the sandbox's loopback only with --socks."""
    rt = runtime()
    if args.dns:
        raise ValueError("--dns: a Tor profile resolves through tor's own DNSPort (the exits look the names up)")
    countries = rt.exit_countries([c.strip() for c in args.exit_country.split(",")] if args.exit_country else [])
    text, secret, owned = None, args.bridge_secret, False
    if args.bridges:
        text = read_private(Path(args.bridges).expanduser(), 64 << 10)
    elif secret:
        store = secret_store()
        store.check_name(secret)
        text = store.get(secret)
        if text is None:
            raise ValueError(f"no secret {secret}; keep the bridge lines with: sandbox-ai secrets set {secret}")
    bridges = rt.parse_bridges(text) if text is not None else []
    if text is not None and not bridges:
        raise ValueError("no bridge line found (obfs4 IP:PORT FINGERPRINT cert=... iat-mode=N)")
    if args.bridges:
        secret, owned = secret_name(args.name, "BRIDGES"), True
        store_secret(secret, "".join(rt.bridge_line(bridge) + "\n" for bridge in bridges))
        out(f"note: the bridge lines are kept in sandbox-ai secrets ({secret}); you can delete {args.bridges} now")
    profile = new_profile(args, "tor", tor={
        "bridges": len(bridges), "bridges_secret": secret, "bridges_secret_owned": owned,
        "transports": sorted({b["transport"] or "plain" for b in bridges}), "exit_country": countries,
        "socks": bool(args.socks), **bootstrap_options(args)})
    profile["provider"] = args.provider or "tor"
    if args.socks:
        out(f"note: 127.0.0.1:{rt.TOR_SOCKS_PORT} in the sandbox is Tor's SocksPort: what goes through it passes the "
            "connection proxy by (its allow-list, approvals and connection log)")
    return profile


BOOTSTRAP_OPTIONS = ("bootstrap_timeout", "bootstrap_attempts", "bootstrap_stall")


def bootstrap_options(args):
    """A Tor profile's bootstrap settings given as options (--bootstrap-timeout, --bootstrap-attempts,
    --bootstrap-stall), checked against their limits (vpn_runtime.bootstrap_settings)."""
    given = {key: getattr(args, key, None) for key in BOOTSTRAP_OPTIONS if getattr(args, key, None) is not None}
    try:
        runtime().bootstrap_settings(given)
    except ValueError as exc:
        raise ValueError(str(exc).replace("Tor's bootstrap_", "--bootstrap-")) from None
    return given


SET_OPTIONS = ("provider", "auth_secret", "account_secret", "auth_key_secret", "exit_node", "login_server",
               "hostname", "exit_country")
SET_TYPES = {"auth_secret": "an OpenVPN", "auth_key_secret": "a Tailscale", "exit_node": "a Tailscale",
             "login_server": "a Tailscale", "hostname": "a Tailscale", "exit_country": "a Tor"}


def set_command(args, out=print):
    """sandbox-ai vpn set NAME: change a profile in place, without adding it again (its keys stay): --provider; an
    OpenVPN profile's --auth-secret; a Mullvad profile's --account-secret; a Tailscale profile's --auth-key-secret,
    --exit-node, --login-server, --hostname; a Tor profile's --exit-country and bootstrap settings (--bootstrap-
    timeout, --bootstrap-attempts, --bootstrap-stall; "default" goes back to the default). "none" clears a value
    that may be missing. A new key file or configuration is `vpn add NAME ... --force`."""
    profile = load_profile(args.name)
    kind = profile["type"]
    given = {key: getattr(args, key, None) for key in SET_OPTIONS if getattr(args, key, None) is not None}
    bootstrap = {key: getattr(args, key, None) for key in BOOTSTRAP_OPTIONS if getattr(args, key, None) is not None}
    if not given and not bootstrap:
        raise ValueError("nothing to set: give --provider, --auth-secret (OpenVPN), --account-secret (Mullvad), "
                         "--auth-key-secret, --exit-node, --login-server or --hostname (Tailscale), --exit-country, "
                         "--bootstrap-timeout SECONDS, --bootstrap-attempts N or --bootstrap-stall SECONDS (Tor; each "
                         "also as default)")
    if bootstrap and kind != "tor":
        raise ValueError(f"VPN profile {args.name} is {kind}: the bootstrap settings are a Tor profile's")
    for key, what in SET_TYPES.items():
        if key in given and kind != {"an OpenVPN": "openvpn", "a Tailscale": "tailscale", "a Tor": "tor"}[what]:
            raise ValueError(f"VPN profile {args.name} is {kind}: --{key.replace('_', '-')} is {what} profile's")
    if "account_secret" in given and not isinstance(profile.get("mullvad"), dict):
        raise ValueError(f"VPN profile {args.name} is no Mullvad profile: --account-secret is a Mullvad profile's")
    value = lambda key: None if given[key] in ("", "none") else given[key]  # noqa: E731
    section, changes, notes = dict(profile[kind]), [], []
    for key in ("auth_secret", "account_secret", "auth_key_secret"):
        if key in given and value(key) is not None:
            secret_store().check_name(value(key))
    if "provider" in given:
        if value("provider") is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}", value("provider")):
            raise ValueError("--provider: a name of letters, digits, space and ._- (up to 40)")
        profile["provider"] = value("provider")
        changes.append(f"provider {profile['provider'] or 'generic'}")
    if "auth_secret" in given:
        if value("auth_secret") is None and section.get("auth"):
            raise ValueError("the configuration asks for a user name and password: --auth-secret names the secret "
                             "holding USER:PASSWORD")
        if section.get("auth_secret_owned") and section.get("auth_secret") != value("auth_secret"):
            notes.append(f"the login it kept itself, {section['auth_secret']}, stays in sandbox-ai secrets (sandbox-ai "
                         f"secrets delete {section['auth_secret']})")
        section.update(auth_secret=value("auth_secret"), auth_secret_owned=False)
        changes.append(f"login from the secret {value('auth_secret') or 'none'}")
    if "account_secret" in given:
        profile["mullvad"] = {**profile["mullvad"], "account_secret": value("account_secret")}
        changes.append(f"account number from the secret {value('account_secret') or 'none (asked for)'}")
    if "auth_key_secret" in given:
        if value("auth_key_secret") is None and section.get("ephemeral"):
            raise ValueError("an ephemeral node logs in anew at every start: it needs --auth-key-secret")
        section["auth_key_secret"] = value("auth_key_secret")
        changes.append(f"auth key from the secret {value('auth_key_secret') or 'none (a login URL at the start)'}")
    if "exit_node" in given:
        if value("exit_node") is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:-]{0,252}", value("exit_node")):
            raise ValueError("--exit-node expects a node name or tailnet address")
        section["exit_node"] = value("exit_node")
        changes.append(f"exit node {value('exit_node') or 'none (tailnet only)'}")
    if "login_server" in given:
        if value("login_server") is not None:
            parts = urllib.parse.urlsplit(value("login_server"))
            if parts.scheme != "https" or not parts.hostname or parts.username:
                raise ValueError("--login-server expects an https URL (Headscale, for one)")
        section["login_server"] = value("login_server")
        if profile.get("provider") in ("tailscale", "headscale"):
            profile["provider"] = "headscale" if value("login_server") else "tailscale"
        changes.append("login server " + (value("login_server") or "Tailscale's own"))
    if "hostname" in given:
        hostname = value("hostname") or f"sandbox-ai-{args.name}".lower().replace("_", "-")
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", hostname):
            raise ValueError("--hostname: letters, digits and '-'")
        section["hostname"] = hostname
        changes.append(f"node name {hostname}")
    if "exit_country" in given:
        countries = runtime().exit_countries([c.strip() for c in value("exit_country").split(",")]
                                             if value("exit_country") else [])
        section["exit_country"] = countries
        changes.append(f"exits in {', '.join(countries) or 'any country'}")
    for key, setting in bootstrap.items():
        if setting == "default":
            section.pop(key, None)
        else:
            section[key] = setting
    if bootstrap:
        bootstrap_options(argparse.Namespace(**{key: section.get(key) for key in BOOTSTRAP_OPTIONS}))
    profile[kind] = section
    problem = shape_problem(profile)
    if problem:
        raise ValueError(f"not set: {problem}")
    save_profile(profile)
    if bootstrap:
        changes.append(f"Tor's bootstrap: {bootstrap_text(profile)}")
        LOG.info("vpn", f"{args.name}: its bootstrap settings are now: {bootstrap_text(profile)}")
    LOG.info("vpn", f"{args.name}: set: {'; '.join(changes)}")
    out(f"VPN profile {args.name}: {'; '.join(changes)}")
    for note in notes:
        out(f"note: {note}")
    if given:
        users = []
        with contextlib.suppress(Exception):  # noqa: BLE001 - a note only
            users = profile_users(args.name)
        out("note: this is for the starts from now on" + (f"; {len(users)} running use the profile as it was (a VPN "
                                                           "is set up at the start: restart them for the change)"
                                                           if users else "") + f"; check it: sandbox-ai vpn check "
            f"{args.name}")
        fixes_module().next_offered("check it", ["sandbox-ai", "vpn", "check", args.name])  # (asked on a terminal)
    return 0


def bootstrap_value(text):
    """An option's value: a whole number, or "default" (vpn set)."""
    if text == "default":
        return text
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"a whole number, not {text!r}") from None


def remove(name, out=print, client=None):
    try:
        profile = load_profile(name)
    except ValueError as exc:
        # A damaged profile (not JSON, another shape, another version) can be removed too; its secrets, if it had
        # any, cannot be told from it.
        path = profile_path(name)
        if not re.fullmatch(PROFILE_NAME, name) or not (path.exists() or path.is_symlink()):
            raise
        out(f"note: {exc}")
        shutil.rmtree(state_dir(name), ignore_errors=True)
        path.unlink()
        out(f"VPN profile {name} removed; secrets it kept, if any, stay (sandbox-ai secrets list)")
        return 0
    mullvad = profile.get("mullvad") or {}
    if mullvad.get("account_secret") and mullvad.get("device_id"):
        try:
            client = client or Mullvad()
            client.delete_device(client.token(read_account(mullvad["account_secret"])), mullvad["device_id"])
            out(f"Mullvad device {mullvad.get('device') or mullvad['device_id']} removed")
        except ValueError as exc:
            out(f"note: {exc}; remove the device at https://mullvad.net/account/devices")
    elif mullvad:
        out(f"note: remove the Mullvad device {mullvad.get('device')} at https://mullvad.net/account/devices")
    drop_secrets(profile)
    if profile["type"] == "openvpn":  # (written over before it goes: it held the client's key)
        secret_store().wipe_file(profiles_dir() / profile["openvpn"]["config_file"])
    shutil.rmtree(state_dir(name), ignore_errors=True)
    profile_path(name).unlink()
    out(f"VPN profile {name} removed")
    return 0


def check(name, as_json=False, podman_url=None, out=print):
    """sandbox-ai vpn check: the profile's tunnel in a container of its own, checked, then taken down."""
    profile = load_profile(name)
    podman = ["podman", *(["--remote", "--url", podman_url] if podman_url else [])]
    need_podman(["podman"])
    say = (lambda text: None) if as_json else (lambda text: out(f"vpn: {text}"))
    import uuid  # here: only a start or a check names a container with it
    container = f"sandbox-ai-vpn-check-{uuid.uuid4().hex[:8]}"
    with profile_lock(profile, "sandbox-ai vpn check", say):
        command = container_command(podman, container, profile, action="check", network=launcher().POD_NETWORK)
        data = payload(profile, "check")
        tailnet = profile["type"] == "tailscale" and not profile["tailscale"].get("exit_node")
        baseline = in_background(lambda: {} if tailnet else baseline_of(data["checks"], podman))
        tunnel = Tunnel(command, data, say)
        try:
            ready = tunnel.wait_ready(timeout=ready_timeout(profile))
        finally:
            tunnel.close()
        host = baseline()
    verdict = evaluate(profile, ready.get("tunnel") or {}, ready.get("checks") or {}, host)
    if as_json:
        out(json.dumps({**describe(profile), "tunnel": ready.get("tunnel"), "inside": ready.get("checks"),
                        "host": host, **verdict}, indent=2))
    else:
        report(profile, ready, verdict, say)
        say("all checks passed" if not verdict["failures"] else "the checks FAILED")
    return 0 if not verdict["failures"] else 1


def show(name, as_json=False, out=print):
    facts = describe(load_profile(name))
    if as_json:
        out(json.dumps(facts, indent=2))
        return 0
    t = textout()
    # (the profile as the heading, its facts as aligned fields: words, not True/False or lists - before: "key: value")
    t.section(facts["profile"], out=out, note=f"{facts['type']}, {facts['provider']}")
    t.fields([(key.replace("_", " "), fact_text(value)) for key, value in facts.items()
              if key not in ("settings", "profile", "type", "provider")]  # (settings: for the app and the web)
             + [(key.replace("-", " "), value) for key, value in facts.get("settings", {}).items()
                if key.endswith("secret") and value], out=out)
    return 0


def fact_text(value):
    """A fact of describe() in words: a list's items with commas, yes/no for a truth, "-" for none."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (list, tuple)):
        return ", ".join(map(str, value)) or "-"
    return "-" if value is None or value == "" else str(value)


def textout():
    """textout.py, loaded once (the layout of every command's tables)."""
    loaded = globals().get("_textout")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout_for_vpn", HERE / "textout.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        globals()["_textout"] = loaded
    return loaded


def list_command(as_json=False, out=print):
    rows = []
    for name in list_profiles():
        try:
            facts = describe(load_profile(name))
        except (ValueError, KeyError) as exc:
            facts = {"profile": name, "type": "?", "provider": "?", "endpoints": [], "error": str(exc)}
        rows.append(facts)
    if as_json:
        out(json.dumps(rows, indent=2))
    elif not rows:
        textout().paragraph("no VPN profiles; add one with: sandbox-ai vpn add NAME --wireguard FILE (or --openvpn, "
                            "--mullvad, --tailscale, --tor)", "muted", out)
    else:
        t = textout()
        # (a table, a damaged profile's error in red where its endpoints are - before: "NAME  TYPE  ..." unaligned)
        t.table(["PROFILE", "TYPE", "PROVIDER", "ENDPOINTS"],
                [[facts["profile"], facts["type"], facts["provider"],
                  t.style(f"damaged: {facts['error']}", "bad") if facts.get("error") else
                  ", ".join(facts.get("endpoints") or []) or "-"] for facts in rows], out, indent=0)
    return 0


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai vpn", description=__doc__.split("\n\n")[0],
                                formatter_class=help_style,
                                epilog="\n\n".join(__doc__.split("\n\n")[1:3]))
    commands = p.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="Add a VPN profile")
    add.add_argument("name")
    kind = add.add_mutually_exclusive_group(required=True)
    kind.add_argument("--wireguard", metavar="FILE", help="A wg-quick configuration (any provider, your own server)")
    kind.add_argument("--openvpn", metavar="FILE", help="An OpenVPN client configuration (.ovpn)")
    kind.add_argument("--mullvad", action="store_true", help="Register a new WireGuard key with your Mullvad account")
    kind.add_argument("--tailscale", action="store_true", help="Tailscale (or Headscale) node in the VPN container")
    kind.add_argument("--tor", action="store_true",
                      help="Tor: every TCP connection through Tor (transparent), DNS through tor, .onion names work")
    add.add_argument("--dns", action="append", default=[], metavar="IP",
                     help="Resolvers to use instead of the configuration's; repeatable")
    add.add_argument("--check-url", action="append", default=[], metavar="URL",
                     help="Address echo service for the checks (https; JSON with \"ip\" or the bare address); "
                          "repeatable, replaces the defaults")
    add.add_argument("--no-dns-probe", action="store_true", help=f"Do not ask {DNS_PROBE} where DNS leaves")
    add.add_argument("--provider", metavar="NAME", help="The provider's name (mullvad enables its own check)")
    add.add_argument("--force", action="store_true", help="Replace an existing profile of that name")
    add.add_argument("--auth-secret", metavar="SECRET", help="OpenVPN: the secret holding USER:PASSWORD")
    add.add_argument("--split", action="store_true",
                     help="OpenVPN: only the server's routes go through the tunnel (the rest stays blocked)")
    add.add_argument("--account-secret", metavar="SECRET",
                     help="Mullvad: the secret holding the account number (else it is asked for, not shown)")
    add.add_argument("--location", metavar="LOC", help="Mullvad: a country (se), city (se-sto) or relay")
    add.add_argument("--no-ipv6", action="store_true", help="Mullvad: no IPv6 in the tunnel (IPv6 is then blocked)")
    add.add_argument("--endpoint-ipv6", action="store_true", help="Mullvad: reach the relay over IPv6")
    add.add_argument("--auth-key-secret", metavar="SECRET", help="Tailscale: the secret holding an auth key")
    add.add_argument("--exit-node", metavar="HOST", help="Tailscale: all egress through this exit node")
    add.add_argument("--login-server", metavar="URL", help="Tailscale: a Headscale server")
    add.add_argument("--hostname", metavar="NAME", help="Tailscale: the node's name (default sandbox-ai-NAME)")
    add.add_argument("--ephemeral", action="store_true",
                     help="Tailscale: a new ephemeral node per start (needs an auth key; parallel starts possible)")
    add.add_argument("--tailnet-allow", action="append", default=[], metavar="CIDR",
                     help="Tailscale: what of the tailnet the agent may reach (default the whole tailnet)")
    bridges = add.add_mutually_exclusive_group()
    bridges.add_argument("--bridges", metavar="FILE",
                         help="Tor: bridge lines (obfs4 or plain) from a private (0600) file; kept in sandbox-ai secrets")
    bridges.add_argument("--bridge-secret", metavar="SECRET", help="Tor: the secret holding the bridge lines")
    add.add_argument("--exit-country", metavar="CC", help="Tor: exits only in these countries (de, or de,nl)")
    add.add_argument("--socks", action="store_true",
                     help="Tor: a SocksPort at 127.0.0.1:9050 in the sandbox (Playwright, curl, torsocks; Tor Browser "
                          "has its own with --browser torbrowser); what goes through it passes the connection proxy "
                          "by")
    setting = commands.add_parser("set", help="change a profile in place (its provider, which secret, exit node ...)",
                                  description="Change the VPN profile NAME in place, without adding it again (its "
                                              "keys stay). \"none\" clears a value that may be missing. For the "
                                              "starts from then on: a sandbox that runs keeps the VPN it was "
                                              "started with. A new key or configuration file: vpn add NAME ... "
                                              "--force.")
    setting.add_argument("name")
    setting.add_argument("--provider", metavar="NAME", help="The provider's name (mullvad enables its own check)")
    setting.add_argument("--auth-secret", metavar="SECRET", help="OpenVPN: the secret holding USER:PASSWORD")
    setting.add_argument("--account-secret", metavar="SECRET", help="Mullvad: the secret holding the account number")
    setting.add_argument("--auth-key-secret", metavar="SECRET", help="Tailscale: the secret holding an auth key")
    setting.add_argument("--exit-node", metavar="HOST", help="Tailscale: all egress through this exit node")
    setting.add_argument("--login-server", metavar="URL", help="Tailscale: a Headscale server")
    setting.add_argument("--hostname", metavar="NAME", help="Tailscale: the node's name")
    setting.add_argument("--exit-country", metavar="CC", help="Tor: exits only in these countries (de, or de,nl)")
    for sub, values in ((add, int), (setting, bootstrap_value)):
        sub.add_argument("--bootstrap-timeout", type=values, metavar="SECONDS",
                         help="Tor: seconds an attempt at the bootstrap has (more while its percentage rises; "
                              "default 300)")
        sub.add_argument("--bootstrap-attempts", type=values, metavar="N",
                         help="Tor: attempts at the bootstrap; one that stalls starts tor again (default 3)")
        sub.add_argument("--bootstrap-stall", type=values, metavar="SECONDS",
                         help="Tor: seconds without a new percentage after which an attempt has stalled (default 90)")
    rotating = commands.add_parser("rotate", help="Mullvad: a new WireGuard key for the profile's device")
    rotating.add_argument("name")
    rotating.add_argument("--account-secret", metavar="SECRET",
                          help="the secret holding the account number (else the profile's, else it is asked for)")
    helps = {"list": "the VPN profiles", "show": "what a profile sets (no key)", "remove": "remove a profile and its keys",
             "check": "bring a profile up in a container of its own and check it"}
    for name in ("list", "show", "remove", "check"):
        sub = commands.add_parser(name, help=helps[name])
        if name != "list":
            sub.add_argument("name")
        if name in ("list", "show", "check"):
            sub.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
        if name == "check":
            sub.add_argument("--podman-url", metavar="URL", help="the URL of the Podman API socket to use instead of the default")
    return p


def main(argv, out=print):
    """sandbox-ai vpn ARGV. A command refused for a secret that is not kept ("no secret NAME; keep ... with:
    sandbox-ai secrets set NAME") asks once on a terminal, keeps it there and runs again (audit r2, C11)."""
    args = parser().parse_args(argv)
    try:
        return command(args, out)
    except ValueError as exc:
        fixes = fixes_module()
        missing = fixes.recognised(str(exc)) if args.command in ("add", "rotate", "check") else []
        if getattr(args, "json", False):
            # (for programs: the refusal as one object, with what fixes it - never only a line on standard error)
            found = list(getattr(exc, "fixes", None) or [])
            out(json.dumps({"ok": False, "error": str(exc), "code": "fixes" if found else "refused",
                            "fixes": fixes.plan_json(found, "medium", "all")["fixes"] if found else []}, indent=2))
            print(f"sandbox-ai vpn: {exc}", file=sys.stderr)
            return 1
        if not missing or not all(fixes.secret_offered(item["name"]) for item in missing):
            raise
    return command(args, out)


def command(args, out=print):
    if args.command == "list":
        return list_command(args.json, out)
    if args.command == "show":
        return show(args.name, args.json, out)
    if args.command == "remove":
        return remove(args.name, out)
    if args.command == "check":
        return check(args.name, args.json, args.podman_url, out)
    if args.command == "rotate":
        return rotate(args.name, args.account_secret, out)
    if args.command == "set":
        return set_command(args, out)
    check_name(args.name)
    if not args.tor and (args.bridges or args.bridge_secret or args.exit_country or args.socks
                         or any(getattr(args, key) is not None for key in BOOTSTRAP_OPTIONS)):
        raise ValueError("--bridges, --bridge-secret, --exit-country, --socks and --bootstrap-* are for --tor")
    if profile_path(args.name).exists() and not args.force and not fixes_module().choice_asked(
            f"a VPN profile {args.name} exists already: replace it (the tunnel of every start that uses it changes)"):
        # (asked on a terminal, No first: a yes replaces it right here - dead-end round R15)
        raise ValueError(f"a VPN profile {args.name} exists already; add --force to replace it")
    clash = [other for other in list_profiles() if other != args.name and
             secret_name(other, "") == secret_name(args.name, "")]
    if clash:
        raise ValueError(f"{args.name} and {clash[0]} would share their secrets' names; choose another name")
    if args.wireguard:
        profile = add_wireguard(args, out)
    elif args.openvpn:
        profile = add_openvpn(args, out)
    elif args.mullvad:
        profile = add_mullvad(args, out)
    elif args.tor:
        profile = add_tor(args, out)
    else:
        profile = add_tailscale(args, out)
    save_profile(profile)
    facts = describe(profile)
    # (its provider said once - "tor, tor, the Tor network" before, review R4)
    said = list(dict.fromkeys([facts["type"], facts["provider"], ", ".join(facts.get("endpoints") or [])]))
    out(f"VPN profile {args.name} added: {', '.join(part for part in said if part)}; check it with: "
        f"sandbox-ai vpn check {args.name}")
    fixes_module().next_offered("check it", ["sandbox-ai", "vpn", "check", args.name])  # (asked once on a terminal)
    return 0
