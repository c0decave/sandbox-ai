# Part 7 of 9 of sandbox/agent_sandbox.py: not a module. agent_sandbox.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of agent_sandbox.py.
def start_limits_watch(a, safeguard=None):
    """The limits the proxy read out of this run's answers (usage_limits): kept, told at the threshold, when a window is
    reached, resets or a 429 comes (Activity, desktop notification, phone) - and the active polls you allowed, from
    this host, for what the run uses. SAFEGUARD: the safeguards' report (safeguards.Watch.report), which tells the
    human - the app's popup, the desktop, the phone - and keeps it in the Safeguards list; without it the desktop
    notification and the phone channel say it. An object with stop(), or None without a spend log or with the
    setting off."""
    name = getattr(a, "spend_log_name", None)
    settings = usage_limits_settings(a)
    if not name or not a.log_dir or not settings["passive"]:
        return None
    limits = load_limits_module()
    run = getattr(a, "start_name", None) or getattr(a, "run_id", None)
    log_dir = Path(a.log_dir).expanduser()

    def notify(title, text, event):
        if safeguard is not None:
            safeguard("usage-limit", text, "the " + {"warn": "limit is nearly used up", "reached": "limit is used up",
                                                      "reset": "limit has reset", "limited": "provider refused (429)"
                                                      }.get(event.get("type"), "limit changed"),
                      "sandbox-ai llm limits", target=limits.account_label(event.get("provider"), event.get("kind"),
                                                                           event.get("alias")),
                      details={k: event[k] for k in ("type", "provider", "alias", "window", "used_pct") if k in event})
            return
        approvals = load_approvals_module()
        if hasattr(approvals, "phone"):
            approvals.phone("budget", text, run=run)
        approvals.desktop_notification(title, text)
    report = limits.Reporter(log_dir, notify, getattr(a, "run_id", None))
    started = [limits.LimitsWatch(log_dir / name, report, warn=settings["warn"]).start()]
    endpoints, key_of = [], None
    if a.llm:
        llm = load_llm_module()
        with contextlib.suppress(ValueError):
            endpoints = [llm.selection(a)[0]]
        key_of = lambda found: llm.secret_values(found)[0]  # noqa: E731 - read when a poll runs, never kept here
    secret = None
    with contextlib.suppress(Exception):
        secret = load_secret_store_module().get
    jobs = limits.jobs_for(settings, endpoints, key_of, [] if a.llm else [a.agent], secret)
    if jobs:
        started.append(limits.Poller(jobs, settings["interval"] * 60, report, warn=settings["warn"]).start())

    class Started:
        def stop(self):
            for each in reversed(started):
                with contextlib.suppress(Exception):
                    each.stop()
    return Started()


def check_log_days(value, origin):
    """VALUE (log_days in your defaults: the logs older than that many days are removed by sandbox-ai gc and its daily
    pass, statedirs.old_logs; 0: never) as an int from 0 to 36500, else ValueError."""
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 36500:
        raise ValueError(f"{origin}: log_days is a number of days (1 or more): the logs older than that are removed by "
                         "sandbox-ai gc and its daily pass; 0: never (without it: 30 days)")
    return value


def llm_traffic_mode(a):
    """off, llm or all: --llm-traffic, else "llm_traffic" in your defaults file, else llm (the --llm server's
    requests); off without the connection proxy, which is what sees them."""
    if not proxy_enabled(a):
        return "off"
    chosen = getattr(a, "llm_traffic", None) or getattr(a, "llm_traffic_default", None) or "llm"
    return chosen if chosen in RUNTIME.LLM_TRAFFIC_MODES else "llm"


def llm_traffic_config(a):
    """proxy.json's "traffic": {"mode", "record_limit" (bytes), "run", "session"}; None when nothing is recorded
    ("llm" without --llm records nothing either: no request goes to such a server)."""
    mode = llm_traffic_mode(a)
    if mode == "off" or (mode == "llm" and not a.llm):
        return None
    limit = getattr(a, "llm_traffic_limit", None) or getattr(a, "llm_traffic_limit_default", None) or \
        RUNTIME.LLM_TRAFFIC_RECORD >> 20
    return {"mode": mode, "record_limit": check_traffic_limit(limit, "--llm-traffic-limit") << 20,
            "run": getattr(a, "run_id", None), "session": load_activity_module().session_name(a)}


def llm_traffic_plan(a):
    """The dry run's "llm_traffic": what is recorded, where it came from, the limit of one record."""
    config = llm_traffic_config(a)
    origin = "--llm-traffic" if getattr(a, "llm_traffic", None) else \
        str(defaults_file()) if getattr(a, "llm_traffic_default", None) else "default"
    return {"mode": llm_traffic_mode(a), "origin": origin, "recorded": bool(config),
            "record_limit_mib": config["record_limit"] >> 20 if config else None,
            "file": "llm-traffic-TIME-RUN.jsonl" if config else None}


# The run a log of the proxy belongs to (connections-TIME-RUN.jsonl, llm-traffic-TIME-RUN.jsonl, their parts).
RUN_LOG = RUNTIME.LazyRegex(r"(?:connections|llm-traffic)-\d{8}-\d{6}-(.+?)\.jsonl(?:\.\d{1,3})?(?:\.gz)?")


def live_run_log(path, live):
    """True when PATH is a log (or an older part of one) of a run in LIVE (the ids of the runs that run): its own in-run
    limit bounds it (runtime.rotate_held_log, LlmTrafficFile); the per-folder caps never count or delete it - they
    deleted the parts of a run that started earlier, even the log its proxy still wrote, which then grew unseen."""
    match = RUN_LOG.fullmatch(Path(path).name)
    return bool(live) and match is not None and match.group(1) in live


def rotate_traffic_logs(directory, limit=LLM_TRAFFIC_LOGS_LIMIT, live=None):
    """Delete the oldest runs' llm-traffic-*.jsonl (with their rotated parts, and those sandbox-ai gc compressed:
    NAME.gz) while all of them hold more than LIMIT bytes; never those of a run in LIVE (the ids of the runs that run:
    live_run_log), and one written within the hour stays (a sandbox that still runs). The names deleted."""
    def part(name):
        number = name[:-len(".gz")].rpartition(".")[2] if name.endswith(".gz") else name.rpartition(".")[2]
        return -int(number) if number.isdigit() else 0
    try:
        logs = sorted((p for p in Path(directory).glob("llm-traffic-*.jsonl*")
                       if re.fullmatch(r"llm-traffic-.+\.jsonl(?:\.\d+)?(?:\.gz)?", p.name) and p.is_file()
                       and not p.is_symlink() and not live_run_log(p, live)),
                      key=lambda p: (p.name.split(".jsonl")[0], part(p.name)))
        sizes = {p: p.stat() for p in logs}
    except OSError:
        return []
    total, removed = sum(info.st_size for info in sizes.values()), []
    recent = time.time() - 3600
    for oldest in logs:
        if total <= limit:
            break
        if sizes[oldest].st_mtime > recent:
            continue
        with contextlib.suppress(OSError):
            oldest.unlink()
            total -= sizes[oldest].st_size
            removed.append(oldest.name)
    return removed


def rotate_capture_files(directory, limit=CAPTURE_FILES_LIMIT, live=None):
    """Delete the oldest runs' capture-*.bin (runtime.CaptureFile: the bytes of their connections that are no HTTP)
    while they hold more than LIMIT bytes; never one of a run in LIVE, nor one written within the hour. The names
    deleted."""
    pattern = re.compile(r"capture-\d{8}-\d{6}-([A-Za-z0-9._-]{1,128}?)\.bin")
    try:
        files = sorted(p for p in Path(directory).glob("capture-*.bin") if pattern.fullmatch(p.name)
                       and p.is_file() and not p.is_symlink()
                       and not (live and pattern.fullmatch(p.name).group(1) in live))
        sizes = {p: p.stat() for p in files}
    except OSError:
        return []
    total, removed = sum(info.st_size for info in sizes.values()), []
    recent = time.time() - 3600
    for oldest in files:  # (by name: by the time its run started)
        if total <= limit:
            break
        if sizes[oldest].st_mtime > recent:
            continue
        with contextlib.suppress(OSError):
            oldest.unlink()
            total -= sizes[oldest].st_size
            removed.append(oldest.name)
    return removed


def rotate_connection_logs(directory, limit=CONNECTION_LOGS_LIMIT, live=None):
    """Delete the oldest connections-*.jsonl (with the older parts a run rotated, NAME.N.gz, and those sandbox-ai gc
    compressed, NAME.gz) while they hold more than LIMIT bytes - never those of a run in LIVE (the ids of the runs that
    run: live_run_log), nor one written within the hour; the names deleted."""
    def order(path):  # by run (its start time first), a run's oldest part first
        match = re.fullmatch(r"(connections-.+?\.jsonl)(?:\.(\d{1,3}))?(?:\.gz)?", path.name)
        return (match.group(1), -int(match.group(2) or 0)) if match else (path.name, 0)
    try:
        logs = sorted((p for p in Path(directory).glob("connections-*.jsonl*")
                       if re.fullmatch(r"connections-.+\.jsonl(?:\.\d{1,3})?(?:\.gz)?", p.name) and p.is_file()
                       and not p.is_symlink() and not live_run_log(p, live)),
                      key=order)
        sizes = {p: p.stat() for p in logs}
    except OSError:
        return []
    total, removed = sum(info.st_size for info in sizes.values()), []
    recent = time.time() - 3600  # written within the hour: possibly a sandbox that still runs
    for oldest in logs:
        if total <= limit:
            break
        if sizes[oldest].st_mtime > recent:
            continue
        with contextlib.suppress(OSError):  # (gone meanwhile: another gc)
            oldest.unlink()
            total -= sizes[oldest].st_size
            removed.append(oldest.name)
    return removed


def live_runs():
    """The ids of the runs registered as running (starts.registered_runs: one whose state cannot be told counts as
    running), for the per-folder caps of the logs; None when they cannot be told (the caps then go by the hour rule
    alone, as before)."""
    try:
        return set(load_starts_module().registered_runs())
    except Exception as exc:  # noqa: BLE001 - a convenience of the start: never fatal
        LOG.warning("launcher", "which runs still run could not be told for the caps of the logs", exc)
        return None


def daily_compaction(a):
    """After a start that logs (not a dry run or probe): once a day the logs of runs that ended are compressed and large
    shared logs split, in a process of its own that the start never waits for (statedirs.auto: sandbox-ai gc's
    compaction, bounded in time; SANDBOX_AI_AUTO_COMPACT=0 switches it off). True if one was started; never fails a
    start."""
    if getattr(a, "dry_run", False) or getattr(a, "probe", False) or not getattr(a, "log_dir", None):
        return False
    try:
        if RUN_MODULES is not None:  # (the run's starts.py has loaded it: not a second copy, 0.3 MiB and 2 ms)
            statedirs = load_starts_module().module("statedirs")
        else:
            spec = importlib.util.spec_from_file_location("sandbox_ai_statedirs_for_launcher", HERE / "statedirs.py")
            statedirs = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(statedirs)
        return statedirs.auto()
    except Exception as exc:  # noqa: BLE001 - a convenience: the start goes on
        LOG.warning("launcher", "the daily compaction of the logs was not started", exc)
        return False


def llm_traffic_notes(a):
    """What the start says of the LLM traffic log: only when it records the cloud providers' conversations too."""
    config = llm_traffic_config(a)
    if not config or config["mode"] != "all":
        return []
    return [f"the LLM traffic log records the model requests to your cloud provider too (--llm-traffic all): the "
            f"whole conversation (credentials redacted with redact_activity on), up to {config['record_limit'] >> 20} MiB a request, in "
            f"llm-traffic-*-{a.run_id}.jsonl in "
            f"{printable(str(Path(a.log_dir).expanduser())) if a.log_dir else 'the log directory'} "
            "(sandbox-ai llm traffic)"]


def connection_summary(path):
    """Lines about one run's connection log: how much was logged, refused pushes, TLS that failed."""
    counts, refused, tls, decided = {"http": 0, "other": 0, "denied": 0}, [], {}, {}
    try:
        with open(path, encoding="utf-8", errors="replace") as stream:
            for line in stream:
                try:
                    record = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(record, dict):  # a damaged line: the summary at the run's end goes on
                    continue
                event = record.get("event")
                if event in ("http", "denied"):
                    # what a --decide setting passed or refused without a question (recorded in the approval)
                    push = record.get("push") if isinstance(record.get("push"), dict) else {}
                    for found in (record.get("approval"), push.get("approval")):
                        if isinstance(found, dict) and RUNTIME.decide_known(found.get("decide")) and \
                                found.get("decision") in ("allow", "deny"):
                            package = record.get("package") if isinstance(record.get("package"), dict) else {}
                            what = (f"{package.get('ecosystem')} {package.get('name')}"
                                    + (f"@{package['version']}" if package.get("version") else "")
                                    if package.get("name") else ", ".join(push.get("refs") or [])
                                    or str(record.get("url", "?")))
                            decided.setdefault((found["decide"], found["decision"]), []).append(what)
                if event == "http":
                    counts["http"] += 1
                    push = record.get("push")
                    if isinstance(push, dict) and not push.get("ok"):
                        refused.append(", ".join(push.get("refs") or []) or record.get("url", "?"))
                elif event == "denied":
                    counts["denied"] += 1
                elif event == "tls-refused" and record.get("abandoned"):
                    counts["other"] += 1  # the program went away mid-handshake: it refused nothing
                elif event in ("tls-refused", "tls-upstream-failed"):
                    tls[str(record.get("host") or record.get("destination"))] = (event, record.get("error"))
                else:
                    counts["other"] += 1
    except OSError:
        return []
    lines = [f"proxy: {counts['http']} HTTP request(s), {counts['other']} other connection(s), "
             f"{counts['denied']} refused; log: {path}"]
    if refused:
        lines.append(f"proxy: refused {len(refused)} push(es) the privacy check stopped: {'; '.join(refused[:5])}")
    for (category, decision), names in sorted(decided.items()):
        more = f" and {len(names) - 5} more (sandbox-ai logs, the connection log)" if len(names) > 5 else ""
        lines.append(f"proxy: {len(names)} {category} {'passed' if decision == 'allow' else 'refused'} without a "
                     f"question ({RUNTIME.decide_text(category, decision)}): {printable(', '.join(names[:5]))}{more}")
    for host, (event, error) in sorted(tls.items())[:10]:
        lines.append(f"proxy: TLS to {host} failed ({tls_failure_text(event, error)}); "
                     f"--no-inspect {host} passes it through unopened")
    return lines


def tls_failure_text(event, error):
    """Why a TLS connection the proxy opened failed, from its record (EVENT, ERROR: the proxy's error text): the
    program refused the session's CA, the server's certificate was not trusted (and why: an issuer missing from the
    chain the server sent, self-signed, expired, another name), or the connection failed before any certificate (a
    reset, a timeout) - not "the server certificate is not trusted" for every one of them."""
    if event == "tls-refused":
        return "the program rejected the session CA"
    text = printable(str(error or "")).strip()
    reason = re.sub(r"^\[SSL: [A-Z_]+\] |\s*\(_ssl\.c:\d+\)$", "", text)[:200]
    if not text or "CERTIFICATE_VERIFY_FAILED" in text or "certificate verify failed" in text:
        return "the server certificate is not trusted" + (f": {reason.replace('certificate verify failed: ', '')}"
                                                          if reason else "")
    return f"the connection to the server failed before its certificate was checked: {reason}"


def launcher_script():
    """The file that runs this launcher as a process of its own (python3 -I SCRIPT AGENT ...): launcher/agent_sandbox.py,
    which runs this file from its cached bytecode under the same name (a script Python runs itself is compiled anew:
    55 ms of every start), this file in a copy without it (main.py's executed_script)."""
    stub = HERE / "launcher" / "agent_sandbox.py"
    return stub if stub.is_file() else HERE / "agent_sandbox.py"


def runs_dir():
    """Where running sandboxes register (for sandbox-ai net)."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    base = Path(runtime) / "sandbox-ai" if runtime and Path(runtime).is_dir() else \
        Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"
    return base / "runs"


def app_tab():
    """The desktop app's terminal tab this process runs in (SANDBOX_AI_APP_TAB, as sessions.launch checks it), or
    None."""
    tab = os.environ.get("SANDBOX_AI_APP_TAB", "")
    return tab if re.fullmatch(r"[A-Za-z0-9-]{8,64}", tab) else None


def live_components(a):
    """What `sandbox-ai browser start` (browser_live.py) and `service add` (service_live.py) may add to this run while
    it runs: an agent's Podman sandbox on this machine's engine ([] for an MCP server's or helper's, a probe,
    Bubblewrap, --podman-url)."""
    if a.mcp_socket_dir or a.probe or getattr(a, "helper_of", None) or a.backend != "podman" or a.podman_url:
        return []
    return ["browser", "service"]


def recorded_options(argv):
    """The launcher options of ARGV (AGENT OPTIONS... [-- AGENT ARGS], as merge_config gives them: the command line
    with the project file's) as run.json keeps them: canonical, the agent and its arguments left out, and the value of
    --env NAME=VALUE and --mcp-env SERVER:NAME=VALUE left out (a value may be a secret: NAME and SERVER:NAME stay)."""
    options = list(argv[1:])
    if "--" in options:
        options = options[:options.index("--")]
    options = canonical_options(options)
    result, index = [], 0
    while index < len(options):
        token = options[index]
        index += 1
        name, separator, value = token.partition("=")
        if name in ("--env", "--mcp-env"):
            if not separator and index < len(options):
                value = options[index]
                index += 1
            result += [name, value.split("=", 1)[0]]
            continue
        result.append(token)
    return [str(token) for token in result]


def register_run(a, run, session):
    """Directory of this run in runs_dir(): run.json for `sandbox-ai net`, and the supervisor's control
    socket (the directory is mounted at CONTROL_DIR, hidden from the agent)."""
    directory = runs_dir() / run
    directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        directory.mkdir(mode=0o700)
    except FileExistsError:
        # Left by a run that was killed (sessions and MCP servers keep their name): reuse it unless that
        # run is still alive.
        try:
            earlier = json.loads((directory / "run.json").read_text())
            pid = int(earlier.get("pid"))
            os.kill(pid, 0)
            # A PID given out again (another start time) is no earlier run of this name that still lives.
            recorded, now = earlier.get("pid_start"), process_start(pid)
            alive = pid != os.getpid() and not (isinstance(recorded, int) and now is not None and now != recorded)
        except (OSError, ValueError, TypeError, AttributeError, RecursionError):
            alive = False
        if alive:
            raise ValueError(f"A sandbox named {run} is already running (see sandbox-ai net list)") from None
        shutil.rmtree(directory)
        directory.mkdir(mode=0o700)
    # Held as long as this launcher runs: the sandbox's own supervisor cuts its network once it is free (or gone).
    a.supervisor_lock = hold_supervisor_lock(directory)
    a.runtime_mode = MODES.runtime_record(launcher_namespace(), a)
    # The project file as this start read it, before run.json names it: what acts on the running sandbox (agents add,
    # helpers, mcp attach --live, browser start, kits attach, a bridge: mcp.start_arguments) uses it, never the file
    # as it is now; the kept start's copy is what `resume NAME --last-config` starts with.
    kept = load_sessions_module().session_dir(kept_start_key(a)) if kept_start_key(a) and not a.mcp_socket_dir \
        else None
    keep_project_record(a, directory, kept if kept is not None and kept.is_dir() else None)
    (directory / "run.json").write_text(json.dumps({
        "run": run, "agent": a.agent, "backend": a.backend, "workspace": a.workspaces[0], "pid": os.getpid(),
        # The image it runs on (list --json "image": what a restart got - the image of that name then)
        "image": a.image,
        # Remote folders (sshfs://) mounted on this host for the run: their sources by mount point (workspace list,
        # the app and the web show the source); `workspace add sshfs://...` adds its own to remotefs' record.
        "remote": [{key: entry.get(key) for key in ("source", "point", "mode", "sandbox")}
                   for entry in getattr(a, "remote_mounts", None) or []],
        # The sandbox-ai that runs it: the app tells a run started before a change of behaviour (one prompt per
        # question since 0.1.86) by it.
        "version": __version__,
        # Its sandbox has /sandbox/mcp_bridge.py (0.2.68): a server attached while it runs is bridged through it, a
        # run without this through its /sandbox/runtime.py (mcp.bridge_module_mounted).
        "mcp_bridge_module": True,
        # (and /sandbox/agent_helpers.py, whose hooks, Git helper and wrappers its configs name; 0.2.68)
        "agent_helpers_module": True,
        # The PID's start time: `sandbox-ai net stop` signals this process only, never a later one of that PID.
        "pid_start": process_start(os.getpid()),
        # Its PID namespace: only a process in the same one may conclude from a missing PID that this run ended
        # (liveness.py; from inside a sandbox the host's PIDs are not visible).
        "pid_ns": os.readlink("/proc/self/ns/pid") if os.path.exists("/proc/self/ns/pid") else None,
        "session": a.session or (a.pod_name if a.tmux_socket_dir else None), "session_dir": str(session),
        # The proxy's temporary folder: removed with the run's directory when its launcher was killed (liveness.discard).
        "proxy_dir": str(a.proxy_dir) if getattr(a, "proxy_dir", None) else None,
        # sandbox-ai list, rename and the other commands find a run by its name; "start" links it to its
        # start directory (sessions.py), "pod" is what pause and resume freeze with Podman.
        "name": run_name(a), "start": getattr(a, "start_key", None) or a.start_id,
        "kind": "mcp" if a.mcp_socket_dir else "agent",
        # The decisions per kind of question the start was given (--decide: what passes or is refused without a
        # question); `sandbox-ai net show` has the run's own now (approvals kinds changes them).
        **({"decide": decide_config(a)} if proxy_enabled(a) and decide_config(a) else {}),
        "pod": pod_name(a, run) if a.backend == "podman" else None, "podman_url": a.podman_url,
        # --swap as given (None: as much as the memory limit): `sandbox-ai limits --memory` keeps a swap of its own.
        "swap": resource_limits(a).get("swap"),
        # --vpn: its container in the pod; names allowed during the run are looked up through it (vpn.resolver_for_run).
        "vpn_container": load_vpn_module().container_name(a.vpn_pod) if getattr(a, "vpn_pod", None) else None,
        # `sandbox-ai net allow --api-key` refuses a host the proxy does not open (as the start does).
        "no_inspect": sorted({value.lower() for value in a.no_inspect}),
        # `sandbox-ai vpn rotate` refuses a profile in use.
        "vpn_profile": a.vpn_profile["name"] if getattr(a, "vpn_profile", None) else None,
        # A Tor run: `sandbox-ai net allow --allow-host-port` keeps to it (only with --vpn-bypass-host-ports), and no
        # URL of it is opened in your browser (approvals.py), which would reach it from your own address.
        "vpn_type": a.vpn_profile.get("type") if getattr(a, "vpn_profile", None) else None,
        # A Tor start's SocksPort for Tor Browser, ready from its start (vpn.tor_browser_wanted): `sandbox-ai browser
        # start NAME torbrowser` takes it while it runs; a run without it needs a restart for Tor Browser.
        "tor_browser_socks": load_vpn_module().runtime().TOR_BROWSER_SOCKS_PORT
        if getattr(a, "vpn_profile", None) and a.vpn_profile.get("type") == "tor" and
        load_vpn_module().tor_browser_wanted(a) else None,
        # Its tunnel lent to its own networked MCP servers (vpn.lends: WireGuard, Mullvad, a persistent Tailscale
        # node), or the run whose tunnel this MCP server's sandbox borrows: `mcp start --for`, `mcp attach --live`.
        "vpn_lends": bool(getattr(a, "vpn_lends", False)), "vpn_lent_by": getattr(a, "vpn_lent_by", None),
        # The desktop app's terminal tab the run is in (SANDBOX_AI_APP_TAB, set in each tab it opens): the app finds
        # the run of a tab - and whether it runs behind a VPN or Tor - before a link of it is opened on this host.
        "app_tab": app_tab(),
        "vpn_bypass_host_ports": bool(getattr(a, "vpn_bypass_host_ports", False)),
        "vpn_bypass_tcp": list(getattr(a, "vpn_bypass_tcp", None) or []),
        # macOS: the container `sandbox-ai net` reaches the supervisor in (podman exec; runtime.VM_CONTROL_DIR).
        **({"container": f"{pod_name(a, run)}-agent"} if on_machine(a) else {}),
        # sandbox-ai list (and the app and the web, which group by them): the agents --with in this sandbox, and
        # whose helper this sandbox is (--helper starts it as an MCP server of the lead).
        "companions": companions(a), "helper_of": getattr(a, "helper_of", None),
        # Those with a terminal of their own (agent-AGENT: sandbox-ai attach NAME --agent AGENT, agents list).
        "companion_tabs": companion_tab_agents(a) if a.tmux_socket_dir else [],
        # Where each agent's model runs (agents list, the app's rows): agents_models.
        "agents_models": agents_models(a) if runs_agent(a) and not a.mcp_socket_dir else [],
        # `sandbox-ai agents add START AGENT` (agents_live.py): a companion is added while the run goes on only where
        # its image holds the agent and no rule hooks of the agent's own tools would have to be mounted for it.
        "image_agents": image_agents(a) if runs_agent(a) and not a.mcp_socket_dir else [],
        "rule_hooks": bool(hooks_active(a)),
        # --service: the containers of your images beside the agent (sandbox-ai list shows them).
        "services": load_services_module().record_entries(a, pod_name(a, run))
        if getattr(a, "services", None) and a.backend == "podman" else [],
        # --browser: the sandbox's browser beside the agent; the app's Browser button finds its VNC socket here.
        "browser": load_browser_module().record(a, pod_name(a, run))
        if getattr(a, "browser_container", None) else None,
        # --cairn: Cairn's board beside the agent (its address, its container, its workers).
        "cairn": load_cairn_module().record(a, pod_name(a, run)) if getattr(a, "cairn_container", None) else None,
        # --artex: ARTEX beside the agent (its container; its console's address: sandbox-ai artex console).
        "artex": load_artex_module().record(a, pod_name(a, run)) if getattr(a, "artex_container", None) else None,
        # A HOME of your own (--state-dir) stays when the run ends; sandbox-ai list says so.
        "own_home": bool(a.state_dir) and not (getattr(a, "start_key", None) or a.tmux_socket_dir or a.mcp_socket_dir),
        "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "proxy": proxy_enabled(a),
        # `sandbox-ai rules reload` reads these rulesets again (rules.json too); the start's own stay as they are.
        "rules_sources": {"files": [str(Path(path).expanduser().absolute()) for path in a.rules],
                          "project_config": getattr(a, "project_config", None)},
        # Its project file as its start read it (the bytes in PROJECT_RECORD beside this file): mcp.started_project.
        "project_file": {key: project_record(a)[key] for key in ("path", "sha256")},
        # --hide: `sandbox-ai workspace add` hides what these globs match in a directory added during the run too.
        "hide": list(dict.fromkeys(getattr(a, "hide", None) or [])),
        # sandbox-ai activity and session events find the run's timeline (activity.jsonl) here.
        "log_dir": str(Path(a.log_dir).expanduser().resolve()) if a.log_dir else None,
        # The setting redact_activity of this start: the events the host writes into its timeline later (a session's
        # shell, a browser added, a bridge) follow it, as do the canaries' log view.
        "redact_activity": redact_activity(a),
        # devices.jsonl keeps serial numbers in full only then.
        "log_debug": bool(getattr(a, "log_debug", False)),
        # --toolchain: what the start mounted (sandbox-ai list, report); `toolchain attach` checks what a toolchain
        # needs against sandbox-ai's own images, and only notes it for an image of yours.
        "toolchains": load_toolchains_module().plan_shown(getattr(a, "toolchain_plan", None))
        if toolchain_entries(a) else [],
        "custom_image": a.backend == "podman" and not own_image(a),
        # `sandbox-ai net allow` refuses destinations inside a chosen network of the sandbox's own.
        "subnets": [v for v in (getattr(a, "subnet", None), getattr(a, "subnet6", None)) if v],
        # `sandbox-ai net allow --git-token-*` writes logins its Git helper reads (not with --token-proxy).
        "runtime_git_tokens": not a.token_proxy,
        # `sandbox-ai git-logins give` hands a login to this run's connection proxy through its supervisor (control
        # op "git-logins"): no token enters the sandbox. Without the proxy there is only the helper's file above.
        "proxy_git_logins": bool(proxy_enabled(a)),
        # `sandbox-ai net allow --allow-host-port` relays host ports into this run (the supervisor's PortRelay) -
        # never to DSH's web UI's port (nor a service's: "services").
        "host_relay": True,
        **({"dsh_web_port": dsh_web_ui_port(a)} if dsh_web_ui_port(a) else {}),
        # The MCP servers this run reaches (--mcp, helpers included): sandbox-ai mcp list names whom each serves.
        "mcp_servers": [] if a.mcp_socket_dir else list(dict.fromkeys(a.mcp)),
        # The agent was told what its sandbox has (/sandbox/session/INTRO.md, written again by a live attach).
        "intro": intro_on(a),
        # The options it started with, its project file's among them (`sandbox-ai session parts`: what the sandbox has
        # now apart from what is only on the Board or in the session's options); a value of --env and --mcp-env is
        # left out (recorded_options).
        "start_options": list(getattr(a, "start_options", None) or []),
        # Those it reaches in an instance of its own (--mcp-limits, --mcp-mount, --mcp-env, or NAME ran with another
        # definition): {server: NAME.HASH}; the kill switch finds their sandboxes by it.
        **({"mcp_instances": {name: mcp_instance(a, name) for name in dict.fromkeys(a.mcp)
                              if mcp_instance(a, name) != name}}
           if not a.mcp_socket_dir and any(mcp_instance(a, name) != name for name in dict.fromkeys(a.mcp)) else {}),
        # An MCP server's sandbox: the server it is (sandbox-ai net cut cuts it with the runs it serves).
        **({"mcp_name": a.mcp_socket_dir.expanduser().parent.name} if a.mcp_socket_dir else {}),
        # `sandbox-ai net cut` (the kill switch): its supervisor takes the control op "cut" (runs from 0.1.94).
        **({"net_cut": 1} if getattr(a, "killswitch", True) is not None else {}),
        # --llm NAME[:MODEL]: sandbox-ai list, the app and the web show that server's status beside the start.
        "llm": getattr(a, "llm", None) or None,
        # `sandbox-ai mcp attach NAME START --live`: its supervisor opens relays during the run (control op mcp-open),
        # and the agent's HOME (host path) is where its MCP configuration is updated for it (mcp.py LIVE_AGENTS).
        "mcp_live": not (a.mcp_socket_dir or a.probe),
        # `sandbox-ai mcp change NAME START` (mcp_change.py): its supervisor switches a server's relay to another
        # instance of it while it runs (control op mcp-switch).
        "mcp_switch": not (a.mcp_socket_dir or a.probe),
        # Components a human adds while it runs (browser_live.py: `sandbox-ai browser start`): its supervisor takes the
        # control op "component", its end removes what they leave (the browser's display folder, its output kept).
        "components_live": live_components(a),
        "agent_home": str(a.sandbox_home) if getattr(a, "sandbox_home", None) else None,
        # `sandbox-ai kits attach|detach` and `plugins attach|detach` (kits_live.py): the kit folders it can add to
        # while the run goes on, whether the plugin store is mounted, whether the agent's own hooks are managed ones
        # (a plugin's hooks then run only from a start), and whether `kits restart-agent` can start the agent again in
        # its tmux window (session/agent-restart.sh: a detached tmux session with the agent in it).
        **({"kits_live": {**a.kits_live, "managed_hooks": bool(managed_hooks(a)),
                          "restart": bool(a.tmux_socket_dir) and runs_agent(a) and not getattr(a, "helper_of", None)}}
           if getattr(a, "kits_live", None) else {}),
        # The security mode: `sandbox-ai net allow` and `sandbox-ai approvals` keep to it (modes.py). `sandbox-ai
        # mode` changes it while the run goes on (mode_cmd.py: "mode_live", a run with the connection proxy) and
        # then records the mode of the start as "started".
        "mode": a.runtime_mode,
        **({"mode_live": 1} if proxy_enabled(a) and not a.probe and not a.mcp_socket_dir else {}),
        # (its proxy takes the privacy check off while it runs - the mode open, Pentest Mode: mode_cmd.parts)
        **({"privacy_live": 1} if proxy_enabled(a) and not a.probe and not a.mcp_socket_dir else {}),
        # What it may reach from its start, each with its source (sandbox-ai net show, the app, the web: reach()).
        "reach": recorded_reach(a),
        # The network profiles it started with (--profile; sandbox-ai net list shows them), and whether it is offline.
        "profiles": [name for name in (getattr(a, "profile", None) or []) if isinstance(name, str)],
        "offline": bool(getattr(a, "offline", False)),
        # --ask: on, off, or allow (every question answered by the launcher; sandbox-ai list, the app and the web warn).
        "ask": (a.ask if asking(a) else "off") if proxy_enabled(a) else None,
        # --ask-timeout: how long a request waits for its answer (the app and the web count down from it).
        "ask_timeout": ask_timeout(a),
        # --address-by-name: whether an address passes because its released name proves itself (net show says it).
        "address_by_name": address_by_name(a) if proxy_enabled(a) else None,
        # --allow-host *.DOMAIN: the launcher answers the lookups below them itself (approvals.watch).
        "allow_wildcards": host_wildcards(a),
        # Allowed names that did not resolve at the start ({name: {"error", "text"}}); those of "pending_hosts" are
        # looked up when the agent asks for them (approvals.watch answers that lookup on the host).
        **({"unresolved_hosts": a.unresolved_hosts} if getattr(a, "unresolved_hosts", None) else {}),
        **({"pending_hosts": list(a.pending_hosts)} if getattr(a, "pending_hosts", None) else {}),
        # Those below a shared service, their risk confirmed: marked as a risk (net show, sandbox-ai report).
        **({"shared_wildcards": shared_wildcards(a)} if shared_wildcards(a) else {}),
        # The sandbox's cgroup is its own (the pod's; Bubblewrap's systemd scope), not the launcher's shared one:
        # only then may `workspace remove` freeze it and count its processes.
        "own_cgroup": a.backend == "podman" or bool(limits_prefix(a)),
        # `sandbox-ai workspace add` gives the push check a workspace added during the run (push-added.json there).
        **({"push_check": {"dir": str(a.push_check_dir), "rules_dir": str(privacy_rules_dir(a) or "") or None}}
           if getattr(a, "push_check_dir", None) else {}),
        # `sandbox-ai workspace add` holds a workspace added during the run to the checks of a start (workspaces.py).
        **({} if a.mcp_socket_dir else {"workspace_checks": workspace_checks(a, session)})}))
    if on_machine(a):
        # macOS: the token a request through podman exec must carry (runtime.VM_CONTROL_DIR); this directory is
        # never mounted for the agent.
        fd = os.open(directory / RUNTIME.EXEC_TOKEN, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(os.urandom(32).hex())
    return directory


def hold_supervisor_lock(directory):
    """Take the exclusive lock on the run DIRECTORY's runtime.SUPERVISOR_LOCK and hold it for as long as this launcher
    runs (the descriptor is never closed; O_CLOEXEC: no child holds it): whatever ends the launcher, the kernel lets go
    of it, and the sandbox's own supervisor (runtime.watch_launcher) cuts the sandbox's network. The descriptor, or
    None where the file system refuses the lock (the run then has no such watch: launcher_watched)."""
    fd = os.open(Path(directory) / RUNTIME.SUPERVISOR_LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        os.close(fd)
        LOG.warning("start", f"the run's lock could not be taken ({exc.strerror or exc}): its sandbox does not notice "
                             "when this launcher ends")
        return None
    return fd


def release_supervisor_lock(a):
    """The run's lock (hold_supervisor_lock) let go of and its descriptor closed, at the end of a run whose sandbox
    did not outlive the launcher; nothing where none was taken or it was let go of already."""
    fd, a.supervisor_lock = getattr(a, "supervisor_lock", None), None
    if fd is not None:
        with contextlib.suppress(OSError):
            os.close(fd)


def launcher_watched(a):
    """config.json's "launcher_lock": the sandbox's supervisor watches this launcher's lock (hold_supervisor_lock) and
    cuts its network when it is free - with Podman on this host's own kernel (a lock does not cross podman machine's
    shared folders or a remote engine; Bubblewrap ends with its launcher anyway), not for a probe."""
    return a.backend == "podman" and local_engine(a) and not a.probe and \
        getattr(a, "supervisor_lock", None) is not None


def workspace_checks(a, session):
    """What `sandbox-ai workspace add` checks a workspace added during the run against, as the start checked its
    own: the workspaces (host, sandbox path, ro|rw), whether further ones are read-only, the trees no workspace may
    overlap, the host paths none may hold (host_sources and the private directories) and the stores none may lie
    in, and sandbox-ai's own folders (sandbox_ai_folders). Paths as given and resolved, so that a later lookup needs
    nothing of A."""
    def both(path):
        literal = Path(os.path.normpath(Path(path).expanduser().absolute()))
        return list(dict.fromkeys([str(literal), str(literal.resolve())]))
    trees = [Path(src) for src, _, _ in map(parse_mount, a.mount)]
    trees += [p for p in (a.state_dir and a.state_dir.expanduser().resolve(), getattr(a, "sandbox_home", None)) if p]
    held = [(path, label) for path, label in host_sources(a)]
    held += [(exposed_registry(), "The registry of exposed directories (XDG_STATE_HOME)")]
    held += [(host, "A folder an MCP image server mounts (mcp.json)")
             for host in image_mount_hosts(getattr(a, "project_document", None))]
    if getattr(a, "mcp_mount", None):  # and those this start gives its servers (--mcp-mount)
        with contextlib.suppress(ValueError):
            held += [(host, "A folder an MCP server of this start mounts (--mcp-mount)")
                     for host in load_mcp_module().start_mount_hosts(a)]
    if a.llm:
        llm = load_llm_module()
        held += [(llm.store_path(), "The LLM endpoints file (XDG_CONFIG_HOME)"),
                 (llm.ca_dir(), "The LLM endpoints' CAs (XDG_CONFIG_HOME)")]
    private = [(path, option) for path, option in [
        (a.log_dir, "--log-dir"), (a.gui_vnc, "--gui-vnc"), (a.tmux_socket_dir, "--tmux-socket-dir"),
        (a.mcp_approvals_dir, "--mcp-approvals-dir"), (session, "The run's session directory"),
        (getattr(a, "proxy_dir", None), "The proxy's directory")] if path]
    targets = enumerate(workspace_targets(a))
    return {"workspaces": [{"host": str(Path(src).expanduser().resolve()), "sandbox": dest,
                            "mode": workspace_mode(a, index)} for index, (src, dest) in targets],
            "read_only": bool(a.workspace_ro or getattr(a, "mode_other_workspaces_ro", False)),
            "trees": [p for tree in trees for p in both(tree)],
            "held": [[p, label] for path, label in held for p in both(path)],
            "private": [[p, label] for path, label in private for p in both(path)],
            "stores": [[str(path), label] for path, label in host_stores(a)],
            # sandbox-ai's own folders as this start saw them (its XDG_* values): a later add from another
            # environment (the app, the web UI) refuses them too.
            "own_folders": [str(path) for path in sandbox_ai_folders()],
            # The launcher this start runs (a checkout, say) and its package: a later add through another sandbox-ai
            # (the installed CLI, the app, the web UI) refuses them too, not only its own.
            "launcher": [str(path) for path in launcher_trees()],
            "packages": [[str(path), label] for path, label in package_paths()]}


def run_name(a):
    """The name this run shows (sandbox-ai list): its start's current name for a session's supervisor (renamed
    perhaps since it was started), else the name the start got (name_start); None for MCP servers."""
    if getattr(a, "start_id", None):
        try:
            data = load_sessions_module().load(a.start_id)
        except (OSError, ValueError):
            return a.start_id
        return data.get("name") if isinstance(data.get("name"), str) else a.start_id
    return getattr(a, "start_name", None)


def pod_name(a, run=None):
    """The Podman pod of this run (RUN, default a.run_id): the VPN's pod (vpn.py made it), the one a session or
    MCP server chose, else agent-RUN."""
    run = run or getattr(a, "run_id", None) or f"{a.agent}-{os.urandom(6).hex()}"
    return getattr(a, "vpn_pod", None) or a.pod_name or f"agent-{run}"


def load_starts_module():
    def load():
        spec = importlib.util.spec_from_file_location("sandbox_starts", HERE / "starts.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        # This launcher for it and its modules (sessions, net, mcp, team): they loaded agent_sandbox.py (and the
        # runtime) a second time for the names of a start, about 20 ms of each.
        module._modules.setdefault("agent_sandbox", RunningLauncher())
        if RUN_MODULES is not None:  # (the run's sessions.py, not one of its own with its liveness.py: 0.9 MiB)
            module._sources["sessions"] = load_sessions_module
            # (and the run's endcause.py, fixes.py and browser.py: a new start's name read every kept start's entry
            # with copies of its own - performance round 0.2.92 start p2)
            module._sources.update(endcause=load_endcause_module, fixes=lambda: FIXES, browser=load_browser_module)
        return module
    return once_per_run("starts", load)


def project_label(a):
    """The PROJECT part of the automatic names: --project-name (the project file's "name"), else the main
    workspace's folder name, made fit for a name."""
    return a.project_name or load_starts_module().sanitise(PurePosixPath(a.workspaces[0]).name)


def name_start(a):
    """The name of this start: --session or --name as given (a --name in use is refused), else a codename
    (brisk-otter-lantern) or, with --name-style project (or "name_style" in your defaults), AGENT-PROJECT-xxxx.
    None for an MCP server and a session's supervisor (its start is named already)."""
    if a.mcp_socket_dir or a.tmux_socket_dir:
        return None
    if a.session is not None:
        return a.session  # sessions.py decides: a new session or the restart of a stopped one
    starts = load_starts_module()
    if a.name is not None:
        if not a.dry_run:
            try:
                starts.check_free(a.name)
            except ValueError as exc:  # (with its way on: the start under a free name - offered, not only refused)
                raise FIXES.Missing(str(exc), name_fixes(a, starts)) from None
        return a.name
    style = getattr(a, "name_style", None) or getattr(a, "name_style_default", None) or "codename"
    return starts.default_name(a.agent, project_label(a), style)


def name_fixes(a, starts):
    """The fix of a start A whose --name runs or is kept already: the start under the first free name NAME-2,
    NAME-3 ... (STARTS: starts.py's names_taken) - yours to choose, never taken by --fix; the other start stays as it
    is (resume or delete it yourself: its line in the refusal)."""
    taken = starts.names_taken()
    for number in range(2, 100):
        name = f"{str(a.name)[:36].rstrip('-._') or 'start'}-{number}"
        if name not in taken and re.fullmatch(SESSION_NAME, name):
            return [FIXES.fix("option", "name", f"the name {a.name} is in use", f"start it as {name}",
                              options={"remove": ["--name"], "add": ["--name", name]}, choice=f"name:{a.name}")]
    return []


def history_event(a, event, status=None):
    """Note EVENT (start, exit) of this run in its name's history (starts.py); True if written. Not for MCP
    servers and probes; a session's start is noted by sessions.py, which knows whether it is a rebirth."""
    if a.mcp_socket_dir or a.probe or (event == "start" and a.tmux_socket_dir) or not getattr(a, "control_dir", None):
        return False
    try:
        cause = getattr(a, "end_cause", None) if event == "exit" else None
        return load_starts_module().run_event(a.control_dir, event, status, **({"cause": cause} if cause else {}))
    except Exception:  # noqa: BLE001 - the history never stops a start or hides its exit status
        return False


_endcause_module = None


def load_endcause_module():
    """endcause.py: why a sandbox ended (sandbox-ai why)."""
    global _endcause_module
    if _endcause_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_endcause", HERE / "endcause.py")
        with LOADING:
            if _endcause_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _endcause_module = loaded
    return _endcause_module


def kits_apply(a):
    """Kits, project memory and plugins (and with them the agent's hooks) are for agent sandboxes, not for probes
    or MCP servers; a helper (--helper) is an agent, though it serves MCP."""
    return not a.probe and (not a.mcp_socket_dir or bool(getattr(a, "helper_of", None)))


def runs_agent(a):
    """The sandbox runs the agent itself: no --binary, or a helper, whose server runs the agent for each task."""
    return a.binary is None or bool(getattr(a, "helper_of", None))


def kit_managed_paths(a):
    """Sandbox HOME paths that kits, project memory or the plugin store fill in this run."""
    if not kits_apply(a):
        return []
    kits = load_kits_module()
    paths = []
    if not a.no_default_kit or a.kit or a.kit_dir:
        paths += kits.LAYOUT[a.agent].values()
    if not a.no_default_kit:  # (each agent --with: its sandbox-ai skill, kits.stage_companion_skills)
        paths += [kits.LAYOUT[agent]["skills"] for agent in companions(a) if "skills" in kits.LAYOUT.get(agent, {})]
    if not a.no_memory:
        paths += [path for path, _ in kits.memory_paths(a.agent)]
    if a.agent == "claude" and not a.no_plugins:
        paths += [".claude/plugins/cache", ".claude/plugins/marketplaces"]
    if a.agent == "codex" and not a.no_plugins:
        paths += [".codex/plugins/cache"]
    return [PurePosixPath(path) for path in paths]


ENABLE_AGENTS = ("hermes", "qwen", "goose", "openhands", "nanobot", "letta", "opencode2", "pi", "omp", "vibe", "zcode")


def check_enable_agents(a):
    """--AGENT-enable for an agent that is not of this start (not its lead, not --with): refused as that agent's own
    check refuses it ("--hermes-enable is for Hermes ..."), with what would let the start go on (fixes.py) - the
    agent added beside the lead, or the option left out: a choice of the human's, asked on a terminal, shown as whole
    command lines elsewhere, never taken by --fix."""
    for agent in ENABLE_AGENTS:
        if not getattr(a, f"{agent}_enable", None) or a.agent == agent or agent in companions(a):
            continue
        try:
            globals()[f"load_{agent}_module"]().check(a, hooks_active(a), companions(a))
        except ValueError as exc:
            lacking = f"--{agent}-enable sets a feature of {agent}, which is no agent of this start (the lead {a.agent})"
            raise FIXES.Missing(str(exc), [
                FIXES.fix("option", f"with-{agent}", lacking, f"add {agent} beside the lead (the team image with both "
                          "is built when it is not there)", options={"add": ["--with", agent]},
                          choice=f"{agent}-enable",
                          security=f"{agent} runs in the same sandbox, with its own login and its provider's hosts"),
                FIXES.fix("option", f"without-{agent}-enable", lacking, f"start without --{agent}-enable",
                          options={"remove": [f"--{agent}-enable"]}, choice=f"{agent}-enable")]) from None


def check_kits_there(a):
    """--kit NAME: a kit that is not in the kits folder (for this agent) is refused as kits.sources refuses it, with
    what makes it (fixes.py): an empty kit of that name for the agent - its skills are yours to add. A built-in kit
    that is not for this agent, and a --kit-dir without the agent's folder, likewise with their ways on (dead-end round
    R11): the start without that option, or the agent's folder of the --kit-dir made, empty."""
    kits = load_kits_module()
    builtin = kits.kit_names(kits.BUILTIN_KITS)
    lacking = [name for name in dict.fromkeys(a.kit) if not kits.kit_path(name, a.agent).is_dir()
               and name not in builtin]
    other = [name for name in dict.fromkeys(a.kit) if not kits.kit_path(name, a.agent).is_dir() and name in builtin]
    folders = [Path(os.path.normpath(Path(value).expanduser().absolute())) / a.agent
               for value in dict.fromkeys(getattr(a, "kit_dir", None) or [])]
    folders = [folder for folder in folders if not folder.is_dir()]
    if not (lacking or other or folders) or not kits_apply(a):
        return
    try:
        kits.sources(a)
    except ValueError as exc:
        found = [FIXES.fix("kit", name, f"the kit {name} is not in the kits folder for {a.agent}",
                           "make it, empty (add its skills later: sandbox-ai kits add-skill)",
                           [["sandbox-ai", "kits", "new", name, "--agent", a.agent]], duration="seconds")
                 for name in lacking]
        if other:
            found.append(without_options_fix(a, {"--kit": len(other)}, f"sandbox-ai's built-in kit "
                                             f"{', '.join(other)} is not for {a.agent}", "kit:builtin"))
        for folder in folders:
            choice = f"kit-dir:{folder.parent}"
            missing = f"the --kit-dir {printable(str(folder.parent))} has no {a.agent}/ folder"
            found.append(FIXES.fix("folder", str(folder), missing, f"make {a.agent}/ in it, empty (its skills are "
                                   "yours to put there)", [["sandbox-ai", "folder", "create", "--", str(folder)]],
                                   duration="seconds", choice=choice))
            found.append(without_options_fix(a, {"--kit-dir": 1}, missing, choice))
        raise FIXES.Missing(str(exc), found) from None


def plugin_fix(a):
    """The fix (fixes.py) for the plugins the start's kits declare that the plugin store does not have: installed
    by the plugin installer's sandbox, in this terminal. Not needed - the start goes on without them, said in a
    note - so it joins what else the start lacks. None when none is missing."""
    plan = kit_plan(a)
    missing = (plan or {}).get("plugins", {}).get("missing") if isinstance((plan or {}).get("plugins"), dict) else None
    if not missing:
        return None
    return FIXES.fix("plugin", ",".join(missing), f"the plugins {', '.join(missing)} of the start's kits are not in "
                     "the plugin store", "install them (the plugin installer's sandbox, in this terminal)",
                     [load_kits_module().install_command(missing, a.agent if a.agent in load_kits_module().STORE_AGENTS
                                                         else "claude").split()],
                     duration="minutes", terminal=True, needed=False)


def hook_fixes(a):
    """The fixes (fixes.py) for the hooks of the start A's kits that are not approved (new, or changed since): `kits
    trust-hooks KIT --agent AGENT`, which shows them and asks, in this terminal. Not needed - the start goes on, they
    do not run (kit_hook_notes says so) - so they join what else the start lacks (--fix-plan, --fix-only; dead-end
    audit r2, C20). [] for hooks that cannot be read (the note says why) and where kits do not apply."""
    if not kits_apply(a):
        return []
    kits, found = load_kits_module(), []
    records = kits.trust_records()
    for label, folder in kits.kit_hook_sources(a.agent, kits.sources(a)):
        info = kits.read_hooks(a.agent, folder)
        kit = kits.trust_argument(label, folder)
        if info["errors"] or not info["hooks"] or kits.hooks_trusted(a.agent, info["sha256"], kit, records):
            continue
        found.append(FIXES.fix("kit", kit, f"{label}: {len(info['hooks'])} hook(s) for {a.agent} not approved: they "
                               "do not run", "review and approve them, in this terminal",
                               [["sandbox-ai", "kits", "trust-hooks", kit, "--agent", a.agent]], duration="seconds",
                               terminal=True, needed=False, ident=f"kit-hooks:{kit}"))
    return found


def plugin_hook_fixes(a):
    """The fixes (fixes.py) for the plugins of the start A's kits that run only once approved and are not (new, or
    changed since): a Codex plugin's hooks, an OpenCode 2 plugin (code in its own process), a Claude Code plugin's hooks
    where managed hooks run them - `plugins AGENT trust-hooks PLUGIN`, which shows them and asks, in this terminal. Not
    needed (the start goes on without them, its notes say so), so they join what else it lacks, as the kits' hooks do
    (hook_fixes; dead-end R24: only the command to type was said). [] where kits or plugins do not apply."""
    if not kits_apply(a) or getattr(a, "no_plugins", False) or a.agent not in ("claude", "codex", "opencode2"):
        return []
    plan = kit_plan(a)
    plugins = (plan or {}).get("plugins")
    if not isinstance(plugins, dict):
        return []
    if a.agent == "claude":  # (without managed hooks Claude Code runs a plugin's hooks itself, as always)
        if not (hooks_active(a) or any(item["trusted"] and item["hooks"] and not item["errors"]
                                       for item in plan.get("hooks") or [])):
            return []
        kits = load_kits_module()
        waiting = [item["plugin"] for item in kits.stage_plugin_hooks(plugins.get("enabled") or [],
                                                                      kits.installed("claude")[1])
                   if not item["trusted"] and not item["errors"]]
    else:
        waiting = [plugin for plugin, state in (plugins.get("approval") or {}).items() if state == "not approved"]
    what = "its code is not loaded" if a.agent == "opencode2" else "its hooks do not run"
    return [FIXES.fix("plugin", plugin, f"plugin {plugin}: not approved for {a.agent}: {what}",
                      "review and approve it, in this terminal",
                      [["sandbox-ai", "plugins", a.agent, "trust-hooks", plugin]], duration="seconds", terminal=True,
                      needed=False, ident=f"plugin-hooks:{a.agent}:{plugin}") for plugin in waiting]


def hooks_asked(a, read=None, terminal=None, run_command=None):
    """The kits' hooks of the start A that are not approved (hook_fixes), asked about on this terminal before the
    sandbox is made - "...: review and approve them, in this terminal? [y/N]" - and `kits trust-hooks` run right here
    (it shows them and asks itself): approved, they run in this start. Not in a dry run, a probe, an MCP server's or
    a helper's sandbox, nor without a terminal (the note says them, --fix-plan lists them). The ids done."""
    if getattr(a, "dry_run", False) or getattr(a, "probe", False) or getattr(a, "mcp_socket_dir", None) or \
            getattr(a, "helper_of", None):
        return []
    if not (sys.stdin.isatty() and sys.stdout.isatty() if terminal is None else terminal):
        return []
    done, items = [], []
    for found in (hook_fixes, plugin_hook_fixes):  # (the kits' hooks, then their plugins' - dead-end R24)
        try:
            items += found(a)
        except Exception as exc:  # noqa: BLE001 - only an offer: the start says what its hooks are later
            LOG.debug("kits", "the hooks were not looked at before the start", exc)
    for item in items:
        if FIXES.answer(f"{item['missing']}: {item['title']}? [y/N]", read) not in FIXES.YES[1:5]:
            continue
        if (run_command or FIXES.run_one)(item["commands"][0], True)[0] == 0:
            done.append(item["id"])
    return done


def kit_needs_notes(a):
    """Notes for the built-in kits of the start whose declared needs it does not give (kits.needs_notes): the option
    to add, e.g. kit elevenlabs: --api-key api.elevenlabs.io=ELEVENLABS_API_KEY."""
    given = [(host, name) for host, name, _ in api_key_values(a, check=False)]
    return load_kits_module().needs_notes(a, given, set(allowed_hosts(a)))


def kit_needs_fixes(a):
    """The fixes (fixes.py) of what the built-in kits of the start A need and it does not give (kits.needs_missing):
    --api-key HOST=VARIABLE added to the start - one whose secret is not kept is then asked for as every --api-key's
    (fixes.recognised). Not needed: the start goes on without (kit_needs_notes says it), so they join what else it
    lacks - the app's and the web's plan, --fix-only (dead-end R05: only the option to type was said)."""
    given = [(host, name) for host, name, _ in api_key_values(a, check=False)]
    return [FIXES.fix("option", f"api-key:{host}={variable}", f"kit {kit}: its skills call {host} with {variable}, "
                      "which this start does not give", f"give it: --api-key {host}={variable} (the agent gets a "
                      "placeholder, the key goes in on the wire)", options={"add": ["--api-key", f"{host}={variable}"]},
                      needed=False)
            for kit, host, variable in load_kits_module().needs_missing(a, given)]


def kit_plan(a):
    """What the kits, the project memory and the plugin store give this run, without changing anything."""
    if not kits_apply(a):
        return None
    kits = load_kits_module()
    plan = kits.scan(a.agent, kits.sources(a))
    marketplaces, plugins, notes = kits.declarations(a.agent, plan["plugins"], check=kit_check(a)) \
        if not a.no_plugins else ({}, [], [])
    hooks = []
    for label, folder in kits.kit_hook_sources(a.agent, kits.sources(a)):
        info = kits.read_hooks(a.agent, folder)
        hooks.append({"kit": label, "path": str(folder), "hooks": len(info["hooks"]), "errors": info["errors"],
                      "trusted": kits.hooks_trusted(a.agent, info["sha256"], kits.trust_argument(label, folder))})
    result = {"sources": [{"kit": label, "path": str(path)} for label, path in kits.sources(a)],
              "entries": kits.summary(plan), "hooks": hooks,
              "memory_template": plan["memory"][0] if plan["memory"] else None,
              "memory": None if a.no_memory else str(kits.memory_store(a.workspaces[0], a.agent, memory_scope(a))),
              "notes": plan["notes"] + notes + kits.description_notes(a.agent, plan) + kit_needs_notes(a)}
    if not a.no_default_kit and not kits.default_home(a.agent).is_dir():
        result["notes"].append(f"the default kit {kits.default_home(a.agent)} is created with examples on the "
                               "first start")
    if a.agent in kits.STORE_AGENTS and not a.no_plugins:
        _, installed = kits.installed("claude")
        result["plugins"] = {"marketplaces": sorted(marketplaces), "enabled": [p for p in plugins if p in installed],
                             "missing": [p for p in plugins if p not in installed]}
        if a.agent != "claude":  # each plugin's approval (codex_plugins, opencode2_plugins)
            staged = kits.stage_store_plugins(a.agent, [p for p in plugins if p in installed], installed)
            result["plugins"]["approval"] = {item["plugin"]: (
                "cannot run: " + item["errors"][0] if item["errors"] else
                "approved" if item["trusted"] and (item["declared"] or a.agent == "opencode2") else
                "not approved" if item["declared"] or a.agent == "opencode2" else "nothing to approve")
                for item in staged}
    elif a.agent == "opencode" and plugins:
        result["plugins"] = {"npm": plugins}
    return result


def ensure_mount_point(home, relative):
    """An empty directory in the sandbox HOME for a read-only mount; never through a symlink."""
    path = check_home_path(home, home / relative)
    if path.exists() and not path.is_dir():
        raise ValueError(f"Sandbox path {relative} is not a directory; kits mount a directory there")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)


def claude_plugins(home, marketplaces, plugins, notes):
    """Read-only mounts of the plugin store and the Claude settings that enable the kits' plugins."""
    kits = load_kits_module()
    known, installed = kits.installed("claude")
    missing = [p for p in plugins if p not in installed]
    if missing:
        notes.append(f"plugins not in the plugin store yet: {', '.join(missing)}; install them with: "
                     f"{kits.install_command(missing)}")
    mounts = []
    store = kits.plugin_dir("claude")
    if store and (known or installed):
        # A store with marketplaces and no plugin yet has no cache: made empty here (the store's own folder, never
        # through a link), so the sandbox gets it mounted and `sandbox-ai plugins attach` works while it runs.
        with contextlib.suppress(FileExistsError, OSError):
            os.mkdir(store / "cache", 0o700)
        for name in ("cache", "marketplaces"):
            if (store / name).is_dir() and not (store / name).is_symlink():
                ensure_mount_point(home, f".claude/plugins/{name}")
                mounts.append((store / name, f"/root/.claude/plugins/{name}", "ro"))
        # Writable copies: Claude records state there. Updates come from `sandbox-ai plugins claude update`.
        known = {name: {**entry, "autoUpdate": False} for name, entry in known.items()}
        replace_private(json.dumps(known, indent=2).encode(), home, ".claude/plugins/known_marketplaces.json")
        replace_private(json.dumps({"version": 2, "plugins": installed}, indent=2).encode(), home,
                        ".claude/plugins/installed_plugins.json")

    def apply(document):
        before = json.dumps(document, sort_keys=True)
        enabled = document.get("enabledPlugins")
        enabled = enabled if isinstance(enabled, dict) else {}
        for plugin in installed:
            enabled[plugin] = plugin in plugins  # a plugin no kit of this run lists stays off
        extra = document.get("extraKnownMarketplaces")
        extra = extra if isinstance(extra, dict) else {}
        for name, source in marketplaces.items():
            if name in known:
                extra[name] = {"source": source}
        document["enabledPlugins"], document["extraKnownMarketplaces"] = enabled, extra
        return json.dumps(document, sort_keys=True) != before
    problem = update_json_defaults(home, ".claude/settings.json", apply)
    if problem:
        notes.append(f"plugins not enabled: .claude/settings.json: {problem}")
    return mounts


CODEX_PLUGIN_MARKETPLACES = "codex-marketplaces"  # in the session directory: one empty folder per marketplace


def codex_plugin_marketplace(name):
    """Where Codex's configuration says the marketplace NAME of a kit's plugin is: an empty read-only folder of the
    session. Codex needs a configured marketplace for each plugin while marketplace sources are restricted
    (codex-rs/core-plugins marketplace_policy.rs: policy_filtered_plugin_config); the plugins themselves come from the
    plugin store, so the folder lists none - nothing for Codex to copy or refresh from (loader.rs:
    refresh_non_curated_plugin_cache)."""
    return f"/sandbox/session/{CODEX_PLUGIN_MARKETPLACES}/{name}"


def codex_plugins(a, home, plugins, notes, staging=None):
    """The kits' plugins for Codex from sandbox-ai's plugin store: [read-only mounts] of each plugin's installed folder
    at ~/.codex/plugins/cache/MARKETPLACE/NAME/local, the run's a.codex_plugins ({"id", "marketplace", "mcp"}) for its
    managed configuration and requirements, a.plugin_hooks (the hooks of those plugins: they run only once approved).
    A plugin that brings ChatGPT apps, comes from a marketplace name Codex keeps for OpenAI, or cannot be read is not
    given (NOTES say why). Off with --telemetry strict, which turns Codex's plugin system off. STAGING (a start): an
    approved plugin with hooks is given as a copy made and checked there (kits.checked_copy), not the live store."""
    kits = load_kits_module()
    a.codex_plugins, a.plugin_hooks = [], []
    if not plugins:
        return []
    if telemetry_level(a) == "strict":
        notes.append(f"the kits' Codex plugins ({', '.join(plugins)}) are off: --telemetry strict (also the mode "
                     "paranoid) turns Codex's plugin system off (features.plugins)")
        return []
    _, installed = kits.installed("claude")
    missing = [p for p in plugins if p not in installed]
    if missing:
        notes.append(f"plugins not in the plugin store yet: {', '.join(missing)}; install them with: "
                     f"{kits.install_command(missing, 'codex')}")
    mounts = []
    for info in kits.stage_store_plugins("codex", [p for p in plugins if p in installed], installed,
                                         staging=staging):
        plugin = info["plugin"]
        name, marketplace = plugin.split("@")
        if kits.CODEX_RESERVED_MARKETPLACE.fullmatch(marketplace):
            notes.append(f"{info['label']}: not given to Codex: Codex keeps the marketplace name {marketplace} for "
                         "its own (OpenAI's, the ChatGPT account's)")
            continue
        if info["errors"]:
            notes.append(f"{info['label']}: not given to Codex: {info['errors'][0]}")
            continue
        if info["apps"]:
            notes.append(f"{info['label']}: not given to Codex: it brings ChatGPT apps (connectors), which run at "
                         "chatgpt.com, outside sandbox-ai's MCP gateway")
            continue
        target = kits.sandbox_root("codex", plugin, None)
        ensure_mount_point(home, str(PurePosixPath(target).relative_to("/root")))
        mounts.append((Path(info["host_root"]), target, "ro"))
        a.codex_plugins.append({"id": plugin, "marketplace": marketplace, "mcp": info["mcp"]})
        if info["mcp"]:
            notes.append(f"{info['label']}: its MCP servers ({', '.join(info['mcp'])}) do not run (Codex's "
                         "requirements): sandbox-ai runs MCP servers only behind its gateway; define one with "
                         "sandbox-ai mcp and give it with --mcp")
        if info["declared"]:
            a.plugin_hooks.append(info)
            if info["trusted"]:
                notes.append(f"{info['label']}: {len(info['hooks'])} approved hook(s)")
            else:
                notes.append(f"{info['label']}: {len(info['hooks'])} hook(s) not approved: they do not run; review "
                             f"and approve them with: sandbox-ai plugins codex trust-hooks {plugin}")
    return mounts


def opencode2_plugins(a, plugins, notes, staging=None):
    """The kits' plugins for OpenCode 2 from sandbox-ai's plugin store: [read-only mounts] of each approved plugin's
    installed folder at /sandbox/plugins/MARKETPLACE/NAME, and a.opencode2_plugins (those folders), which its
    configuration layer names after sandbox-ai's rule plugin. A plugin is code in OpenCode 2's own process: it runs
    only once approved (sandbox-ai plugins opencode2 trust-hooks), never when it cannot be read. STAGING (a start):
    the approved plugin is given as a copy made and checked there (kits.checked_copy), not the live store."""
    kits = load_kits_module()
    a.opencode2_plugins = []
    if not plugins:
        return []
    _, installed = kits.installed("claude")
    missing = [p for p in plugins if p not in installed]
    if missing:
        notes.append(f"plugins not in the plugin store yet: {', '.join(missing)}; install them with: "
                     f"{kits.install_command(missing, 'opencode2')}")
    mounts = []
    for info in kits.stage_store_plugins("opencode2", [p for p in plugins if p in installed], installed,
                                         staging=staging):
        if info["errors"]:
            notes.append(f"{info['label']}: not given to OpenCode 2: {info['errors'][0]}")
            continue
        if not info["trusted"]:
            notes.append(f"{info['label']}: not approved: an OpenCode 2 plugin is code that runs in OpenCode 2 "
                         "itself; review and approve it with: sandbox-ai plugins opencode2 trust-hooks "
                         f"{info['plugin']}")
            continue
        mounts.append((Path(info["host_root"]), info["sandbox_path"], "ro"))
        a.opencode2_plugins.append(info["sandbox_path"])
        notes.append(f"{info['label']}: approved; OpenCode 2 loads it after sandbox-ai's rule plugin")
    return mounts


def claude_drop_plugins(home, notes):
    """--no-plugins on a HOME of an earlier run: what claude_plugins() wrote there would still enable
    plugins whose store is no longer mounted. Other settings stay; nothing is followed as a symlink."""
    kits = load_kits_module()
    try:
        for name in ("known_marketplaces.json", "installed_plugins.json"):
            kits.remove_at(home, f".claude/plugins/{name}", tree=False)
    except (OSError, ValueError) as exc:
        notes.append(f"plugin index of an earlier run left in place: {exc}")
    if not check_home_path(home, home / ".claude/settings.json").exists():
        return  # never create the file just to leave it without plugins

    def apply(document):
        return bool([document.pop(key) for key in ("enabledPlugins", "extraKnownMarketplaces") if key in document])
    problem = update_json_defaults(home, ".claude/settings.json", apply)
    if problem:
        notes.append(f"plugins of an earlier run may stay enabled: .claude/settings.json: {problem}")


def kit_hook_notes(agent, staged):
    """What the start says about the kits' hooks: approved ones run, the others are named with the command that
    approves them after a review."""
    notes = []
    for item in staged:
        count = len(item["hooks"])
        if item["errors"]:
            more = f" (and {len(item['errors']) - 1} more)" if len(item["errors"]) > 1 else ""
            notes.append(f"{item['label']}: its hooks for {agent} do not run: {item['errors'][0]}{more}")
        elif not item["trusted"]:
            notes.append(f"{item['label']}: {count} hook(s) for {agent} not approved (new, or changed since they "
                         f"were approved): they do not run; review and approve them with: sandbox-ai kits "
                         f"trust-hooks {shlex.quote(item['kit'])} --agent {agent}")
        elif count:
            notes.append(f"{item['label']}: {count} approved hook(s) for {agent}")
    return notes


def nanobot_note_skill(staging, staged, note):
    """nanobot's network note (NOTE): an always-loaded skill (nanobot.note_skill) beside the kits' skills in STAGING,
    which are mounted read-only at its workspace's skills - nanobot puts such a skill into its system prompt every
    turn (agent/context.py: Active Skills). STAGED ([(staged directory, sandbox path)] of kits.stage) with the
    skills' mount added when the kits had no skill."""
    nanobot, kits = load_nanobot_module(), load_kits_module()
    target = staging / "skills"
    target.mkdir(mode=0o755, exist_ok=True)
    folder = target / nanobot.NOTE_SKILL
    if folder.is_symlink() or folder.exists():
        shutil.rmtree(folder) if folder.is_dir() and not folder.is_symlink() else folder.unlink()
    folder.mkdir(mode=0o755)
    skill = folder / "SKILL.md"
    skill.write_text(nanobot.note_skill(note), encoding="utf-8")
    skill.chmod(0o644)
    dest = f"/root/{kits.LAYOUT['nanobot']['skills']}"
    return staged if any(source == target for source, _ in staged) else [*staged, (target, dest)]


def vibe_note_skill(staging, staged, note, agent="vibe"):
    """Mistral Vibe's (and ZCode's: AGENT) note (NOTE: the run's network note, the line that names its intro, --llm's loop
    guard): the skill sandbox-ai-run (vibe.note_skill) beside the kits' skills in STAGING, which are mounted read-only at
    ~/.agents/skills, where Vibe lists skills (its name and description are in its system prompt; the rest it loads when
    the model asks). STAGED ([(staged directory, sandbox path)] of kits.stage) with the skills' mount added when the
    kits had no skill."""
    vibe, kits = agent_module(agent), load_kits_module()
    target = staging / "skills"
    target.mkdir(mode=0o755, exist_ok=True)
    folder = target / vibe.NOTE_SKILL
    if folder.is_symlink() or folder.exists():
        shutil.rmtree(folder) if folder.is_dir() and not folder.is_symlink() else folder.unlink()
    folder.mkdir(mode=0o755)
    skill = folder / "SKILL.md"
    skill.write_text(vibe.note_skill(note), encoding="utf-8")
    skill.chmod(0o644)
    dest = f"/root/{kits.LAYOUT[agent]['skills']}"
    return staged if any(source == target for source, _ in staged) else [*staged, (target, dest)]


def prepare_kits(a, home, staging):
    """Kits, project memory and plugins for this run: (read-only mounts, notes, memory state)."""
    mounts, notes, memory = [], [], None
    if not kits_apply(a):
        return mounts, notes, memory
    kits = load_kits_module()
    if a.agent == "claude" and kits.MARKETPLACE.is_dir():
        mounts.append((kits.MARKETPLACE, kits.MARKETPLACE_TARGET, "ro"))
    if not a.no_default_kit and kits.ensure_default_home(a.agent):
        notes.append(f"created the default kit {kits.default_home(a.agent)} with examples")
    plan = kits.scan(a.agent, kits.sources(a))
    notes += plan["notes"]
    check = kit_check(a)
    staging.mkdir(mode=0o755)
    # Every kind of the agent's kit folders is mounted (an empty one where the kits have none) unless the start gives
    # no kit at all: `sandbox-ai kits attach` copies into them while the sandbox runs (kits_live.py).
    every_kind = not a.no_default_kit or bool(a.kit) or bool(a.kit_dir)
    staged, more = kits.stage(a.agent, plan, staging, check, every_kind=every_kind)
    if a.agent == "nanobot" and start_note(a):
        staged = nanobot_note_skill(staging, staged, start_note(a))
    if a.agent in ("vibe", "zcode") and not getattr(a, "helper_of", None):
        note = joined_text(load_llm_module().goose_loop_text(a) if a.llm else None, start_note(a))
        if note:
            staged = vibe_note_skill(staging, staged, note, a.agent)
    if not a.no_default_kit:  # the agents --with: each its own sandbox-ai skill, where it reads its skills
        staged = [*staged, *kits.stage_companion_skills(a.agent, companions(a), staging, staged)]
    notes += more + kit_source_notes(plan, a) + kit_needs_notes(a)
    a.kit_hooks = kits.stage_hooks(a.agent, kits.sources(a), staging / "hooks", KIT_HOOKS_TARGET)
    notes += kit_hook_notes(a.agent, a.kit_hooks)
    for source, dest in staged:
        ensure_mount_point(home, str(PurePosixPath(dest).relative_to("/root")))
        mounts.append((source, dest, "ro"))
    for source, dest in vibe_instructions_mounts(a, staging):  # not a kit kind: `kits attach` has no part in them
        ensure_mount_point(home, str(PurePosixPath(dest).relative_to("/root")))
        mounts.append((source, dest, "ro"))
    # run.json "kits_live": where `sandbox-ai kits attach` puts what it gives this sandbox while it runs (the staged
    # folders on this host, each mounted read-only at its place in the sandbox's HOME).
    a.kits_live = {"agent": a.agent, "staging": str(staging),
                   "kinds": {Path(source).name: dest for source, dest in staged if Path(source).parent == staging},
                   "plugin_store": False}
    if not a.no_memory:
        manifest, seeded, store, more = kits.memory_prepare(a.agent, a.workspaces[0], home, plan["memory"],
                                                            check, persistent=bool(a.state_dir),
                                                            scope=memory_scope(a))
        notes += [f"memory: {note}" for note in more]
        memory = manifest
        if seeded:
            notes.append(f"new project memory {store}, started from the {kits.MEMORY_FILE[a.agent][0]} of {seeded}")
    if not a.no_plugins:
        marketplaces, plugins, more = kits.declarations(a.agent, plan["plugins"], check=check)
        notes += more
        if a.agent == "claude":
            store_mounts = claude_plugins(home, marketplaces, plugins, notes)
            mounts += store_mounts
            # `sandbox-ai plugins attach`: a plugin installed into the store now is in the running sandbox at once.
            a.kits_live["plugin_store"] = any(dest == "/root/.claude/plugins/cache" for _, dest, _ in store_mounts)
            # The approved ones are copied for the run where managed hooks run them (without managed hooks Claude
            # Code runs a plugin's hooks itself, as always: nothing is copied for that).
            a.plugin_hooks = kits.stage_plugin_hooks(plugins, kits.installed("claude")[1],
                                                     staging=staging / "plugin-hooks" if managed_hooks(a) else None,
                                                     target_root=PLUGIN_HOOKS_TARGET)
            notes += plugin_hook_notes(a)
        elif a.agent == "codex":
            mounts += codex_plugins(a, home, plugins, notes, staging=staging / "plugins")
        elif a.agent == "opencode2":
            mounts += opencode2_plugins(a, plugins, notes, staging=staging / "plugins")
        elif a.agent == "opencode" and plugins:
            a.opencode_plugins = plugins
            if not a.egress_all_allow and "registry.npmjs.org" not in allowed_hosts(a):
                notes.append("OpenCode installs its plugins from npm: allow it with --allow-host registry.npmjs.org")
    elif a.agent == "claude" and not plugin_store_run(a):
        # The plugin installer's HOME is the store: its index is what that run is there to write.
        claude_drop_plugins(home, notes)
    return mounts, notes, memory


def save_memory(a, home, manifest):
    """After the run: what the agent changed in its memory goes back to the project's memory."""
    kits = load_kits_module()
    changed, notes = kits.memory_save(a.agent, a.workspaces[0], home, manifest, memory_scope(a))
    for note in notes:
        print(f"agent-sandbox: memory: {printable(note)}", file=sys.stderr)
    if changed:
        store = kits.memory_store(a.workspaces[0], a.agent, memory_scope(a))
        print(f"agent-sandbox: memory: {changed} file(s) kept in {store}", file=sys.stderr)


def claude_credential_pair(a, home):
    """(host, sandbox) credential paths when Claude auth is shared with the host."""
    if "claude" not in team(a) or (a.agent == "claude" and auth_mode(a) not in ("auto", "copy")):
        return None
    if a.agent != "claude" and companion_auth(a, "claude") != "auto":
        return None
    return auth_sources("claude")[0][0], home / AUTH_TARGETS["claude"]


def opencode_auth_from_codex(source):
    try:
        tokens = json.loads(Path(source).expanduser().read_text())["tokens"]
        access, refresh, account = (tokens[key] for key in ("access_token", "refresh_token", "account_id"))
        if not all(isinstance(value, str) and value for value in (access, refresh, account)):
            raise ValueError()
        payload = access.split(".")[1]
        expires = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["exp"]
        if not isinstance(expires, int) or isinstance(expires, bool) or expires <= 0:
            raise ValueError()
    except (KeyError, TypeError, IndexError, ValueError, RecursionError):
        raise ValueError("Codex auth must contain ChatGPT access/refresh tokens, account_id and a JWT expiry") from None
    return {"openai": {"type": "oauth", "access": access, "refresh": refresh,
                       "expires": expires * 1000, "accountId": account}}


def vibe_replaced(a):
    """The instructions replace Vibe's system prompt in this start (its own start, not a companion's): the profile
    agents/sandbox-ai.toml and its prompt file are mounted (vibe_instructions_mounts) and VIBE_DEFAULT_AGENT names it."""
    return a.agent == "vibe" and not getattr(a, "companion_of", None) and instructions_replace(a)


def vibe_instructions_mounts(a, staging):
    """[(staged directory, sandbox path)] of the profile that replaces Vibe's system prompt (vibe.instructions_profile)
    and its prompt file (vibe.instructions_prompt), made in STAGING, to be mounted read-only at ~/.vibe/agents and
    ~/.vibe/prompts (Vibe reads a profile's system_prompt_id from the prompts folder of its home); none without."""
    if not vibe_replaced(a):
        return []
    vibe = load_vibe_module()
    mounts = []
    for folder, name, text, target in (("vibe-agents", vibe.INSTRUCTIONS_AGENT + ".toml", vibe.instructions_profile(),
                                        vibe.AGENTS_TARGET),
                                       ("vibe-prompts", vibe.INSTRUCTIONS_PROMPT + ".md",
                                        vibe.instructions_prompt(instructions_replacement(a)), vibe.PROMPTS_TARGET)):
        directory = staging / folder
        directory.mkdir(mode=0o755, exist_ok=True)
        (directory / name).write_text(text, encoding="utf-8")
        (directory / name).chmod(0o644)
        mounts.append((directory, f"/root/{target}"))
    return mounts


def vibe_environment(a):
    """Mistral Vibe's variables for this start (vibe.environment): the settings sandbox-ai pins, the telemetry opt-outs,
    the --mcp servers (a helper's Vibe has none: they are its lead's) and --llm's provider and model; --show-thinking."""
    vibe = load_vibe_module()
    names = stdio_mcp_names(a) if not getattr(a, "helper_of", None) else []
    servers = vibe.mcp_servers(names, mcp_bridge_args, mcp_tool_timeouts(a)) if names else None
    env = vibe.environment(a, servers, load_llm_module().vibe_llm(a) if getattr(a, "llm", None) else None,
                           replaced=vibe_replaced(a))
    shown = thinking_shown(a)
    if shown is not None:
        env["VIBE_SHOW_THINKING_NODES"] = "true" if shown else "false"
    return env


def variable_companions(a):
    """The agents --with whose whole configuration is variables (Mistral Vibe's: no read-only directory, no file), when
    the sandbox runs its agent: their variables are set as their own starts set them (agent_environment)."""
    if not runs_agent(a) or a.probe or getattr(a, "mcp_socket_dir", None):
        return []
    return [agent for agent in companions(a) if agent in VARIABLE_AGENTS]


# The agents that start with a provider only for a key of --api-key (nothing of their own to choose a model by): the
# hosts whose key each takes as its provider and the variable it reads the key from - a start with exactly one such key
# and no --model gets the first model the agent's table (cloud_models.json) lists for that provider (keyed_view).
def key_hosts(agent):
    """{host: variable} of the provider keys AGENT starts with (--api-key HOST=VARIABLE), {} for an agent that picks its
    provider and model itself (Claude Code, Codex, OpenCode, Hermes, DSH, Pi, oh-my-pi, Vibe, ZCode)."""
    if agent in ("goose", "openhands", "nanobot"):
        return {host: variable for host, (_, variable) in agent_module(agent).API_PROVIDERS.items()}
    if agent == "letta":
        return {"api.anthropic.com": "ANTHROPIC_API_KEY", "api.openai.com": "OPENAI_API_KEY"}
    if agent == "qwen":
        return load_qwen_module().KEY_HOSTS
    return {}


def key_host(a):
    """The host of the one provider key (--api-key HOST=VARIABLE) this start gives its agent among key_hosts, or None:
    none, several, or an --llm (whose server is the agent's model)."""
    wanted = key_hosts(a.agent)
    if not wanted or getattr(a, "llm", None):
        return None
    found = {host for host, name, _ in api_key_values(a, check=False) if wanted.get(host) == name}
    return found.pop() if len(found) == 1 else None


def key_model(a):
    """The model of a start with one provider key and no --model (None otherwise, and where the agent's table lists
    no model of that provider): Claude Code's own default where the table has it, else the provider's newest."""
    host = key_host(a)
    if host is None or getattr(a, "model", None):
        return None
    return load_cloud_models().default_model(a.agent, host, CLAUDE_DEFAULT_MODEL)


def keyed_view(a):
    """A as the agent's own configuration reads it: with key_model as its --model where the start named none, A itself
    otherwise (the run's A is never changed: another agent --with takes its own default)."""
    model = key_model(a)
    if model is None:
        return a
    view = copy.copy(a)
    view.model = model
    return view


def key_model_note(a):
    """The line a start says when it chose the model itself (keyed_view): which one, why, and how to name another; or,
    where the agent's table lists no model of the key's provider (Qwen Code with an OpenAI key), that it has none."""
    for agent in team(a):
        view = agent_view(a, agent)  # (an agent --with has no --model of the lead's: its own default)
        model, host = key_model(view), key_host(view)
        if getattr(a, "dry_run", False) or host is None:
            continue
        if model:
            print(f"agent-sandbox: note: {AGENT_TITLES.get(agent, agent)} starts with {model}: the first model of "
                  f"{host}'s key it can use and no --model named one (--model names another; sandbox-ai models "
                  f"--agent {agent} lists them)", file=sys.stderr)
        elif not getattr(view, "model", None):
            print(f"agent-sandbox: note: {AGENT_TITLES.get(agent, agent)} starts with no model: {host}'s key has no "
                  f"default model - name one with --model NAME", file=sys.stderr)


def no_model_note(a):
    """What a start says when its agent has no login of its own (NO_LOGIN_AGENTS) and the start gives it no model: no
    --llm, no key it uses as its provider (key_hosts; Vibe's and ZCode's own provider's; any --api-key for the agents
    that read every provider's variable), no variable of a key (--env, --secret-env), no copied file and no kept HOME
    (what its /login kept is there), and not OpenCode 2 with its provider open (OpenCode Zen's free models need no
    account). Said, the start goes on - the agent then has only what it keeps itself."""
    if a.agent not in NO_LOGIN_AGENTS or getattr(a, "dry_run", False) or not runs_agent(a) or a.probe \
            or getattr(a, "helper_of", None) or getattr(a, "llm", None) or a.state_dir or a.copy or a.auth_file:
        return
    if a.agent == "opencode2" and not a.no_provider_defaults and not a.offline:
        return  # OpenCode Zen (opencode.ai, open as its provider): free models that need no account
    keys = api_key_values(a, check=False)
    wanted = key_hosts(a.agent) or ({host: None for host in PROVIDERS[a.agent]} if a.agent in ("vibe", "zcode") else None)
    given = [(host, name) for host, name, _ in keys if wanted is None or host in wanted and wanted[host] in (None, name)]
    named = [name for name in (*a.env, *(value.partition("=")[0] for value in a.secret_env)) if name.endswith("_KEY")]
    if given or named:
        return
    title = AGENT_TITLES.get(a.agent, a.agent)
    other = (f" (the key of {', '.join(sorted({host for host, _, _ in keys}))} is for no provider of its own)"
             if keys else "")
    which = f" (a key of {', '.join(sorted(wanted))})" if wanted else ""
    print(f"agent-sandbox: note: {title} has no login of its own that sandbox-ai takes in and gets no model from this "
          f"start{other}: give it one with --llm NAME[:MODEL] (a model server of yours) or --api-key "
          f"HOST=NAME[=SECRET]{which}; what you set up inside it is kept only with --state-dir", file=sys.stderr)


def own_environment(a):
    """The variables A's agent's own module gives a start that runs it (Hermes', DSH's, Qwen Code's, Goose's,
    OpenHands', nanobot's, Letta Code's, OpenCode 2's with its configuration layer, Pi's); {} for the others. For an
    agent --with: own_environment(companion_view(...)). No two agents give one variable different values
    (tests/test_with_all_agents.py), OpenCode and OpenCode 2 never share a sandbox (check_companions)."""
    env = {}
    if a.agent == "hermes" and runs_agent(a):
        env.update(load_hermes_module().environment(a))
    if a.agent in ("dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "zcode") and runs_agent(a):
        env.update(agent_module(a.agent).environment(keyed_view(a)))
    if a.agent == "vibe" and runs_agent(a):
        env.update(vibe_environment(a))
    if a.agent == "opencode2" and runs_agent(a):
        # Its variables and its configuration layer (OPENCODE_CONFIG_CONTENT, above every file of its own).
        env.update(load_opencode2_module().environment(a, opencode2_content(a)))
    if a.agent == "goose" and thinking_shown(a) is False:
        env.pop("GOOSE_CLI_SHOW_THINKING", None)  # any value of it turns Goose's thinking on
    if a.agent == "goose" and start_note(a):  # the start's note in its Top Of Mind file, every turn (agent_files)
        env["GOOSE_MOIM_MESSAGE_FILE"] = load_goose_module().LOOP_FILE
    return env


def agent_environment(a):
    env = {}
    if a.agent == "claude" and stdio_mcp_names(a) and runs_agent(a):
        # Claude Code before its per-server "timeout" (mcp_agent_args): the longest wait of the start's servers, and
        # its wait for a server to start (milliseconds).
        env.update({"MCP_TOOL_TIMEOUT": str(max(mcp_tool_timeouts(a).values()) * 1000),
                    "MCP_TIMEOUT": str(MCP_STARTUP_TIMEOUT * 1000)})
    env.update({key: os.environ[key] for key in a.env})
    env.update(secret_environment(a))
    env.update(api_key_environment(a))
    env.update(git_environment(a))
    env.update(publish_environment(a))
    env.update(getattr(a, "ssh_agent_env", None) or {})  # ssh key agent: SSH_AUTH_SOCK of a key container's socket
    if a.local_config:
        env.update({"OPENCODE_CONFIG": "/root/.config/opencode/opencode.jsonc",
                    "OPENCODE_DISABLE_PROJECT_CONFIG": "1", "OPENCODE_DISABLE_MODELS_FETCH": "1",
                    "OPENCODE_DISABLE_AUTOUPDATE": "1", "OPENCODE_DISABLE_SHARE": "1"})
    # --toolchain: its variables (JAVA_HOME ...), where you set none yourself (--env); its caches in the sandbox HOME.
    for key, value in load_toolchains_module().environment(toolchain_entries(a)).items() \
            if toolchain_entries(a) else ():
        env.setdefault(key, value)
    env.update(own_environment(a))
    if a.agent == "qwen" and instructions_replacement(a):  # Qwen Code's base system prompt: this file (its system.md)
        env["QWEN_SYSTEM_MD"] = load_prompts_module().SESSION_PATH
    for agent in [*managed_companions(a), *variable_companions(a)]:  # the agents --with: their variables, as their own
        env.update(own_environment(companion_view(a, agent)))  # starts set them
    for agent in image_agents(a):
        # --binary in the image of an agent whose telemetry is never switchable, and the other agents of a team image
        # (each can be typed in its shell): still off.
        if not runs_agent(a) or agent not in team(a):
            env.update(pinned_telemetry_environment(agent))
    if a.llm:
        env.update(load_llm_module().agent_environment(a))
        if runs_agent(a) and not getattr(a, "helper_of", None):
            # The agents --with on the run's server (companion_llm_environment: no variable two ways); the lead's
            # own stay as they are.
            env.update({name: value for name, value in companion_llm_environment(a).items() if name not in env})
    # The telemetry opt-outs after what you pass (--env, --secret-env, --api-key, --llm): telemetry is always off.
    forced = telemetry_environment(a)
    undone = sorted(name for name, value in forced.items() if env.get(name, value) != value)
    if undone:
        print(f"agent-sandbox: {', '.join(undone)} {'is' if len(undone) == 1 else 'are'} set by sandbox-ai, not "
              "passed (telemetry is always off)", file=sys.stderr)
    env.update(forced)
    if hermes_guarded(a):  # what would take Hermes' pinned configuration away: never passed (its guard refuses it)
        dropped = [name for name in load_hermes_module().GUARD.SCOPE_ENV if env.pop(name, None) is not None]
        if dropped:
            print(f"agent-sandbox: {', '.join(dropped)} {'is' if len(dropped) == 1 else 'are'} not passed to Hermes "
                  "(telemetry is always off)", file=sys.stderr)
    # What a guarded command would refuse (a telemetry variable with a value of its own, one that takes a managed
    # configuration away): never passed, or every start of the agent in this sandbox would be a refused one.
    dropped = sorted({name for agent in telemetry_guarded(a) for name in TELEMETRY_GUARD.refused_names(agent, env)})
    if dropped:
        for name in dropped:
            env.pop(name)
        print(f"agent-sandbox: {', '.join(dropped)} {'is' if len(dropped) == 1 else 'are'} not passed (telemetry is "
              "always off)", file=sys.stderr)
    if a.dangerously_skip_permissions:
        for agent in team(a):
            env.update(DANGER_ENV[agent])
    if "claude" in team(a) and claude_root_bypass(a):  # its bypass mode as root too, not only with -D
        env["IS_SANDBOX"] = "1"
    if companions(a):  # who else is here, for the agent (and the sandbox-ai skill)
        env["SANDBOX_AI_COMPANIONS"] = " ".join(companions(a))
    if getattr(a, "services", None):  # the services beside it (--service), for the agent: NAME=localhost:PORT,...
        env["SANDBOX_AI_SERVICES"] = " ".join(
            service["name"] + "=" + ",".join(f"localhost:{port}" for port in service["ports"]) for service in a.services)
        # a ready service's (--service postgres ...): DATABASE_URL, PGHOST ... (service_ready.py), never your own
        env.update({name: value for name, value in load_services_module().ready_module().agent_environment(a).items()
                    if name not in env})
    if getattr(a, "browser_container", None):  # the sandbox's browser (--browser): whether and how it may drive it
        env.update(load_browser_module().agent_environment(a))
    if getattr(a, "cairn_container", None):  # Cairn's board (--cairn): its address
        env.update(load_cairn_module().agent_environment(a))
    if getattr(a, "artex_container", None):  # ARTEX (--artex): its API's address in the pod
        env.update(load_artex_module().agent_environment(a))
    if a.tmux_socket_dir:
        env["TMUX_TMPDIR"] = TMUX_DIR
    if nested(a):
        env.update(NESTED_ENV)
    if getattr(a, "helper_of", None) and a.agent == "opencode":
        env["OPENCODE_DISABLE_PROJECT_CONFIG"] = "1"  # the lead shares /work: no plugins or settings from there
    content = {}
    if a.agent == "opencode" and stdio_mcp_names(a) and runs_agent(a):
        # "timeout" (milliseconds): OpenCode's wait for the server's start and for each of its calls (mcp_tool_timeouts).
        timeouts = mcp_tool_timeouts(a)
        content["mcp"] = {name: {"type": "local", "command": ["python3", *mcp_bridge_args(name)], "enabled": True,
                                 "timeout": timeouts[name] * 1000}
                          for name in stdio_mcp_names(a)}
    if a.agent == "opencode" and getattr(a, "opencode_plugins", None) and runs_agent(a):
        content["plugin"] = list(a.opencode_plugins)
    if a.agent == "opencode" and runs_agent(a) and managed_hooks(a):
        # The rule hooks' plugin first, then the approved kits' plugins (their copies in the session directory).
        content["plugin"] = [*content.get("plugin", []), *(["file://" + OPENCODE_HOOK_PLUGIN] if hooks_active(a) else []),
                             *(f"file://{staged['target']}/{name}" for staged in trusted_kit_hooks(a)
                               for name in staged["plugins"]),
                             *(["file://" + OPENCODE_HOOK_RECHECK] if opencode_recheck(a) else [])]
    if "opencode" in companions(a) and hooks_active(a):
        content["plugin"] = ["file://" + OPENCODE_HOOK_PLUGIN]  # the rules hold for it too
    if a.agent == "opencode" and note_path(a):  # one more of its instruction files: its AGENTS.md stays
        content["instructions"] = [note_path(a)]
    if a.agent == "opencode" and instructions_replacement(a):
        # The prompt of its two primary agents is the instructions (its file: OpenCode puts the agent's prompt where
        # the model's own prompt would be; the note's instruction file and your AGENTS.md come after it).
        reference = "{file:" + load_prompts_module().SESSION_PATH + "}"
        agents = dict(content.get("agent") or {})
        for name in ("build", "plan"):
            agents[name] = {**(agents.get(name) or {}), "prompt": reference}
        content["agent"] = agents
    if "opencode" in team(a) and runs_agent(a):
        content.update(OPENCODE_TELEMETRY_CONFIG)  # after the project's and your own configuration: this wins
    if content:
        env["OPENCODE_CONFIG_CONTENT"] = json.dumps(content)
    if proxy_enabled(a):
        env.update({name: str(CA_DIR / "bundle.pem") for name in CA_BUNDLE_VARIABLES})
        env["NODE_EXTRA_CA_CERTS"] = str(CA_DIR / "ca.pem")
    if getattr(a, "run_id", None):
        env["SANDBOX_AI_RUN"] = a.run_id
    if host_loopback(a):  # (the mode open: where this host's 127.0.0.1 is - its every port)
        env["SANDBOX_AI_HOST_LOOPBACK"] = host_loopback(a)["address"]
    if tor_run(a):
        # Behind Tor only: it is told so, and where tor maps .onion names (a command MCP server that refuses private
        # targets takes exactly that network; the agent knows why .onion names resolve to 10.192.x.x).
        env.update(load_vpn_module().tor_environment())
    if host_browser(a) or (runs_agent(a) and not a.probe):
        # sandbox-ai-privacy-check (write_privacy_helper), and xdg-open and friends where browser requests (OAuth
        # logins and the like) go to you as questions.
        env["PATH"] = "/sandbox/session/bin:" + base_env()["PATH"]
    if host_browser(a):
        env["BROWSER"] = "/sandbox/session/bin/xdg-open"
    if a.gui:
        env["DISPLAY"] = GUI_DISPLAY
        # Qt on that display, unless you chose (--env QT_QPA_PLATFORM): a Qt toolchain (pyside6, qt) says offscreen
        # for the sandbox without a display, at a start and in every new shell (env.sh, where nothing set it).
        if "QT_QPA_PLATFORM" not in a.env:
            env["QT_QPA_PLATFORM"] = "xcb"
    if getattr(a, "audio", None) == "virtual":
        env["PULSE_SERVER"] = f"unix:{RUNTIME.AUDIO_SOCKET}"
    if a.gui_wayland:
        env.update({"WAYLAND_DISPLAY": PurePosixPath(WAYLAND_TARGET).name,
                    "XDG_RUNTIME_DIR": str(PurePosixPath(WAYLAND_TARGET).parent),
                    "MOZ_ENABLE_WAYLAND": "1", "QT_QPA_PLATFORM": "wayland;xcb",
                    "ELECTRON_OZONE_PLATFORM_HINT": "auto"})
    env.update(cpu_environment(a, env))
    return env


_cpu_count_module = None


def load_cpu_count_module():
    """cpu_count.py: the CPU limit as a CPU count for the agent's tools (environment, the shells' file)."""
    global _cpu_count_module
    if _cpu_count_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_cpu_count", HERE / "cpu_count.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _cpu_count_module = module
    return _cpu_count_module


def cpu_limit(a):
    """The CPU limit this start enforces ("1.5"), or None (--cpus none, or not enforced here: then the tools see
    what they see)."""
    try:
        return enforced_limits(a)[0].get("cpus")
    except ValueError:
        return None


def cpu_environment(a, env):
    """The variables that tell the agent's tools the CPU limit as a count (cpu_count.environment: OMP_NUM_THREADS,
    MAKEFLAGS -jN, GOMAXPROCS ..., JAVA_TOOL_OPTIONS appended), beside ENV (the start's environment so far: a name
    it has - your --env, --secret-env - stays yours). {} without a limit, for a probe and an MCP server's start."""
    if a.probe or getattr(a, "mcp_socket_dir", None):
        return {}
    return load_cpu_count_module().environment(cpu_limit(a), env)


def prepare_cpu_count(a, session):
    """The session directory's files for the CPU count (cpu_count.write_start): the names of yours (--env,
    --secret-env) a later `limits --cpus` leaves alone, and the shells' file for the start's limit. Best effort:
    the start's environment holds the count either way."""
    if a.probe or getattr(a, "mcp_socket_dir", None):
        return
    names = {*a.env, *(value.partition("=")[0] for value in a.secret_env)}
    with contextlib.suppress(OSError):
        load_cpu_count_module().write_start(session, cpu_limit(a), dict.fromkeys(names, ""))


def opencode2_content(a):
    """OpenCode 2's configuration layer for this run (opencode2.config_content): the --mcp servers as direct tools with
    their waits, -D, the model (--llm's provider/model or --model), the network note's file as an instruction."""
    opencode2 = load_opencode2_module()
    servers = opencode2.mcp_servers(stdio_mcp_names(a), mcp_bridge_args, mcp_tool_timeouts(a)) \
        if stdio_mcp_names(a) else None
    model = load_llm_module().opencode2_model(a) if a.llm else None
    return opencode2.config_content(a, servers, model, note_path(a),
                                    hooks=bool(module_hooks(a)), plugins=getattr(a, "opencode2_plugins", None) or ())


def check_model_effort(a):
    """--model and --effort: a model name (no spaces or options), an effort level the agent knows and - for a model of
    the table of cloud models whose levels it knows - one that model takes, else a warning (the Board and the web
    interface warn with the same words: cloud_models.effort_problem), not together with --llm's own model, and not given twice
    (as an option and in the agent's arguments)."""
    model, effort = getattr(a, "model", None), getattr(a, "effort", None)
    if model is not None:
        if not re.fullmatch(MODEL_NAME, model):
            raise ValueError(f"--model expects a model name (letters, digits, . _ : / @ + -): {model!r}")
        if a.llm:
            raise ValueError("--model and --llm: name the model in --llm NAME:MODEL instead")
    if effort is not None:
        levels = AGENT_EFFORTS.get(a.agent, ())
        if not levels:
            where = {"dsh": "a model route's reasoningEfforts in a cordis.patch.yml",
                     "letta": "its /model command, per model",
                     "opencode2": "opencode.json, a model's variants"}.get(a.agent, "opencode.json, a model's options")
            raise option_ways(a, f"--effort: {a.agent} sets its effort per model in its own configuration "
                                 f"({where}); start without --effort", "--effort", [])  # (R11: a way of the plan)
        if effort not in levels:
            raise ValueError(f"--effort for {a.agent} is one of {', '.join(levels)}: {effort!r}")
        if model is not None:
            # A level the table says this model does not take: a warning, not a refusal - the table may lag behind
            # the agent, which lowers or refuses the level itself (the Board says the same as a warning).
            problem = CLOUD_MODELS.effort_problem(a.agent, model, effort)
            if problem:
                print(f"agent-sandbox: warning: {problem} (passed on: the agent lowers or refuses it itself)",
                      file=sys.stderr)
    given =a.agent_args[:a.agent_args.index("--")] if "--" in a.agent_args else a.agent_args
    # nanobot's -m is its one message (nanobot -m TEXT), not a model.
    model_flags = ("--model",) if a.agent == "nanobot" else ("--model", "-m")
    for option, value, flags in (("--model", model, model_flags), ("--effort", effort, ("--effort",))):
        if value is not None and any(arg in flags or arg.startswith(f"{flags[0]}=") for arg in given):
            raise ValueError(f"{option} is given twice: as the launcher's option and in the agent's arguments")


def check_show_thinking(a):
    """--show-thinking: refused for an agent without a switch for it (THINKING_NONE says what it offers), and for
    Codex not together with the same keys in the agent's own arguments."""
    value = getattr(a, "show_thinking", None)
    if value is None:
        return
    if a.agent in THINKING_NONE:
        raise option_ways(a, f"--show-thinking: {THINKING_NONE[a.agent]}; start without --show-thinking",
                          "--show-thinking", [])  # (the start without it, a way of the plan - dead-end round R11)
    given = a.agent_args[:a.agent_args.index("--")] if "--" in a.agent_args else a.agent_args
    if a.agent == "codex" and any(re.match(r"(?:hide_agent_reasoning|show_raw_agent_reasoning)\s*=", arg)
                                  for arg in given):
        raise ValueError("--show-thinking is given twice: as the launcher's option and as Codex's -c "
                         "hide_agent_reasoning/show_raw_agent_reasoning")


def thinking_shown(a):
    """True (shown) or False (hidden) when --show-thinking chose for this agent, else None (the agent's default)."""
    value = getattr(a, "show_thinking", None)
    if value is None or a.agent not in AGENT_THINKING or getattr(a, "helper_of", None):
        return None
    return value == "on"


def thinking_args(a):
    """The agent's own arguments for --show-thinking (Claude Code's --settings, Codex's -c keys); the others take it
    from their configuration (OpenCode's kv.json, Hermes', Goose's) or sandbox-ai's chat (DSH)."""
    shown = thinking_shown(a)
    if shown is None or a.binary is not None or a.probe:
        return []
    if a.agent == "claude":
        return ["--settings", json.dumps({"showThinkingSummaries": shown})]
    if a.agent == "codex":
        return ["-c", f"hide_agent_reasoning={'false' if shown else 'true'}",
                "-c", f"show_raw_agent_reasoning={'true' if shown else 'false'}"]
    if a.agent == "omp":
        return [] if shown else ["--hide-thinking"]
    return []


def thinking_plan(a):
    """The dry run's "show_thinking": the choice, the agent's default and its switch (or why it has none)."""
    switch = AGENT_THINKING.get(a.agent)
    return {"value": getattr(a, "show_thinking", None), "agent_default": switch[0] if switch else None,
            "switch": switch[1] if switch else None, "none": THINKING_NONE.get(a.agent),
            "arguments": thinking_args(a)}


OPENCODE_KV = ".local/state/opencode/kv.json"  # OpenCode's TUI state (XDG_STATE_HOME/opencode): thinking_mode


def opencode_thinking(home, shown):
    """OpenCode's thinking_mode ("show" or "hide") in the sandbox HOME's kv.json, the rest of it kept."""
    def apply(document):
        mode = "show" if shown else "hide"
        if document.get("thinking_mode") == mode:
            return False
        document["thinking_mode"] = mode
        return True
    problem = update_json_defaults(home, OPENCODE_KV, apply)
    if problem:
        print(f"agent-sandbox: --show-thinking: left sandbox ~/{OPENCODE_KV} unchanged ({problem})", file=sys.stderr)


def opencode2_thinking_apply(shown):
    """apply(document) for update_json_defaults: OpenCode 2's session.thinking and mini.thinking ("show" or "hide")
    in its cli.json DOCUMENT, every other key kept; whether it changed anything."""
    mode = "show" if shown else "hide"

    def apply(document):
        changed = False
        for section in ("session", "mini"):
            part = document.get(section)
            if isinstance(part, dict) and part.get("thinking") == mode:
                continue
            document[section] = {**(part if isinstance(part, dict) else {}), "thinking": mode}
            changed = True
        return changed
    return apply


def pi_thinking_apply(shown):
    """apply(document) for update_json_defaults: Pi's hideThinkingBlock (the opposite of SHOWN) in its settings.json
    DOCUMENT, every other setting kept; whether it changed anything."""
    def apply(document):
        if document.get("hideThinkingBlock") is (not shown):
            return False
        document["hideThinkingBlock"] = not shown
        return True
    return apply


# --show-thinking of the agents that keep it in a settings file of the user's (AGENT_THINKING): {agent: (the file in
# the sandbox HOME, apply(shown))}. The rest of the file stays, and what the agent's own toggle saves there later too.
# OpenCode 2 migrates OpenCode 1's tui.json and kv.json into its cli.json only while it has none.
HOME_THINKING = {"opencode2": (".config/opencode/cli.json", opencode2_thinking_apply),
                 "pi": (".pi/agent/settings.json", pi_thinking_apply)}


def home_thinking(home, agent, shown):
    """--show-thinking of AGENT (HOME_THINKING: OpenCode 2's cli.json, Pi's settings.json) in the sandbox HOME, the
    rest of the file kept; a file that cannot be read is left as it is, and the start says so."""
    relative, apply = HOME_THINKING[agent]
    problem = update_json_defaults(home, relative, apply(shown))
    if problem:
        print(f"agent-sandbox: --show-thinking: left sandbox ~/{relative} unchanged ({problem})", file=sys.stderr)


def model_effort_args(a):
    """The agent's own arguments for --model and --effort."""
    args, model, effort = [], getattr(keyed_view(a), "model", None), getattr(a, "effort", None)
    # DSH's model: its default-model row in the patch (dsh.model_rows); Goose's: GOOSE_MODEL (goose.environment);
    # OpenHands': its settings (openhands.llm_settings);
    # nanobot's: agents.defaults.model in sandbox-ai's settings (nanobot.managed_config);
    # Letta Code's and Pi's with --llm: its provider's model (llm.agent_arguments).
    # OpenCode 2's: its configuration layer's "model" (opencode2.config_content; its TUI has no model option).
    if model and a.agent not in ("dsh", "goose", "openhands", "nanobot", "opencode2", "zcode") and not (a.agent in ("letta", "pi", "omp", "vibe") and getattr(a, "llm", None)):
        args += ["--model", model]
    if effort:  # Qwen Code's: model.reasoningEffort in its system settings (qwen.managed_settings)
        if a.agent == "claude":
            args += ["--effort", effort]
        elif a.agent == "codex":
            args += ["-c", f"model_reasoning_effort={effort}"]
        elif a.agent == "hermes":
            args += ["--reasoning", effort]
        elif a.agent in ("pi", "omp", "vibe"):
            args += ["--thinking", effort]
    return args


def instructions_arguments(a):
    """The agent's own arguments that replace its built-in prompt with the instructions (instructions_replacement), for the
    agents that take them as arguments: Claude Code --system-prompt TEXT, Codex -c model_instructions_file=FILE, Pi and
    oh-my-pi --system-prompt FILE (text or file), Letta Code --system-custom TEXT (a new agent's). OpenCode's agent
    prompt, Qwen Code's QWEN_SYSTEM_MD and DeepSeek Harness' persona are set in the configuration (opencode_content,
    agent_environment, dsh.patch). Yours after them win."""
    text = instructions_replacement(a)
    if text is None:
        return []
    path = load_prompts_module().SESSION_PATH
    return {"claude": ["--system-prompt", text],
            "codex": ["-c", "model_instructions_file=" + toml_string(path)],
            "pi": ["--system-prompt", path], "omp": ["--system-prompt", path],
            "letta": ["--system-custom", text]}.get(a.agent, [])


def agent_command(a, binary):
    args = list(a.agent_args)
    if a.agent == "codex" and a.binary is None and not a.probe and not getattr(a, "helper_of", None):
        # Just before your own arguments (-c is global: before a subcommand too), after everything the launcher
        # adds: over every config.toml, telemetry is always off.
        args = [*codex_telemetry_args(telemetry_level(a)), *args]
        # The network note as a developer message of its own: over your config.toml's developer_instructions for
        # this run; your own -c developer_instructions=... after it wins.
        # (joined after your own developer_instructions of the sandbox HOME's config.toml: codex_own_instructions)
        if start_note(a):
            args = ["-c", "developer_instructions=" + toml_string(
                joined_text(getattr(a, "codex_own_instructions", None), start_note(a))), *args]
    # A helper's command is its server (python3): agent_mcp.py gives the agent its flags for each task.
    if a.dangerously_skip_permissions and not a.probe and not getattr(a, "helper_of", None):
        args = [flag for flag in DANGER_ARGS[a.agent] if flag not in args] + args
    # Codex's native sandbox cannot create its UID map inside the verified
    # outer namespaces. Use the external boundary unless explicitly overridden.
    if a.agent == "codex" and a.binary is None and not a.probe:
        options = args[:args.index("--")] if "--" in args else args
        explicit = any(value in ("--sandbox", "-s", "--dangerously-bypass-approvals-and-sandbox")
                       or value.startswith("--sandbox=") or value.startswith("-s") and len(value) > 2
                       for value in options)
        if not explicit:
            args = ["--sandbox", "danger-full-access", *args]
    if stdio_mcp_names(a) and a.binary is None and not a.probe:
        if a.agent in ("claude", "qwen"):
            # Claude Code reads --mcp-config's values up to the next option: a task right after it was taken as a
            # second config ("MCP config file not found: /work/The APKs are ...", user 2026-12-09). After the agent's
            # own arguments - before a `--` of theirs - it takes nothing else. Qwen Code (a gemini-cli fork, its
            # --mcp-config a list option too) the same.
            end = args.index("--") if "--" in args else len(args)
            args = [*args[:end], *mcp_agent_args(a), *args[end:]]
        else:
            args = [*mcp_agent_args(a), *args]
    launchers = []
    if a.llm and a.binary is None and not a.probe:
        launchers = list(load_llm_module().agent_arguments(a))
        args = [*launchers, *args]
    if a.agent == "qwen" and a.binary is None and not getattr(a, "helper_of", None) and start_note(a):
        # Qwen Code takes one --append-system-prompt: the loop guard's text (--llm) and the start's note share it.
        if launchers[:1] == ["--append-system-prompt"]:
            args[1] = joined_text(args[1], start_note(a))
        else:
            args = ["--append-system-prompt", start_note(a), *args]
    if a.binary is None and not a.probe and not getattr(a, "helper_of", None):
        args = [*instructions_arguments(a), *model_effort_args(a), *thinking_args(a), *args]
    if a.agent == "qwen" and a.binary is None and not a.probe and not getattr(a, "helper_of", None):
        # While rules hold no extension loads: their hooks would run after the rule check (qwen.extension_args)
        args = [*load_qwen_module().extension_args(a, hooks_active(a)), *args]
    if a.agent == "dsh" and a.binary is None and not a.probe and not getattr(a, "helper_of", None):
        # sandbox-ai's patch after the profile; none: the chat in the terminal (its web UI beside it with --browser,
        # on a loopback port nothing else takes)
        args = load_dsh_module().command_args(args, dsh_web_port(a))
        # The chat or the web UI through their window's script: what DSH offers said, the web UI's URL masked or
        # opened in the session browser.
        return load_dsh_module().command(a, binary, args, dsh_session_browser(a), dsh_web_port(a))
    if a.agent == "goose" and a.binary is None and not a.probe and not getattr(a, "helper_of", None):
        return load_goose_module().command(a, binary, args)  # the enabled background parts first, then Goose
    if a.agent == "openhands" and a.binary is None and not a.probe and not getattr(a, "helper_of", None):
        args = load_openhands_module().command_args(args)  # none: the Canvas on the sandbox's loopback
    if a.agent == "nanobot" and a.binary is None and not a.probe and not getattr(a, "helper_of", None):
        args = load_nanobot_module().command_args(args)  # nanobot webui: --no-open (no browser in its container)
    if a.agent == "letta" and a.binary is None and not a.probe and not getattr(a, "helper_of", None):
        return load_letta_module().command(a, binary, args)  # sandbox-ai's start script, then Letta Code
    if hermes_managed(a):  # Hermes' shared-metrics question answered first, in every mode (hermes.start_command)
        return load_hermes_module().start_command(binary, args)
    return [binary, *args]


AGENT_RESTART_FILE = "agent-restart.sh"  # in the session directory: /sandbox/session/agent-restart.sh, read-only
# The agents whose MCP servers are on their command line only (Codex: -c mcp_servers...): a server attached while the
# run goes on (sandbox-ai mcp attach --live) is on the command line of its restart inside the sandbox through the
# session's AGENT_LIVE_MCP_FILE (written by mcp.py, one word per line; read by the restart script). Reported live: a
# Codex session given a server while it ran was restarted with `resume --restart` - its sandbox ended (exit 143).
LIVE_MCP_ARG_AGENTS = ("codex",)
AGENT_LIVE_MCP_FILE = "agent-live-mcp.args"
AGENT_LIVE_MCP_TARGET = f"/sandbox/session/{AGENT_LIVE_MCP_FILE}"


def agent_restart_script(a, binary):
    """The shell script (or None) `sandbox-ai kits restart-agent` runs in the agent's tmux window (tmux respawn-window,
    through the sandbox's shell relay: inside the agent's confinement, never on the host) to start the agent again
    in the sandbox that goes on running - its network, its MCP servers' relays and its kits stay; its conversation
    continues (sessions.restart_args: the agent's continue flags, its options kept, a one-shot task or a first prompt
    not given again). The agent's command as the start built it (agent_command, companion_prelude) with those
    arguments, and its exit status written for the session's end as the start's window writes it. Only for a
    detached tmux session (a kept start's terminal) that runs the agent itself. For LIVE_MCP_ARG_AGENTS the words of
    the servers attached live (AGENT_LIVE_MCP_TARGET, one per line, when there is one) come right after the agent's
    program: Codex's -c options are global, before its subcommand."""
    if not a.tmux_socket_dir or not runs_agent(a) or getattr(a, "helper_of", None) or a.probe:
        return None
    again = copy.copy(a)
    again.agent_args = load_sessions_module().restart_args(
        {"agent": a.agent, "agent_args": list(a.agent_args), "options": [], "ready": True})
    command = with_companion_prelude(again, agent_command(again, binary))
    # (the agent's program behind the confinement of its window: it has no way to the tmux server's socket, the shell
    # window beside it; this script's own lines after it are not confined: runtime.confined_agent)
    confinement = shlex.join(RUNTIME.confined_agent([])) + " "
    line, live = confinement + shlex.join(command), ""
    if a.agent in LIVE_MCP_ARG_AGENTS and binary in command:
        at = command.index(binary) + 1
        live = (f"set --\nif [ -f {AGENT_LIVE_MCP_TARGET} ]; then\n"
                f'  while IFS= read -r word; do set -- "$@" "$word"; done < {AGENT_LIVE_MCP_TARGET}\nfi\n')
        line = confinement + shlex.join(command[:at]) + ' "$@"' + (" " + shlex.join(command[at:]) if command[at:] else "")
    return ("# sandbox-ai: the agent started again in its tmux window (sandbox-ai kits restart-agent); its conversation "
            "continues\n" + live + line + f'\nprintf "%s %s" "$?" "$(date +%s)" > {RUNTIME.AGENT_EXIT}\n')


def toolchain_mounts(a, session):
    """[(host, sandbox, "ro")]: the session's folder toolchains/ at /opt/toolchains (every start has it: the wrappers
    of the toolchains' commands, their variables, and the mount point `sandbox-ai toolchain attach` mounts one on
    while the sandbox runs), the store's tree of each --toolchain on it, and - with Podman - the file that puts the
    wrappers' folder back on a login shell's PATH (the image's /etc/profile resets it). [] for a session directory
    without the folder (prepare_toolchains made none)."""
    module = load_toolchains_module()
    folder = module.session_folder(session)
    if not folder.is_dir():
        return []
    found = [(folder, module.MOUNT, "ro")]
    found += [(source, target, "ro") for source, target in module.start_mounts(toolchain_entries(a))]
    if a.backend == "podman":
        found.append((folder / "profile.sh", module.PROFILE_TARGET, "ro"))
    return found


MCP_EXCHANGE_DIR = "/mcp"  # the agent's sandbox: /mcp/SERVER is the exchange folder of an MCP server (its /work)


def exchange_mounts(a, session):
    """[(host, sandbox, mode)]: the session's exchange folders of the MCP servers (mcp.exchange_base: exchange/ of the kept
    start's directory, else of the run) in the agent's sandbox: /mcp, a read-only folder of mount points (nothing can be
    added to it, nothing in it renamed), and on each server's mount point /mcp/SERVER its folder, writable - the folder
    the server has as /work (the default of /work: copy there what the server shall work on, what it writes appears
    there). Each folder is a mount of its own: the agent cannot rename /mcp/SERVER and put a link in its place (review
    0.2.80 E and F: the server's container would have had what the link names as its /work, mounted by its path some
    hundred milliseconds after the bridge's look at it). The servers are those the start names (mcp.start_exchange_folders)
    and those whose folder is there; one attached while the start runs (`mcp attach --live`, `mcp change`) gets its folder
    mounted into the running sandbox on its mount point (mcp.mount_exchange_live). [] for a probe, an MCP server's own
    start, a start without a base (neither kept nor with a run id), and where the folders cannot be made."""
    if a.probe or a.mcp_socket_dir:
        return []
    mcp = load_mcp_module()
    base = mcp.exchange_base(a)
    if base is None:
        return []
    try:
        named = [server for server, folder in sorted(mcp.start_exchange_folders(a).items())
                 if folder.parent == base / "exchange" and re.fullmatch(mcp.MCP_NAME_PATTERN, server)]
        return mcp.exchange_module().agent_mounts(base, getattr(a, "dry_run", False), named)
    except ValueError as exc:
        LOG.warning("mcp", f"the exchange folders of the MCP servers ({base}) could not be mounted", exc)
        return []


def prepare_toolchains(a, session):
    """The session's folder toolchains/ (toolchains.write_session): the wrappers and variables of the start's
    toolchains, each mount point. The notes on commands two toolchains name."""
    return load_toolchains_module().write_session(load_toolchains_module().session_folder(session),
                                                  toolchain_entries(a))


def mount_option(src, dest, mode, nosuid=True):
    if any(c in str(src) + dest for c in (",", "\n", "\r")):
        raise ValueError("Podman bind paths cannot contain commas or newlines")
    # nodev: device files inside a mounted tree stay unusable (devices only through --device). nosuid: a setuid or
    # setgid file, or one with file capabilities, in a folder of yours gives nothing inside the sandbox - whoever
    # made it (the agent in an earlier run, one of its IDs with --nested-containers, you). The agent's processes
    # cannot gain a privilege anyway (no_new_privs); the supervisor's side is not run from these folders. Every
    # start has it since 0.1.121 (runtime.MOUNT_FLAGS: the guard looks at the flags inside Firejail).
    return ["--mount", f"type=bind,src={src},dst={dest},{'ro' if mode == 'ro' else 'rw'},nodev"
                       + (",nosuid" if nosuid else "")]


SYSCALL_FILTER_ENV = "SANDBOX_AI_SYSCALL_FILTER"  # off: Firejail's filter alone, as before 0.1.121
# What is left on the disk behind a folder a run writes, or behind its records, before it is said (the modes up to
# medium) or the run is ended (high, paranoid): bytes, and files that can still be made. (runtime.watch_disk)
DISK_RESERVE = {"warn": (256 << 20, 2000), "stop": (512 << 20, 5000)}


def strict_mode(a):
    return getattr(a, "mode", None) in MODES.STRICT


def lsm_value_ok(value):
    """The policy's "lsm": one of {"apparmor": PROFILE} and {"selinux": TYPE}, the name plain (it becomes part of
    an option of Podman)."""
    return isinstance(value, dict) and len(value) == 1 and next(iter(value)) in ("apparmor", "selinux") and \
        isinstance(next(iter(value.values())), str) and \
        re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", next(iter(value.values()))) is not None and \
        next(iter(value.values())) != "unconfined"


def lsm_options(a):
    """Podman's options for the container's confinement by the host's security module. Without the administrator's
    policy none is applied (the supervisor mounts, makes namespaces and loads the firewall, which the engines' ready
    profiles refuse, and rootless Podman can load none of its own): AppArmor unconfined, SELinux labels off. The
    policy's "lsm" names the one the administrator made for sandboxes: the container is started in it, and its
    supervisor starts nothing when it finds itself outside (runtime.lsm_problem)."""
    wanted = getattr(a, "policy_lsm", None) or {}
    return ["--security-opt=apparmor=" + wanted.get("apparmor", "unconfined"),
            "--security-opt=label=" + (f"type:{wanted['selinux']}" if "selinux" in wanted else "disable")]


def syscall_filter(a, environ=None):
    """"on" or "off": sandbox-ai's own system call filters for this start (runtime.own_filter: io_uring, new
    namespaces, socket families, calls a newer kernel adds). On, unless you switch them off for a program that
    needs what they refuse (SANDBOX_AI_SYSCALL_FILTER=off: Firejail's filter alone, as before 0.1.121) - which
    the security modes high and paranoid refuse."""
    value = (os.environ if environ is None else environ).get(SYSCALL_FILTER_ENV, "").strip().lower() or "on"
    if value not in RUNTIME.SYSCALL_FILTERS:
        raise ValueError(f"{SYSCALL_FILTER_ENV} is one of {', '.join(RUNTIME.SYSCALL_FILTERS)}, not {value!r}")
    if value == "off" and strict_mode(a):
        raise ValueError(f"{SYSCALL_FILTER_ENV}=off widens the security mode {a.mode}: the agent would reach io_uring, "
                         "new namespaces and every socket family of your host's kernel; start without it, or in "
                         "the mode medium")
    return value


def host_folders(a):
    """{sandbox path: flags} of the host folders this start gives the agent (its HOME, the workspaces, --mount):
    what each must be mounted with, for the guard to check inside Firejail (runtime.check_mounts)."""
    try:  # /mcp and each server's folder (review 0.2.80 F); none where they cannot be told
        exchange = [dest for _, dest, _ in exchange_mounts(a, None)]
    except (TypeError, AttributeError, OSError, ValueError):
        exchange = []
    targets = ["/root", *(dest for _, dest in workspace_targets(a)), *(parse_mount(value)[1] for value in a.mount),
               *exchange]
    return {dest: list(RUNTIME.MOUNT_FLAGS) for dest in dict.fromkeys(targets)}


def disk_watch(a):
    """What the supervisor watches the disks for (runtime.watch_disk): the folders the agent writes (its HOME, the
    writable workspaces and mounts) and the run's own records (log and control directory), the reserve, and what
    happens below it - said in the modes up to medium, the run ended in high and paranoid."""
    paths = ["/root", *(dest for index, (_, dest) in enumerate(workspace_targets(a))
                        if workspace_mode(a, index) == "rw"),
             *(parse_mount(value)[1] for value in a.mount if parse_mount(value)[2] == "rw"),
             str(LOG_DIR), str(CONTROL_DIR)]
    act = "stop" if strict_mode(a) else "warn"
    reserve, files = DISK_RESERVE[act]
    return {"paths": list(dict.fromkeys(paths)), "reserve": reserve, "files": files, "act": act}


def isolation_config(a):
    """The session configuration's "isolation" (runtime.isolation_settings): what the supervisor and the guard hold
    the run's isolation to. "strict": a mode in which nothing starts without each part."""
    wanted = getattr(a, "policy_lsm", None)
    return {"strict": strict_mode(a), "syscall_filter": syscall_filter(a), "mounts": host_folders(a),
            "disk": disk_watch(a), **({"lsm": dict(wanted)} if wanted else {}),
            # (a start in the mode open - Pentest Mode's restart: the agent keeps NET_RAW and packet sockets - nmap -sS
            # and -O, scapy, arping, raw ICMP; the user 2026-12-30)
            **({"raw_sockets": True} if MODES.open_addresses(a) else {})}


def host_lsm(security=Path("/sys/kernel/security"), selinux=Path("/sys/fs/selinux/enforce")):
    """The security modules of this host that confine programs: ["apparmor"], ["selinux"], both or none."""
    try:
        active = set(security.joinpath("lsm").read_text().strip().split(","))
    except OSError:
        active = set()
    found = [name for name in ("apparmor", "selinux") if name in active]
    if "selinux" not in found and selinux.exists():
        found.append("selinux")
    return found


def isolation_plan(a):
    """The dry run's account of the run's isolation: the filters by name with their SHA-256 on this machine, what
    the host folders are mounted with, the disk watch, and the container's confinement."""
    filters = {}
    if syscall_filter(a) == "on" and os.uname().machine in RUNTIME.SECCOMP_MACHINES:
        for name, policy in (("container", RUNTIME.seccomp_policy("container")),
                             ("sandbox", RUNTIME.seccomp_policy("sandbox", nested=nested(a),
                                                                raw=bool(isolation_config(a).get("raw_sockets"))))):
            account = RUNTIME.seccomp_account(policy)
            filters[name] = {key: account[key] for key in ("sha256", "instructions", "new_namespaces",
                                                           "socket_families", "netlink_protocols", "unknown_calls")}
    return {"strict": strict_mode(a), "syscall_filter": syscall_filter(a), "filters": filters,
            "firejail": ["--seccomp", "--caps.keep=net_raw" if isolation_config(a).get("raw_sockets") else
                         "--caps.drop=all", "--nonewprivs",
                         *RUNTIME.firejail_narrowing("--restrict-namespaces --protocol=", nested(a),
                                                     {"syscall_filter": syscall_filter(a),
                                                      **({"raw_sockets": True}
                                                         if isolation_config(a).get("raw_sockets") else {})},
                                                     BWRAP_FIREJAIL_HELPERS if a.backend == "bwrap" else None)],
            "host_folders": host_folders(a), "disk": disk_watch(a),
            "lsm": getattr(a, "policy_lsm", None) or "unconfined",
            "manifest": f"{RUNTIME.ISOLATION_FILE} in the run's log directory (what the supervisor found at the start)"}


# With bwrap Firejail runs the host's own helpers, which belong to a root the sandbox's user namespace does not map
# (runtime.firejail_helpers_unusable): its --protocol and --restrict-namespaces are left out there.
BWRAP_FIREJAIL_HELPERS = "bwrap: Firejail's helpers belong to the host's root, whom the sandbox does not map"


def isolation_notes(a):
    """What a start says about its isolation: that you switched sandbox-ai's own filters off, and - in the modes
    high and paranoid, which are chosen for what they hold - what this host does not give them."""
    notes = []
    if syscall_filter(a) == "off":
        notes.append(f"warning: {SYSCALL_FILTER_ENV}=off: sandbox-ai's own system call filters are not installed - "
                     "the agent reaches io_uring, new namespaces and every socket family of this host's kernel "
                     "(Firejail's filter alone, as before 0.1.121)")
    if strict_mode(a) and not getattr(a, "policy_lsm", None) and local_engine(a) and sys.platform != "darwin":
        modules = " or ".join({"apparmor": "AppArmor", "selinux": "SELinux"}[name] for name in host_lsm())
        notes.append(f"note: security mode {a.mode}: the sandbox is not confined by {modules or 'AppArmor or SELinux'}"
                     " (rootless Podman loads no profile of its own; the administrator's policy key \"lsm\" names "
                     "one, see sandbox-ai doctor); its namespaces, its filters and its empty capability set hold "
                     "without it")
    if strict_mode(a):
        notes.append(f"note: security mode {a.mode}: nothing but the disk limits what the run writes (a quota is "
                     f"the host's to set); it is ended when less than {DISK_RESERVE['stop'][0] >> 20} MiB are free "
                     "behind a folder it writes or behind its records")
    return notes


def pod_commands(a, name, session, home):
    create = podman_command(a, "pod", "create", "--name", name,
              "--infra-image", a.image, "--infra-command", "/usr/bin/sleep infinity",
              # Rootless: the user namespace of rootless Podman itself, root in it = the host user, the
              # rest = the delegated subuids (what keep-id:uid=0,gid=0 means; Podman before 5.2 writes a
              # zero-length gid_map line for that and fails, e.g. 4.9 on Ubuntu 24.04).
              "--userns=host", "--share=net,ipc,uts",
              # ping without CAP_NET_RAW (ICMP datagram sockets) for the sandbox's root group, as Podman
              # sets for single containers; a pod's network namespace does not get it on Podman 4.
              "--sysctl=net.ipv4.ping_group_range=0 0",
              "--network", pod_network(a))
    if a.gui or a.gui_wayland or getattr(a, "browser_container", None):
        # Chromium-based apps exhaust Podman's default 64 MB /dev/shm.
        create += ["--shm-size=1g"]
    owner = pod_owner(a)
    if owner:
        create += ["--label", f"{SESSION_LABEL}={owner}"]
    # sandbox-ai's own pod (liveness.py): `sandbox-ai gc` removes it once it is left over, never anyone else's.
    create += ["--label", f"{RUN_LABEL}={name[len('agent-'):] if name.startswith('agent-') else name}"]
    if a.ip:
        create += ["--ip", a.ip]
    if a.ip6:
        create += ["--ip6", a.ip6]
    run = podman_command(a, "run", "--rm", "--pull=never", "--pod", name, "--user=0:0",
           "--read-only", "--cap-drop=ALL", "--security-opt=seccomp=unconfined", *lsm_options(a),
           "--tmpfs=/run:rw,nosuid,nodev", f"--tmpfs=/tmp:rw,nosuid,nodev{tmp_mount_size(a)}",
           f"--tmpfs=/var/tmp:rw,nosuid,nodev{tmp_mount_size(a)}",
           f"--tmpfs={WORKSPACES_DIR}:{WORKSPACES_TMPFS}", "--workdir=/work", "--interactive")
    limits = enforced_limits(a)[0]
    if "memory" in limits:
        # Its swap said, never left to Podman's default (twice --memory): --swap, else as much as the memory (as
        # Bubblewrap's MemorySwapMax and `sandbox-ai limits` keep it; podman_memory_swap).
        run += ["--memory", limits["memory"], "--memory-swap", podman_memory_swap(limits)]
    if "cpus" in limits:
        run += ["--cpus", limits["cpus"]]
    if "pids" in limits:
        run += ["--pids-limit", str(limits["pids"])]
    # The bootstrap's DNS logging stub binds port 53; Firejail drops it again.
    if a.pod_name or on_machine(a):
        # Named so that `sandbox-ai attach` can exec into it (macOS: also `sandbox-ai net`, run.json "container").
        run += ["--name", f"{name}-agent"]
    for cap in CAPS + (["NET_BIND_SERVICE"] if a.log_dir else []) + (
            ["NET_RAW"] if isolation_config(a).get("raw_sockets") else []):  # (Firejail keeps it for the agent then)
        run += ["--cap-add", cap]
    if nested(a):
        # The supervisor maps the sandbox's root into the agent's own user namespace (runtime.nested_setup): the
        # kernel asks CAP_SETFCAP for that. Firejail drops it with all the others before the agent runs.
        run += ["--cap-add", "SETFCAP"]
        for path in nested_devices(a):
            run += ["--device", path]
    if sys.stdin.isatty() and sys.stdout.isatty():
        run += ["--tty"]
    bindings = [(HERE / "runtime.py", "/sandbox/runtime.py", "ro"), *((HERE / part, f"/sandbox/{part}", "ro") for part in RUNTIME.PARTS),
                (HERE / "mcp_bridge.py", MCP_BRIDGE_PATH, "ro"),  # the agent's MCP bridge: runtime.py's, small
                (HERE / "agent_helpers.py", AGENT_HELPERS_PATH, "ro"),  # its hooks, Git helper ...: runtime.py's, small
                # The Public Suffix List beside it: the supervisor checks host wildcards against it (runtime.py).
                *([(HERE / "public_suffix_list.dat", "/sandbox/public_suffix_list.dat", "ro")]
                  if (HERE / "public_suffix_list.dat").is_file() else []),
                # What hosts are (runtime.host_kind): the label of a question the supervisor asks; a label, no verdict.
                *([(HERE / "host_kinds.json", "/sandbox/host_kinds.json", "ro")]
                  if (HERE / "host_kinds.json").is_file() else []),
                # The HTTP/3 gateway beside runtime.py, its third-party parts (stage 2: runtime_18_quic.py, quic_folder)
                *([(HERE / "quic_gateway.py", "/sandbox/quic_gateway.py", "ro"), (quic_folder(a), "/sandbox/quic", "ro")]
                  if quic_folder(a) else []),
                (session, "/sandbox/session", "ro"), (home, "/root", "rw"),
                *((Path(src).expanduser().resolve(), dest, workspace_mode(a, index))
                  for index, (src, dest) in enumerate(workspace_targets(a))),
                *hidden_mounts(a, session),  # --hide: over what it matches in the workspaces, after them
                (session / "hosts", "/etc/hosts", "ro"),
                (session / "resolv.conf", "/etc/resolv.conf", "ro"),
                (session / "nsswitch.conf", "/etc/nsswitch.conf", "ro")]
    bindings += toolchain_mounts(a, session)
    bindings += exchange_mounts(a, session)  # /mcp/SERVER: the folder an MCP server has as its /work
    bindings += [parse_mount(value) for value in a.mount]
    # Kits after /root, so that they lie on top of the sandbox HOME.
    bindings += [(src, dest, mode) for src, dest, mode in getattr(a, "kit_mounts", [])]
    if a.log_dir:
        bindings.append((a.log_dir.expanduser().resolve(), str(LOG_DIR), "rw"))
    if a.gui_vnc:
        bindings.append((a.gui_vnc.expanduser().resolve(), str(VNC_DIR), "rw"))
    if a.tmux_socket_dir and on_machine(a):
        # macOS: the terminal relay's socket stays in the VM (a socket does not cross its shared folders); the host
        # attaches through podman exec (sessions.attach).
        run += [f"--tmpfs={TMUX_DIR}:rw,nosuid,nodev,mode=0700"]
    elif a.tmux_socket_dir:
        bindings.append((a.tmux_socket_dir.expanduser().resolve(), TMUX_DIR, "rw"))
    if a.mcp_socket_dir and on_machine(a):
        # macOS: an MCP server's socket in a Podman volume in the VM, where its agents' sandboxes reach it (a socket
        # does not cross the VM's shared folders).
        run += ["--mount", f"type=volume,src={mcp_volume(a.mcp_socket_dir)},dst={MCP_SERVE_DIR}"]
    elif a.mcp_socket_dir:
        bindings.append((a.mcp_socket_dir.expanduser().resolve(), MCP_SERVE_DIR, "rw"))
    if a.mcp_approvals_dir:
        bindings.append((a.mcp_approvals_dir.expanduser().resolve(), MCP_APPROVALS_DIR, "ro"))
    for name in dict.fromkeys(a.mcp):  # reached through the supervisor's relay (MCP_AGENT_DIR), never directly
        if on_machine(a):
            run += ["--mount", f"type=volume,src={mcp_volume(mcp_socket_dir(mcp_instance(a, name)))},"
                               f"dst={MCP_UPSTREAM_DIR}/{name},ro"]
        else:
            bindings.append((mcp_socket_dir(mcp_instance(a, name)), f"{MCP_UPSTREAM_DIR}/{name}", "ro"))
    if hook_mount(a, session):  # the agent's managed configuration: its hooks, which it cannot change
        bindings.append((*hook_mount(a, session), "ro"))
    if hermes_guarded(a):  # Hermes' telemetry guard in its site-packages: never switchable, not even in the sandbox
        bindings += [(source, target, "ro") for source, target in load_hermes_module().guard_mounts(session)]
    for source, target in companion_hook_mounts(a, session):
        bindings.append((source, target, "ro"))
    for source, target in companion_managed_mounts(a, session):  # Hermes', Qwen Code's ... --with: read-only too
        bindings.append((source, target, "ro"))
    # The guard of the agents' commands and their managed configuration: telemetry never switchable in the sandbox.
    bindings += [(source, target, "ro") for source, target in telemetry_guard_mounts(a, session)]
    if a.gui_wayland:
        bindings.append((wayland_socket(), WAYLAND_TARGET, "rw"))
    if getattr(a, "proxy_dir", None):
        bindings.append((a.proxy_dir, str(PROXY_DIR), "ro"))
        if package_guard_mount(a):  # the package guard's lists, for the proxy alone (hidden from the agent)
            bindings.append((package_guard_mount(a), str(PACKAGES_DIR), "ro"))
    if dns_lists_mount(a):  # the DNS blocklists, for the proxy and the DNS stub (hidden from the agent)
        bindings.append((dns_lists_mount(a), str(DNS_LISTS_DIR), "ro"))
    if nested(a):
        bindings.append((session / "containers" / "containers.conf", NESTED_CONF_DROPIN, "ro"))
    if getattr(a, "control_dir", None):
        bindings.append((a.control_dir, str(CONTROL_DIR), "rw"))
    if getattr(a, "browser_dir", None) and on_machine(a):
        # macOS: the supervisor serves the browser socket in the VM (runtime.browser_relay), the host reads requests
        # from the control directory.
        run += [f"--tmpfs={BROWSER_DIR}:rw,nosuid,nodev,mode=0755"]
    elif getattr(a, "browser_dir", None):
        bindings.append((a.browser_dir, str(BROWSER_DIR), "ro"))
    for src, dest, mode in bindings:
        run += mount_option(src, dest, mode)
    run += load_cairn_module().agent_mounts(a, launcher_namespace())  # --cairn: the relay and its socket's folder
    for path, kind in devices(a):
        # A directory as a bind mount, not --device: Podman would copy only the devices present now.
        run += ["--mount", f"type=bind,src={path},dst={path},rw,dev,nosuid"] \
            if kind == "dir" else ["--device", path]
    for key, value in base_env().items():
        run += ["--env", f"{key}={value}"]
    run += [f"--entrypoint={RUNTIME.SUPERVISOR_PYTHON[0]}", a.image, *RUNTIME.SUPERVISOR_PYTHON[1:],
            "/sandbox/runtime.py", "--internal-bootstrap"]
    return create, run


# --nested-containers: the agent runs containers itself as root of a user namespace of its own, which the supervisor
# makes before Firejail starts (runtime.nested_setup). The devices the engines inside need, where this host has them
# (without /dev/fuse the images are stored by copying, "vfs"):
NESTED_DEVICES = ("/dev/fuse", "/dev/net/tun")
NESTED_ENV = {"CONTAINERS_STORAGE_CONF": "/sandbox/session/containers/storage.conf",
              # A build's RUN steps in a chroot of their own (no further namespaces of their own to set up).
              "BUILDAH_ISOLATION": "chroot"}
# The engines' configuration for the sandbox: a drop-in on top of the image's own containers.conf (CONTAINERS_CONF
# would replace it, and with it the distribution's choice of network backend and helper paths: Podman then looked
# for programs the image does not have and failed with "no such file or directory").
NESTED_CONF_DROPIN = "/etc/containers/containers.conf.d/90-sandbox-ai-nested.conf"
# Where the images and containers inside are kept: the sandbox's /tmp, a tmpfs (--tmp-size) that goes with the run,
# so that nothing owned by your subordinate IDs is left in a HOME or a workspace. (Not /var/tmp: inside Firejail that
# is a tmpfs of Firejail's own, noexec.)
NESTED_GRAPHROOT = "/tmp/containers/storage"


def nested(a):
    return bool(getattr(a, "nested_containers", False))


def nested_reserved_ids():
    """IDs that nothing in the agent's own user namespace maps to: the connection proxy's (the redirect to the proxy
    skips its connections), PulseAudio's, the proxy's HTTP/3 gateway's (no process of the agent's may signal it), tor's
    (the Tor kill switch lets tor's connections out) and Tor Browser's group (the agent's firewall lets that group reach
    Tor Browser's SocksPort, past the proxy: vpn.tor_browser_rules) and the session browser's (the supervisor names its
    sockets the browser's: runtime.Attribution)."""
    tor = load_vpn_module().runtime()
    return sorted({int(RUNTIME.PROXY_UID), int(RUNTIME.AUDIO_UID), int(RUNTIME.QUIC_UID), int(tor.TOR_UID),
                   int(tor.TOR_BROWSER_GID), int(RUNTIME.BROWSER_UID)})


def nested_devices(a):
    """NESTED_DEVICES this host has (on macOS and with --podman-url the engine's machine is asked, by Podman)."""
    return [path for path in NESTED_DEVICES if not local_engine(a) or os.path.exists(path)]


def nested_storage(a):
    return "overlay" if "/dev/fuse" in nested_devices(a) else "vfs"





def check_nested(a):
    """--nested-containers: Podman only, never behind Tor, and /dev/net/tun for the containers' networks."""
    if not nested(a):
        return
    if a.backend != "podman":
        raise backend_ways(a, "--nested-containers needs the Podman backend (the agent's user namespace is made in the "
                              "pod's container)", "--nested-containers")
    if a.podman_url:
        # (the way on here: the start without it; on that machine itself - a host of `sandbox-ai hosts` - it is checked
        # there)
        raise conflict_ways(a, "--nested-containers with --podman-url: the devices it needs are checked on this host; "
                               "start it on the machine of that Podman service", ["--nested-containers"])
    if tor_run(a):
        raise ValueError(f"--nested-containers is refused behind Tor (--vpn {a.vpn}): the kill switch would still "
                         "hold (tor's user is never mapped for the agent), but the namespaces and system calls it "
                         "opens reach far more of the kernel, and one kernel bug would show your address; start "
                         "without one of them")
    if local_engine(a) and "/dev/net/tun" not in nested_devices(a):
        lacking = ("--nested-containers needs /dev/net/tun on this host (the containers' networks: slirp4netns, "
                   "pasta): sudo modprobe tun")
        raise FIXES.Missing(lacking, [FIXES.fix(
            "host", "net-tun", "/dev/net/tun is not on this host (--nested-containers needs it for the containers' "
            "networks: slirp4netns, pasta)", "load the tun module", [["sudo", "modprobe", "tun"]],
            manual=FIXES.ROOT_WHY + " (at every boot: echo tun | sudo tee "
                   "/etc/modules-load.d/tun.conf; in an LXC or Proxmox container its host passes the device in)")])


def nested_files(a):
    """{name: text} in the session directory (NESTED_ENV): the engines' configuration inside the sandbox."""
    driver = nested_storage(a)
    containers = "\n".join([
        "# sandbox-ai --nested-containers: Podman runs as root of the agent's own user namespace. The containers",
        "# share the agent's network namespace (their connections meet the sandbox's firewall and connection proxy",
        "# like the agent's own); --network slirp4netns or pasta run there too. No cgroups of their own: the",
        "# sandbox's limits hold for all of them. Each container has an IPC namespace of its own, made in the",
        "# agent's (its user namespace's, where its root may mount mqueue; the sandbox's own is the pod's: crun EPERM).",
        "[containers]", 'netns = "host"', 'utsns = "host"', 'ipcns = "private"', 'cgroupns = "host"',
        'cgroups = "disabled"', 'log_driver = "k8s-file"', "pids_limit = 0", "default_sysctls = []",
        'apparmor_profile = "unconfined"', "label = false", "keyring = false",
        "[engine]", 'cgroup_manager = "cgroupfs"', 'events_logger = "file"', ""])
    storage = ["[storage]", f'driver = "{driver}"', 'runroot = "/run/containers/storage"',
               f'graphroot = "{NESTED_GRAPHROOT}"']
    if driver == "overlay":
        storage += ["[storage.options.overlay]", 'mount_program = "/usr/bin/fuse-overlayfs"', 'mountopt = "nodev"']
    return {"containers/containers.conf": containers, "containers/storage.conf": "\n".join(storage) + "\n"}


def nested_writable(a):
    """The sandbox paths of the host folders the agent may write (the writable workspaces, rw --mount, its HOME and,
    for a session, the tmux socket's folder): where the supervisor gives back, at the end of a nested run, what one
    of the agent's other IDs left there (runtime.give_back)."""
    paths = [dest for index, (_, dest) in enumerate(workspace_targets(a)) if workspace_mode(a, index) == "rw"]
    paths += [parse_mount(value)[1] for value in a.mount if parse_mount(value)[2] == "rw"]
    paths.append("/root")
    if a.tmux_socket_dir and not on_machine(a):
        paths.append(TMUX_DIR)
    return list(dict.fromkeys(paths))


def nested_plan(a):
    """The dry run's account of --nested-containers, or None."""
    if not nested(a):
        return None
    return {"user_namespace": "the agent is root of a user namespace of its own (its capabilities count only there)",
            "reserved_ids": nested_reserved_ids(), "capabilities_added": ["SETFCAP"], "devices": nested_devices(a),
            "seccomp": "Firejail's default filter but " + ", ".join(
                name.lstrip("!") for name in RUNTIME.NESTED_SECCOMP.partition("=")[2].split(",")),
            "storage": {"driver": nested_storage(a), "graphroot": NESTED_GRAPHROOT},
            "network": "the agent's own: its firewall and connection proxy", "environment": dict(NESTED_ENV),
            "ipc": "a namespace of the agent's own user namespace (System V IPC and mqueue shared with nothing "
                   "outside; with --gui no MIT-SHM)",
            "containers_conf": NESTED_CONF_DROPIN,
            "host_folders": "every bind mount nosuid and nodev (a setuid file made there gives nothing inside)",
            "given_back": {"paths": nested_writable(a),
                           "what": "files and folders the run left owned by another of the sandbox's IDs: given "
                                   "back to you (your user and group, setuid and setgid bits cleared) when it ends; "
                                   "after a run that was killed: podman unshare chown -R 0:0 PATH"}}


USERNS_RESTRICTION = Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")  # Ubuntu 23.10 and later


def nested_notes(a):
    if not nested(a):
        return []
    notes = ["--nested-containers: the agent may run containers (podman, buildah, unshare -rn); it is root of a user "
             "namespace of its own, which reaches more of your host's kernel; its containers' connections pass the "
             "sandbox's firewall and connection proxy; their images live in /tmp (--tmp-size) and go with the run",
             "--nested-containers: it can leave files owned by your subordinate IDs (setuid ones included) in the "
             "workspaces and the folders it may write; they are mounted nosuid here, and at the end of the run "
             "everything left so is given back to you (after a run that was killed: podman unshare chown -R 0:0 "
             "PATH)"]
    try:
        restricted = local_engine(a) and USERNS_RESTRICTION.read_text().strip() == "1"
    except OSError:
        restricted = False
    if restricted:
        notes.append("--nested-containers: this host's AppArmor takes the capabilities of user namespaces that "
                     "unconfined programs make (kernel.apparmor_restrict_unprivileged_userns=1): unshare -r and "
                     "rootless engines inside fail; sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0 "
                     "lifts it")
    return notes


SIZE_UNITS = {"k": 1 << 10, "m": 1 << 20, "g": 1 << 30}


def size_bytes(value):
    """Bytes of a size such as 4g, 512m or 1048576."""
    value = str(value).strip().lower()
    return int(value[:-1]) * SIZE_UNITS[value[-1]] if value[-1:] in SIZE_UNITS else int(value)


MEMINFO = Path("/proc/meminfo")


def host_memory(path=None):
    """Bytes of this host's memory (MemTotal), or None where it cannot be read."""
    try:
        for line in Path(path or MEMINFO).read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def tmp_ceiling(a):
    """(the most --tmp-size may be, what it is): /tmp and /var/tmp each get it, and both are memory, so together they
    stay within the memory limit (half of it each); with --memory none within half of this host's memory (a quarter
    each). (None, None) where nothing bounds it (another engine's machine)."""
    memory = resource_limits(a).get("memory")
    if memory:
        return size_bytes(memory) // 2, f"half the memory limit {memory}"
    total = host_memory() if local_engine(a) else None
    if total:
        return total // 4, f"a quarter of this host's memory ({total >> 20} MiB; --memory none)"
    return None, None


def check_tmp_size(a):
    """--tmp-size SIZE: Podman only, a size with k, m or g or a number of bytes, at least 16m, at most tmp_ceiling."""
    value = getattr(a, "tmp_size", None)
    if value is None:
        return
    if not re.fullmatch(r"[1-9][0-9]{0,12}[kmg]?", str(value).strip().lower()):
        raise ValueError(f"--tmp-size expects a size such as 6g or 512m, or a number of bytes: {value!r}")
    if a.backend != "podman":
        raise backend_ways(a, "--tmp-size needs the Podman backend (Bubblewrap's /tmp has no size of its own)",
                           "--tmp-size")
    if size_bytes(value) < 16 << 20:
        raise ValueError(f"--tmp-size is at least 16m: {value!r}")
    ceiling, what = tmp_ceiling(a)
    if ceiling is not None and size_bytes(value) > ceiling:
        # (the ways on as fixes of the plan, one question - R11: the memory limit twice the size, where a limit is
        # what bounds it, or the start without --tmp-size)
        number, unit = re.fullmatch(r"([0-9]+)([kmg]?)", str(value).strip().lower()).groups()
        twice = f"{int(number) * 2}{unit}"
        raise option_ways(a, f"--tmp-size {value} is more than {what}: /tmp and /var/tmp each get it, and files there "
                             "are memory that counts against the limit; raise --memory as well (twice the size)",
                          "--tmp-size", [], add={"add": ["--memory", twice], "remove": ["--memory"]}
                          if resource_limits(a).get("memory") else None, title=f"start with --memory {twice}")
