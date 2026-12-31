# Part 5 of 5 of sandbox/mcp.py: not a module. mcp.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of mcp.py.
def detach(name, start, helper=None, live=False, out=print):
    """`sandbox-ai mcp detach NAME START [--live]`: the server out of the start's options (its later starts); with
    LIVE (a running start) its relay in the sandbox closed now. The server's own sandbox keeps running (other starts
    may use it; sandbox-ai mcp stop NAME ends it). {"server", "start", "run", "state", "detached": "live" |
    "next start" | "not attached", "relay_closed", "removed_from_options" (out of the start's options now), "agent",
    "agent_config", "agent_restart" (as attach_live says it: whether the agent must restart to drop the server from
    its list; None without --live), "message"}."""
    printable = shown_text
    starts = starts_module()
    if live:
        entry, record, data = live_target(start)
    else:
        entry = starts.find(start)
        record, data = None, None
        if entry["kind"] == "mcp":
            raise ValueError(f"{printable(entry['name'])} is an MCP server's sandbox: a server is attached to an "
                             "agent's start")
        if not entry.get("directory"):
            raise ValueError(f"{printable(entry['name'])} is a run without a kept start: it keeps no options to "
                             "take the server out of; --live closes its relay while it runs")
    shown = printable(entry["name"])
    if helper:
        workspace = (record or {}).get("workspace") or entry.get("workspace")
        if not workspace:
            raise ValueError(f"{shown}: its main workspace is not known, so its helper's name is not either")
        name = launcher().helper_name(helper, workspace)
    if not re.fullmatch(launcher().MCP_NAME, name or ""):
        raise ValueError(f"Invalid MCP server name: {name!r}")
    agent = (record or {}).get("agent") if (record or {}).get("agent") in LIVE_AGENTS else entry.get("agent")
    result = {"server": name, "start": entry["name"], "run": (record or {}).get("run") or entry.get("run"),
              "state": entry["state"], "relay_closed": False, "agent": agent, "agent_config": None,
              "agent_restart": live_agent(agent)["restart"] if live else None}
    if live:
        with run_lock(record):
            answer = net_module().ask(record["directory"], {"op": "mcp-close", "name": name})
            result["relay_closed"] = bool(answer.get("closed"))
            record_server(record, name, add=False)
            try:
                result["agent_config"] = agent_config(record, name, add=False) or live_args(record, None, name,
                                                                                            add=False)
            except (OSError, ValueError) as exc:
                out(f"  the agent's configuration was not changed: {printable(str(exc))}")
    try:
        result["removed_from_options"] = keep_server(entry["id"], name, helper, add=False)
    except (OSError, ValueError) as exc:
        result["removed_from_options"] = False
        out(f"  still in its options: {printable(str(exc))}")
    removed = result["removed_from_options"]
    later = ", and its later starts go without it" if removed else ""
    if result["relay_closed"]:
        result["detached"] = "live"
        result["restart_in_place"] = restart_in_place(record, agent)
        how = live_agent(agent)["detach"].format(name=name, start=shown, restart=restart_text(record, agent, shown))
        result["message"] = f"{shown} no longer reaches the MCP server {name}: its relay is closed{later}. {how}"
    elif removed:
        result["detached"] = "next start"
        result["message"] = (f"{shown} goes without the MCP server {name} from its next start on" +
                             (f"; it still reaches it now (sandbox-ai mcp detach "
                              f"{f'--helper {helper} {shown}' if helper else f'{name} {shown}'} --live closes it now)"
                              if entry["state"] in ("running", "paused") and not live else ""))
    else:
        result["detached"] = "not attached"
        result["message"] = f"{shown} does not use the MCP server {name}"
    result["message"] += ". The server's own sandbox keeps running (sandbox-ai mcp stop NAME ends it)" \
        if result["detached"] != "not attached" else ""
    LOG.info("mcp", f"detach {helper and 'the helper ' + helper or name} from {entry['name']}"
                    f"{' --live' if live else ''}: {result['detached']}")
    out(result["message"])
    if live and record:
        intro_refreshed(record, out)
    return result


class LauncherVersion(argparse._VersionAction):
    """-V/--version: sandbox-ai's version, from the launcher, which is loaded only when it is asked for (a listing
    loads none)."""

    @property
    def version(self):
        return f"sandbox-ai {launcher().__version__}"

    @version.setter
    def version(self, value):
        pass


def server_list(served=None):
    """`mcp list --json`: [{"name", "status" (running: one of its instances runs), "command", "serves", "limits" (its
    defaults, for every start; None for a helper), "instances": [{"instance", "status", "limits", "started_for",
    "leftover" (why no start uses it any more, else None)}] (the running ones: NAME, and NAME.HASH of starts with limits
    of their own), "kind" (image, rootfs, command, helper),
    "own" (in your mcp.json: `mcp set` changes it), "definition", "builtin_defaults" (what an empty limit of `mcp set`
    gives), "last_problem" ({time, what, why, fix}: what ended or failed its processes last; None), "below_recommended"
    ({key: value} of the limits below what its catalog entry recommends: `mcp set NAME --recommended`), "newer"
    (newer_pin: the newer image its catalog pins, `mcp update NAME`; None), "catalog", "catalog_source", "signed"}]."""
    served = {} if served is None else served
    found = []
    registry = []  # (the runs that live, read once and only when a server runs)

    def leftover(instance):
        try:
            if not registry:
                registry.append(live_registry())
            return unused_reason(instance, registry[0])
        except Exception:  # noqa: BLE001 - a listing is never refused for it
            return None
    try:
        own = set(read_config()[1])
    except (OSError, ValueError):
        own = set()
    for name, d in sorted(definitions().items()):
        defaults = default_limits(d)
        running = []
        older = older_instances(name, d) if image_kind(d) else []
        for instance in instances(name):
            state = load_state(instance)
            limits = state.get("limits") if isinstance(state.get("limits"), dict) else \
                defaults if instance == name else None
            running.append({"instance": instance, "status": "running", "limits": limits,
                            "started_for": state.get("started_for"), "last_problem": last_problem(instance),
                            # Why nothing uses it any more (started for a start that has ended), else None.
                            "leftover": leftover(instance),
                            # It runs an older image (or rootfs) than its definition names: mcp restart NAME.
                            "older": any(item["instance"] == instance for item in older),
                            "runs": state.get("image") or state.get("rootfs"),
                            # The VPN it really runs behind (its start's: own, the start's, mcp start --vpn), and since.
                            "vpn": state.get("vpn"), "started": state.get("started"),
                            # The folders an instance of a start's own mounts (--mcp-mount).
                            **({"mounts": state["mounts"]} if isinstance(state.get("mounts"), list)
                               and state["mounts"] and instance != name else {}),
                            # The service of one run it is linked to (--mcp-service): that run's alone.
                            **({"linked": {key: state["service_link"].get(key) for key in ("service", "port", "run")}}
                               if isinstance(state.get("service_link"), dict) else {})})
        # What ended or failed its processes last (mcp.py's watch), of any of its instances, running or not.
        problems = [p for p in (last_problem(i) for i in instances(name, include_stopped=True)) if p]
        problem = max(problems, key=lambda p: str(p.get("time") or "")) if problems else None
        found.append({"name": name, "status": "running" if running else "stopped",
                      "command": (burp_module().label(d) if "burp" in d else
                                  endpoints_module().label(d) if "endpoint_entry" in d else
                                  remote_module().label(d) if is_remote(d) else
                                  d["image"] if "image" in d else f"rootfs {d['rootfs']['sha256'][:12]}" if "rootfs" in d
                                  else " ".join(d["command"])) + (f"  (vpn {d['vpn']})" if d.get("vpn") else ""),
                      "serves": served.get(name, []), "limits": defaults, "instances": running,
                      "kind": "image" if "image" in d else "rootfs" if "rootfs" in d else "remote" if is_remote(d) else
                      "helper" if "helper" in d else "command", "own": name in own,
                      "definition": {key: value for key, value in d.items() if key != "rootfs"},
                      # Its folders as people read them ("the start's workspace", "its own folder PATH"): folders_of.
                      "folders": folders_of(name, d) if image_kind(d) else [],
                      "folder_warnings": folder_warnings(name, d) if image_kind(d) else [],
                      # Its variables, each with where its value comes from (variables_of; a secret's value never).
                      "variables": variables_of(d) if image_kind(d) else [],
                      "builtin_defaults": default_limits({"image": ""} if image_kind(d)
                                                         else {"command": []}) if "helper" not in d else None,
                      "last_problem": problem,
                      "below_recommended": below_recommended(d) if image_kind(d) else {},
                      # The newer image (or rootfs) its catalog pins, as that catalog was last read here: mcp update.
                      "newer": newer_pin(d) if name in own and image_kind(d) else None,
                      # Its running instances that run an older image than it names (updated since): mcp restart.
                      "older": older,
                      # Where it reaches (an image server: network_label; a command server: its sandbox's own
                      # rules), and what to say of it (egress_note).
                      "network": network_label(d) if image_kind(d) else None,
                      "egress_note": egress_note(name, d, cached_entry(d)) if image_kind(d)
                      else None,
                      # What its network rules refused last (the newest 5; mcp show: 20) and what was released while
                      # it runs (sandbox-ai mcp allow): the app's Properties show them.
                      "refused": refused_records(name, 5) if image_kind(d) else [],
                      # (reached at its endpoint: no container, no network of its own - nothing to release)
                      "endpoint": bool(d.get("endpoint")),
                      # A remote server's login (never a token): {"needed", "logged_in", "expires_at", ...}.
                      **({"login": remote_module().login_status(name, d)} if is_remote(d) else {}),
                      # What it is made for and is not given here (a device, Tor): a word, not a failure.
                      "needs": server_needs(d, behind=next((vpn_type(i["vpn"]) for i in running if i.get("vpn")),
                                                           None)),
                      "released": {i: released_of(i) for i in instances(name) if released_of(i)}
                      if image_kind(d) else {},
                      **origin(name, d)})
    return found


def show(name, as_json=False, out=print):
    """`mcp show NAME`: server NAME as `mcp list --json` has it (server_list), its folders as people read them - the
    start's workspace, its own folder and where that is - its network, limits and variables. ValueError for a name
    defined nowhere."""
    found = next((entry for entry in server_list() if entry["name"] == name), None)
    if found is None:
        raise ValueError(f"no MCP server {name}; sandbox-ai mcp list shows them")
    if found["kind"] in ("image", "rootfs"):
        found["refused"] = refused_records(name, 20)
    if as_json:
        out(json.dumps(found, indent=2))
        return 0
    printable, t = shown_text, textout()
    home = t.home_short
    items = []  # (KEY, value): its fields, aligned; KEY "" continues the field above
    if found.get("network"):
        items.append(("network", found["network"]))
    if found["kind"] == "remote":
        login = found.get("login") or {}
        if login.get("needed") and login.get("kind") == "key":
            items.append(("login", "its API key cannot be read (sandbox-ai secrets unlock)" if login.get("locked")
                                   else "an API key, kept" if login.get("logged_in") else
                                   f"an API key, none kept (sandbox-ai mcp login {name})"))
        elif login.get("needed"):
            items.append(("login", remote_module().oauth_module().status_text(login).replace("NAME", name)))
    else:
        items.append(("limits", limits_text(found["limits"])))
    for index, folder in enumerate(found["folders"]):
        items.append(("folders" if index == 0 else "", f"{folder['target']}: {home(folder['shown'])}"))
    if any(folder["default"] == "workspace" for folder in found["folders"]):
        items.append(("", "(in its container: on this machine; the start's workspace: the first workspace of the "
                          "start that uses it, bound at each start in an instance of that workspace's own)"))
    elif found["folders"]:
        items.append(("", "(in its container: on this machine)"))
    elif found["kind"] in ("image", "rootfs"):
        items.append(("folders", "none"))
    items += [("warning", text) for text in found.get("folder_warnings") or []]
    if found.get("variables"):
        items.append(("variables", ", ".join(str(v.get("name")) for v in found["variables"] if isinstance(v, dict))))
    if found.get("newer"):
        items.append(("image", newer_text(name, found["newer"])))
    if found.get("older"):
        items.append(("image", older_text(name, found["older"])))
    items += [(f"instance {i['instance']}", ", ".join(f"{m.get('target')}={home(m.get('host'))}:{m.get('mode')}"
                                                      for m in i.get("mounts") or [] if isinstance(m, dict)))
              for i in found["instances"] if i["instance"] != name and i.get("mounts")]
    for instance, released in (found.get("released") or {}).items():
        items.append(("released", f"while {instance} runs: "
                                  + ", ".join(v for values in released.values() for v in values)))
    if found.get("refused"):
        items.append(("refused", f"the newest {len(found['refused'])} connections; its log: "
                                 f"{home(state_dir(name) / egress_module().REFUSED_LOG)}"))
        for record in found["refused"]:
            items.append(("", f"{record.get('time')} {record.get('address')}:{record.get('port')}/"
                              f"{record.get('protocol')}: {record.get('why')}"
                              + (f" - {record['release']}" if record.get("release") else "")))
    items.append(("log", home(state_dir(name) / "supervisor.log")))
    problem = found.get("last_problem")
    if isinstance(problem, dict):  # its last failure: when, what, why, the fix, its log
        items += [("last failure", f"{problem.get('time')}: {problem.get('what')}"), ("why", problem.get("why")),
                  ("fix", problem.get("fix"))] + ([("its log", home(problem["log"]))] if problem.get("log") else [])
    out(printable(f"{name}: {found['command']} ({found['kind']}, ") + t.state(printable(found["status"])) + ")")
    t.fields([(key, printable(str(value))) for key, value in items], out=out)
    return 0


# --- what a server said and what went wrong, in one place (sandbox-ai mcp logs NAME) --------------------------------
#
# The user, 2026-11-29: "wir haben IMMER WIEDER probleme mit unserer mcp servern, aber weder in den mcp logs noch in
# anderen sieht man was das problem ist" (radare2 could open no file, and no log said why). Each instance's state
# directory has it, in three files: supervisor.log (the server's own error output, each line marked mcp-server:, its
# sandbox's starts, refusals and ends), mcp-calls.jsonl (each call, each failed one with its error text "why", each
# end of the server by itself "server-exited") and egress-refused.jsonl (what its rules refused); its last failure is
# the safeguards record (last_problem). `mcp logs` shows them together, newest last.

LOGS_LINES = 40   # lines of supervisor.log shown by default (--lines)
LOGS_CALLS = 20   # failed calls and ends shown of each instance
LOGS_READ = 2 << 20  # bytes of mcp-calls.jsonl read from its end
_logs = None


def logs_module():
    global _logs
    if _logs is None:
        spec = importlib.util.spec_from_file_location("logs_for_mcp", HERE / "logs.py")
        with LOADING:
            if _logs is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _logs = loaded
    return _logs


def call_problems(instance, limit=LOGS_CALLS):
    """([failed call], [end]) of INSTANCE's mcp-calls.jsonl (its last LOGS_READ bytes), the newest LIMIT of each,
    oldest first: a failed call {"time", "tool", "why"}, an end {"time", "why"} - one by itself (server-exited) or a
    connection that ended on an error (connection-ended)."""
    path = state_dir(instance) / "mcp-calls.jsonl"
    try:
        with open(path, "rb") as stream:
            stream.seek(max(0, stream.seek(0, os.SEEK_END) - LOGS_READ))
            lines = stream.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return [], []
    failed, ended = [], []
    for line in lines:
        try:
            record = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(record, dict):
            continue
        if record.get("event") == "result" and record.get("is_error") is True:
            why = record.get("why") or ("the server ended before it answered" if record.get("server_ended") else
                                        "its answer could not be read" if record.get("unread") else
                                        "an error answer (this sandbox-ai's relay did not keep its text)")
            failed.append({"time": record.get("time"), "tool": record.get("tool"), "why": why})
        elif record.get("event") in ("server-exited", "connection-ended"):
            ended.append({"time": record.get("time"), "event": record.get("event"), "why": record.get("why")})
    return failed[-limit:], ended[-limit:]


def log_instances(name):
    """The instances of server NAME whose state directory is here (NAME, NAME.HASH), NAME first. ValueError when
    there is none and NAME is defined nowhere."""
    found = [instance for instance in instances(name, include_stopped=True) if state_dir(instance).is_dir()]
    if found:
        return found
    try:
        known = name in definitions()
    except ValueError:
        known = False
    if not known:
        raise ValueError(f"no MCP server {name}: sandbox-ai mcp list shows them")
    return []


def logs(name, lines=LOGS_LINES, follow=False, as_json=False, out=print, rounds=None, sleep=None):
    """`mcp logs NAME`: for NAME and each of its instances, where its logs are, the newest LINES lines of its
    supervisor.log (secrets masked), its failed tool calls with their error text, its ends with why, the
    connections its rules refused and its last failure. FOLLOW: then NAME's supervisor.log as it is written, until
    Ctrl+C (ROUNDS: that many looks, for tests)."""
    found = log_instances(name)
    module, printable = logs_module(), shown_text
    report = []
    for instance in found:
        directory = state_dir(instance)
        log = directory / "supervisor.log"
        try:
            look = module.tail(log, lines) if lines else {"lines": []}
        except OSError:
            look = {"lines": []}
        failed, ended = call_problems(instance)
        report.append({"instance": instance, "status": status(instance), "supervisor_log": str(log),
                       "calls_log": str(directory / "mcp-calls.jsonl"),
                       "refused_log": str(directory / egress_module().REFUSED_LOG),
                       "lines": look["lines"], "failed_calls": failed, "ended": ended,
                       "refused": refused_of(instance, LOGS_CALLS),
                       "last_problem": last_problem(instance)})
    if as_json:
        out(json.dumps({"name": name, "instances": report}, indent=2))
    else:
        if not report:
            out(printable(f"{name}: no log yet - it has not run on this machine (its log will be "
                          f"{state_dir(name) / 'supervisor.log'})"))
        for item in report:
            out(printable(f"{item['instance']} ({item['status']}):"))
            out(printable(f"  its sandbox and its own error output (marked mcp-server:): {item['supervisor_log']}"))
            if not item["lines"]:
                out("    (nothing written yet)")
            for line in item["lines"]:
                out("    " + printable(line))
            out(printable(f"  failed tool calls (newest {LOGS_CALLS}; every call: {item['calls_log']}):"))
            if not item["failed_calls"]:
                out("    none")
            for call in item["failed_calls"]:
                out(printable(f"    {call['time']} {call['tool']}: {call['why']}"))
            if item["ended"]:
                out("  ended by itself or on an error:")
                for end in item["ended"]:
                    out(printable(f"    {end['time']} {end['why']}"))
            if item["refused"]:
                out(printable(f"  refused connections ({item['refused_log']}):"))
                for record in item["refused"]:
                    out(printable(f"    {record.get('time')} {record.get('address')}:{record.get('port')}/"
                                  f"{record.get('protocol')}: {record.get('why')}"
                                  + (f" - {record['release']}" if record.get("release") else "")))
            for line in problem_lines(item["last_problem"]):
                out(printable(line))
    if not follow or not report:
        return 0
    # Then what NAME's supervisor.log gets, as it comes (rotated: the new file is read from its start).
    path, end, inode, done = Path(report[0]["supervisor_log"]), None, None, 0
    with contextlib.suppress(OSError):
        info = os.stat(path)
        end, inode = info.st_size, info.st_ino
    try:
        while rounds is None or done < rounds:
            done += 1
            (sleep or time.sleep)(module.FOLLOW_SECONDS)
            try:
                look = module.tail(path, 0, since=end, inode=inode)
            except OSError:
                continue
            end, inode = look["end"], look["inode"]
            for line in look["lines"]:
                out(printable(line))
    except KeyboardInterrupt:
        pass
    return 0


def problem_lines(problem):
    """What `mcp show` says of a server's last failure PROBLEM (last_problem): when, what, why, the fix, its log."""
    if not isinstance(problem, dict):
        return []
    return [f"  last failure ({problem.get('time')}): {problem.get('what')}",
            f"    why: {problem.get('why')}", f"    fix: {problem.get('fix')}",
            *([f"    its log: {problem['log']}"] if problem.get("log") else [])]


# --- every server checked as a start would start it (sandbox-ai mcp check) ------------------------------------------
#
# For each defined server: what a start checks (start_problems), its start as a start makes it (ensure_running: its
# definition, limits, folder defaults, VPN), then one connection the way an agent's goes (runtime.py's bridge to its
# socket): MCP initialize and tools/list; then it is stopped again if the check started it. A row per server: ok
# (its tools, the seconds), or the reason and the fix. scripts/live_gaps.py's mcp-live is the deep check (smoke calls,
# a second workspace).

CHECK_SECONDS = 120  # how long one server has for its start and its answers to initialize and tools/list
CHECK_REQUESTS = ({"jsonrpc": "2.0", "id": 1, "method": "initialize",  # the newest handshake revision (mcp_build's)
                   "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                              "clientInfo": {"name": "sandbox-ai-mcp-check", "version": "1"}}},
                  {"jsonrpc": "2.0", "method": "notifications/initialized"},
                  {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})


def check_workspace():
    """The workspace of the check's starts (a server bound to the start's workspace needs one): an empty folder of
    sandbox-ai's state, made 0700."""
    folder = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "mcp-check" / \
        "workspace"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder.resolve()


def handshake(sock, timeout=CHECK_SECONDS, popen=None, calls=(), bridge=None):
    """([tool names], None) of the server whose socket is SOCK - one connection through runtime.py's bridge, as an
    agent's relay makes it: initialize, notifications/initialized, tools/list - or (None, why): the server's own error
    (the relay's "ended before it answered (...)" with its reason), no answer within TIMEOUT seconds, or none at all.
    CALLS ({"tool", "arguments", "expect", ...}: a catalog's smoke calls) are made after tools/list; a call whose
    answer lacks its "expect" text is a (None, why). BRIDGE: the bridge's command instead of the local one (macOS:
    machine_bridge)."""
    import queue
    process = (popen or subprocess.Popen)(
        bridge or [sys.executable, "-I", str(HERE / "mcp_bridge.py"), "--internal-mcp-bridge", str(sock)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    lines, errors, refused = queue.Queue(), [], []

    def read():
        with contextlib.suppress(OSError, ValueError):
            for line in iter(lambda: process.stdout.readline(64 << 20), b""):
                lines.put(line)
        lines.put(None)
    threading.Thread(target=read, daemon=True).start()
    threading.Thread(target=lambda: errors.append(process.stderr.read(64 << 10)), daemon=True).start()
    deadline = time.monotonic() + timeout

    def answer(ident):
        while True:
            try:
                line = lines.get(timeout=max(0.1, deadline - time.monotonic()))
            except queue.Empty:
                return None, f"no answer within {timeout} s"
            if line is None:
                said = shown_text(b"".join(errors).decode("utf-8", "replace").strip())[-300:] if errors \
                    else ""
                return None, "its connection ended without an answer" + (f" ({said})" if said else "")
            try:
                message = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(message, dict):
                continue
            if "method" in message and "id" in message:  # a request of the server's (ping, roots/list): answered
                reply = {"jsonrpc": "2.0", "id": message["id"], **({"result": {}} if message["method"] == "ping" else
                                                                   {"error": {"code": -32601, "message": "not here"}})}
                with contextlib.suppress(OSError, ValueError):
                    process.stdin.write((json.dumps(reply) + "\n").encode())
                    process.stdin.flush()
                continue
            if message.get("id") == ident:
                if "error" in message:
                    error = message["error"] if isinstance(message["error"], dict) else {}
                    refused.append(message)
                    text = str(error.get("message") or error)
                    return None, shown_text(text[len("sandbox-ai: "):] if text.startswith("sandbox-ai: ")
                                                      else text)[:600]
                return message.get("result"), None

    def send(request):
        process.stdin.write((json.dumps(request) + "\n").encode())
        process.stdin.flush()
    try:
        send(CHECK_REQUESTS[0])
        _result, why = answer(1)
        modern = None
        if why and refused and refused[-1].get("id") == 1:
            # A server of MCP 2026-07-28 only has no initialize (it answers an error, -32022 with the versions it
            # supports): server/discover with the version in _meta, then the list the same way.
            endpoints = endpoints_module()
            error = refused[-1].get("error") if isinstance(refused[-1].get("error"), dict) else {}
            versions = endpoints.modern_versions(refused[-1])[:3] \
                if error.get("code") in (-32022, -32601, -32602, -32600) else []
            for version in versions:
                send(endpoints.modern_message(3, "server/discover", version, {}))
                found, found_why = answer(3)
                if not found_why and isinstance(found, dict):
                    modern, why = version, None
                    break
        if why:
            return None, why
        if modern:
            send(endpoints.modern_message(2, "tools/list", modern, {}))
        else:
            for request in CHECK_REQUESTS[1:]:
                send(request)
        result, why = answer(2)
        if why:
            return None, f"tools/list: {why}"
        tools = result.get("tools") if isinstance(result, dict) else None
        if not isinstance(tools, list):
            return None, "tools/list: its answer has no list of tools"
        names, seen = [str(tool.get("name")) for tool in tools if isinstance(tool, dict)], set()
        # A server may list its tools in pages (nextCursor): all of them are read (the deadline holds for all).
        while isinstance(result.get("nextCursor"), str) and result["nextCursor"] and \
                result["nextCursor"] not in seen and len(seen) < endpoints_module().TOOL_PAGES - 1:
            cursor = result["nextCursor"]
            seen.add(cursor)
            ident = 100 + len(seen)
            send(endpoints_module().modern_message(ident, "tools/list", modern, {"cursor": cursor}) if modern else
                 {"jsonrpc": "2.0", "id": ident, "method": "tools/list", "params": {"cursor": cursor}})
            result, why = answer(ident)
            if why:
                return None, f"tools/list: {why}"
            if not isinstance(result, dict) or not isinstance(result.get("tools"), list):
                return None, "tools/list: a later page of its answer has no list of tools"
            names += [str(tool.get("name")) for tool in result["tools"] if isinstance(tool, dict)]
        for number, call in enumerate([] if modern else calls):  # (a 2026-07-28 server: the list is the check)
            send({"jsonrpc": "2.0", "id": 200 + number, "method": "tools/call",
                  "params": {"name": call["tool"], "arguments": call.get("arguments") or {}}})
            result, why = answer(200 + number)
            if why:
                return None, f"tools/call {call['tool']}: {why}"
            content = result.get("content") if isinstance(result, dict) and isinstance(result.get("content"), list) \
                else []
            text = "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
            errored = bool(isinstance(result, dict) and result.get("isError")) and not call.get("expect_error")
            limited = call.get("upstream_limited") if isinstance(call.get("upstream_limited"), list) else []
            if (str(call.get("expect", "")) not in text or errored) and \
                    any(isinstance(marker, str) and marker and marker in text for marker in limited):
                continue  # (the service's own limit - DuckDuckGo's 202 - as the catalog's CI: not the server's failure)
            if str(call.get("expect", "")) not in text or errored:
                return None, shown_text(f"tools/call {call['tool']}: expected {call.get('expect', '')!r}, "
                                                  f"got {' '.join(text.split())[:300]!r}")
        return names, None
    except (OSError, ValueError) as exc:
        return None, f"its connection failed: {exc}"
    finally:
        with contextlib.suppress(OSError, ValueError):
            process.stdin.close()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def fix_text(fixes):
    """The commands of FIXES (fixes.py), one after the other ("" without any)."""
    found = []
    for item in fixes or []:
        commands = [" ".join(shlex.quote(word) for word in command) for command in item.get("commands") or []]
        found.append("; ".join(commands) if commands else str(item.get("title") or item.get("why") or ""))
    return " | ".join(text for text in found if text)


def machine_bridge(instance, a):
    """macOS: the bridge to server INSTANCE's socket, which lies in a Podman volume in podman machine's VM (a Unix
    socket does not cross its shared folders): runtime.py's own bridge, run by `podman exec` in the server's container
    (as machine_ready's probe is). An image server has no container of its own there: mcp_bridge.py in the VM, at
    its socket in the volume (mcp_machine.py)."""
    vm_socket = (load_state(instance).get("machine") or {}).get("socket")
    if isinstance(vm_socket, str) and vm_socket.startswith("/"):
        return machine_module().bridge_command(vm_socket)
    return launcher().machine_exec({"pod": pod_name(instance), "podman_url": a.podman_url},
                                   ["--internal-mcp-bridge", f"{launcher().MCP_SERVE_DIR}/server.sock"])


def check_server(name, servers, backend="podman", vpn=None, timeout=CHECK_SECONDS, shake=None, out=None,
                 calls=()):
    """The check of server NAME (check_servers): {"server", "kind", "result": "ok" | "failed" | "skipped", "tools",
    "tool_names", "seconds", "instance", "started", "reason", "fix", "log"}. A server whose /work is the exchange or
    the empty folder gets those of a run of the check's own (check-XXXX), removed again."""
    run = "check-" + os.urandom(4).hex()
    try:
        return check_server_run(name, servers, backend, vpn, timeout, shake, out, calls, run)
    finally:
        folder = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "exchange" / run
        if folder.is_dir() and not folder.is_symlink():
            exchange_module().remove_tree(folder)


def check_server_run(name, servers, backend, vpn, timeout, shake, out, calls, run):
    """check_server for the run id RUN (the folders of the session: exchange_base)."""
    shake = shake or handshake
    definition = servers[name]
    kind = "image" if "image" in definition else "rootfs" if "rootfs" in definition else \
        "helper" if "helper" in definition else "command"
    row = {"server": name, "kind": kind, "result": "failed", "tools": None, "tool_names": [], "seconds": 0.0,
           "instance": name, "started": False, "reason": None, "fix": None, "log": str(state_dir(name) / "supervisor.log"),
           "note": None}
    below = below_recommended(definition) if kind in ("image", "rootfs") else {}
    if below:  # (a server added before its catalog named them: Chromium and the JVMs fail later within the defaults)
        row["note"] = (f"below the limits its catalog recommends ({limits_text(below)}): sandbox-ai mcp set {name} "
                       "--recommended")
    if kind == "helper":
        return {**row, "result": "skipped", "reason": "a helper is an agent: it runs with the start that names it "
                                                      "(--helper)"}
    begun = time.monotonic()
    a = launcher().parse_args(["codex", "--backend", backend])
    a.mcp_workspace = str(check_workspace())  # (a server bound to the start's workspace gets the check's own)
    a.run_id = run  # (and its own folders of the session: exchange_base)
    try:
        fixes = []
        problems = [problem for problem in start_problems(a, [name], servers, fixes=fixes)[0]
                    if not (vpn and problem.startswith(f"MCP server {name}: its VPN: "))]
        if problems:
            raise refused_with(problems, fixes, f"the MCP server {name}")
        outcome = ensure_running(name, a, vpn)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        reason = str(exc)
        return {**row, "seconds": round(time.monotonic() - begun, 1), "reason": shown_text(reason)[:2000],
                "fix": fix_text(getattr(exc, "fixes", None)) or ("see the server's log: sandbox-ai mcp show " + name),
                # (the same as the plan's items: the app's Test offers them as buttons, then tests again)
                "fixes": launcher().FIXES.plan_json(getattr(exc, "fixes", None) or [],
                                                    getattr(a, "mode", None) or "medium", "all")["fixes"]}
    instance = (getattr(a, "mcp_instances", None) or {}).get(name, name)
    row.update(instance=instance, started=outcome == "started", log=str(state_dir(instance) / "supervisor.log"))
    try:
        # (smoke CALLS only on a server this check started: one that ran already is asked read-only, tools/list)
        tools, why = shake(launcher().mcp_socket_dir(instance) / "server.sock", timeout,
                           **({"calls": calls} if calls and outcome == "started" else {}),
                           **({"bridge": machine_bridge(instance, a)} if launcher().on_machine(a) else {}))
    finally:
        if outcome == "started":  # (one that ran already serves its starts on)
            with contextlib.redirect_stderr(io.StringIO()):
                stop(instance)
            forget_check_folders(name)
    row["seconds"] = round(time.monotonic() - begun, 1)
    if why:
        problem = last_problem(instance)
        return {**row, "reason": why, "fix": (problem or {}).get("fix") or f"read its log: {row['log']}"}
    # What it is made for and was not given (a device, Tor): said in a word, by design - not a failure.
    needs = server_needs(definition, behind=vpn_type(vpn) if vpn else None, given=start_env(a).get(name, {}))
    return {**row, "result": "ok", "tools": len(tools), "tool_names": tools[:200], **({"needs": needs} if needs else {})}


def list_fixes_offered(found, fixes=None):
    """After `mcp list`'s notes, on a terminal: each one sandbox-ai can do asked once and done right there - limits
    below the catalog's raised (mcp set NAME --recommended), a newer image of its catalog taken (mcp update NAME),
    and - No first, they end what they serve now - an instance on an older image restarted, a leftover stopped
    (dead-end r9 s5a: each was a line to type). The commands that ran."""
    if not any(e.get("below_recommended") or e.get("newer") or e.get("older") or
               any(i.get("leftover") for i in e.get("instances") or []) for e in found):
        return []  # (nothing to offer: the launcher, 2 MB, stays unloaded - performance round 5)
    fixes = fixes or getattr(launcher(), "FIXES", None)
    if fixes is None or not fixes.on_terminal():
        return []
    ran = []
    for e in found:
        name = e["name"]
        if e.get("below_recommended") and fixes.next_offered(
                f"raise {name}'s limits to its catalog's", ["sandbox-ai", "mcp", "set", name, "--recommended"]) is not None:
            ran.append(["mcp", "set", name, "--recommended"])
        if e.get("newer") and fixes.next_offered(f"update {name} to its catalog's newer image",
                                                 ["sandbox-ai", "mcp", "update", name]) is not None:
            ran.append(["mcp", "update", name])
        elif e.get("older") and fixes.choice_asked(f"restart {name} on its new image now (its open connections end)"):
            ran.append(["mcp", "restart", name])
            fixes.run_one(["sandbox-ai", "mcp", "restart", name], True)
        for i in e.get("instances") or []:
            if i.get("leftover") and fixes.choice_asked(f"stop {i['instance']} ({i['leftover']})"):
                ran.append(["mcp", "stop", i["instance"]])
                fixes.run_one(["sandbox-ai", "mcp", "stop", i["instance"]], True)
    return ran


def forget_check_folders(name):
    """The own folders the check's workspace gave server NAME (start_folders: its .workspaces/KEY), removed - never
    through a link."""
    folder = own_folders_root() / server_of(name) / WORKSPACES_FOLDER / workspace_key(check_workspace())
    if folder.is_dir() and not folder.is_symlink() and not any(part.is_symlink() for part in folder.parents):
        shutil.rmtree(folder, ignore_errors=True)


def check_servers(names=(), backend="podman", vpn=None, timeout=CHECK_SECONDS, out=print, shake=None):
    """`sandbox-ai mcp check [NAME...|--all]`: each server (NAMES; none: every defined one) checked as a start starts
    it (check_server), one after the other; OUT says each as it is done. [row]."""
    servers = definitions()
    unknown = [name for name in names if name not in servers]
    if unknown:
        error = ValueError(f"Unknown MCP server: {', '.join(unknown)}; defined: {', '.join(sorted(servers)) or 'none'}"
                           "; add it with sandbox-ai mcp add NAME (sandbox-ai mcp catalog lists the catalogs' servers)")
        # (what adds them, for lacking_offered: dead-end round R20)
        error.fixes, error.mode = adding_fixes(launcher().parse_args(["codex", "--backend", backend]), unknown)
        raise error
    rows = []
    for name in list(dict.fromkeys(names)) or sorted(servers):
        out(f"sandbox-ai mcp check: {name} ...")
        row = check_server(name, servers, backend, vpn, timeout, shake)
        rows.append(row)
        out("  " + check_line(row))
    return rows


def lacking_offered(work, about, again, rounds=3):
    """WORK() - a command's own check - and, when it is refused with fixes (fixes.py: an image to build), those
    offered as a start offers them (launcher.offer_fixes: asked on a terminal, with --fix without asking - never
    a `sudo ...` line unasked), then WORK() once more - and so on while what it lacks next is new (a server added,
    then its login: dead-end round R20), at most ROUNDS times. Without fixes, declined or nobody to ask: the
    refusal."""
    offered = set()
    for _ in range(rounds):
        try:
            return work()
        except ValueError as exc:
            fixes = getattr(exc, "fixes", None) or []
            ids = {item.get("id") for item in fixes}
            if not fixes or ids <= offered:
                raise
            offered |= ids
            l = launcher()
            l.offer_fixes(exc, mode=getattr(exc, "mode", None), about=f"sandbox-ai {about}", again=again,
                          yes=l.FIXES.assumed(), flag="--fix")
    return work()


def rows_fixed(rows, check_again, offer=None, key="server", about="mcp check"):
    """`mcp check`'s ROWS (`mcp selftest`'s: KEY "name", ABOUT "mcp selftest" - dead-end round R20, its fixes were
    lines to copy) after what the failed ones lack was offered (their "fixes": an image to build, a login - asked once
    on a terminal for all of them, with --fix without asking) and those servers were checked again
    (CHECK_AGAIN(names) -> rows). Nobody to ask, declined or nothing sandbox-ai can do: ROWS as they are."""
    l = launcher()
    failed = [row for row in rows if (row.get("result") == "failed" if key == "server" else not row.get("ok")) and any(
        item.get("verdict") == "offered" for item in row.get("fixes") or [])]
    if not failed or not (l.FIXES.on_terminal() or l.FIXES.assumed()):
        return rows
    error = ValueError("; ".join(str(row["reason"]) for row in failed))
    error.fixes = l.FIXES.unique([item for row in failed for item in row["fixes"]])
    try:
        (offer or l.offer_fixes)(error, about=f"sandbox-ai {about}", again=f"{about.split()[-1]} again",
                                 yes=l.FIXES.assumed(), flag="--fix")
    except ValueError:
        return rows  # (declined: the rows say what each lacks, with its fix)
    again = {row[key]: row for row in check_again([row[key] for row in failed])}
    return [again.get(row[key], row) for row in rows]


def check_line(row):
    """One row of `mcp check` as people read it."""
    printable = shown_text
    note = "\n    " + printable(f"note: {row['note']}") if row.get("note") else ""
    if row["result"] == "ok":
        return printable(f"{row['server']}: ok - {row['tools']} tool{'s' if row['tools'] != 1 else ''}, "
                         f"{row['seconds']:g} s" + (f" - needs {row['needs']}" if row.get("needs") else "")) + note
    if row["result"] == "skipped":
        return printable(f"{row['server']}: skipped - {row['reason']}")
    return printable(f"{row['server']}: FAILED - {row['reason']}") + "\n    " + printable(f"fix: {row['fix']}") + note


SELFTEST_SECONDS = 90  # how long one server has in all for `mcp selftest` (start, answers, smoke calls, stop)


def smoke_calls(name, definition, root=None, environ=None):
    """[call] of server NAME's catalog smoke spec (servers/NAME/smoke.json of a catalog checkout this host has:
    SANDBOX_AI_LOCAL_CATALOGS=1 or =FOLDER, as default_catalogs) that need nothing but the server: no variable
    (fixtures, secrets), none that expects an error. Nothing is downloaded; none without such a checkout."""
    environ = os.environ if environ is None else environ
    wanted = environ.get(LOCAL_CATALOGS_VARIABLE) or ""
    if not (wanted == "1" or os.path.isabs(wanted)):
        return []
    root = Path(root) if root else Path(__file__).resolve().parent.parent
    folder = Path(wanted) if os.path.isabs(wanted) else root / "projects"
    source = definition.get("source") if isinstance(definition.get("source"), str) else name
    for catalog in LOCAL_CATALOGS.values():
        spec_file = folder / catalog / "servers" / re.sub(r"[^A-Za-z0-9_.-]", "", source) / "smoke.json"
        try:
            spec = json.loads(spec_file.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            continue
        calls = spec.get("calls") if isinstance(spec, dict) else None
        return [{key: call[key] for key in ("tool", "arguments", "expect", "upstream_limited") if key in call}
                for call in calls or [] if isinstance(call, dict) and isinstance(call.get("tool"), str)
                and not call.get("expect_error") and "$" not in json.dumps(call)
                and isinstance(call.get("expect", ""), str)][:3]
    return []


def selftest_server(name, servers, seconds=SELFTEST_SECONDS, shake=None, backend="podman"):
    """The selftest of server NAME: {"name", "ok", "seconds", "tools", "reason", "fix", "fixes" (the plan's items of
    what fixes it, for programs)} - check_server's real start
    and handshake (its smoke calls too), at most SECONDS in all: a server that hangs is stopped and reported, the
    rest goes on. Nothing is asked (a target to release is only said)."""
    box = {}

    def work():
        try:
            box["row"] = check_server(name, servers, backend, None, max(5, seconds - 10), shake,
                                      calls=smoke_calls(name, servers[name]))
        except Exception as exc:  # noqa: BLE001 - one server's surprise is its row, the others go on
            box["row"] = {"result": "failed", "reason": f"{type(exc).__name__}: {exc}", "fix": None}
    was_running = status(name) == "running"
    begun = time.monotonic()
    thread = threading.Thread(target=work, name="mcp-selftest", daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        if not was_running:
            with contextlib.suppress(Exception), contextlib.redirect_stderr(io.StringIO()):
                stop(name)
        row = {"result": "failed", "reason": f"it did not finish within {seconds} s (stopped again)"
               if not was_running else f"it did not answer within {seconds} s",
               "fix": f"sandbox-ai mcp show {name}; sandbox-ai logs"}
    else:
        row = box.get("row") or {"result": "failed", "reason": "no result", "fix": None}
    printable = shown_text
    ok = row["result"] in ("ok", "skipped")
    return {"name": name, "ok": ok, "seconds": round(time.monotonic() - begun, 1),
            "tools": row.get("tools") if row["result"] == "ok" else None,
            "reason": None if row["result"] == "ok" else printable(str(row.get("reason") or ""))[:2000] or None,
            "fix": None if ok else printable(str(row.get("fix") or f"sandbox-ai mcp show {name}"))[:1000],
            "fixes": [] if ok else list(row.get("fixes") or []),
            **({"needs": row["needs"]} if row.get("needs") and row["result"] == "ok" else {})}


def selftest_servers(names=(), seconds=SELFTEST_SECONDS, out=print, shake=None, backend="podman"):
    """`sandbox-ai mcp selftest [NAME...]`: every server (NAMES; none: all defined ones) really started and asked, one
    after the other (selftest_server). Never an approval question: the human's own command, nothing new opened."""
    servers = definitions()
    unknown = [name for name in names if name not in servers]
    if unknown:
        raise ValueError(f"Unknown MCP server: {', '.join(unknown)}; defined: {', '.join(sorted(servers)) or 'none'}")
    asked = launcher_ask
    globals()["launcher_ask"] = lambda question: False  # (a question stays a "no": never opened for the test)
    try:
        rows = []
        for name in list(dict.fromkeys(names)) or sorted(servers):
            out(f"sandbox-ai mcp selftest: {name} ...")
            rows.append(selftest_server(name, servers, seconds, shake, backend))
            out("  " + selftest_line(rows[-1]))
    finally:
        globals()["launcher_ask"] = asked
    return rows


def selftest_line(row):
    """One row of `mcp selftest` as people read it."""
    printable = shown_text
    if row["ok"] and row.get("tools") is None:
        return printable(f"{row['name']}: skipped - {row.get('reason') or 'not a server to start'}")
    if row["ok"]:
        return printable(f"{row['name']}: ok - {row['tools']} tool{'s' if row['tools'] != 1 else ''}, "
                         f"{row['seconds']:g} s" + (f" - needs {row['needs']}" if row.get("needs") else ""))
    return printable(f"{row['name']}: FAILED - {row['reason']}") + "\n    " + printable(f"fix: {row['fix']}")


def catalog_json(prefix, entry):
    """Catalog ENTRY (of the catalog PREFIX) as `mcp catalog --json` prints it: what the listing says (entry, title,
    network and hosts, published, signature good|bad|none, the catalog's name) and the variables it declares
    ([{name, description, secret, required}]: the web page's add form shows them), its tool_timeout. A catalog may be
    unsigned: every text one printable line, bounded; a variable without a proper name is left out."""
    def shown(text, limit=300):
        return shown_text(" ".join(str(text).split()))[:limit]
    signature = (entry.get("_signature") or {}).get("state")
    variables = [{"name": item["name"], "description": shown(item.get("description") or "", 500),
                  "secret": bool(item.get("secret")), "required": bool(item.get("required"))}
                 for item in entry.get("env", []) if isinstance(item, dict) and isinstance(item.get("name"), str)
                 and ENV_NAME.fullmatch(item["name"])]
    # The folders it takes ([{target, required, description}]): one it requires is asked for before `mcp add` (the
    # app's Board), not left for add to refuse with "needs --mount TARGET=HOST".
    # Each with its default (the add forms show it filled in): "exchange" (/work: the exchange folder of the session; the
    # others are "workspace", "empty" or a folder) or "own" (a folder of the server's own, made by sandbox-ai where it is
    # added), and the mode its entry declares.
    mounts = [{"target": item["target"], "required": bool(item.get("required")),
               "description": shown(item.get("description") or "", 300),
               "default": "exchange" if item["target"] == WORKSPACE_TARGET else "own",
               "mode": "rw" if item["target"] == WORKSPACE_TARGET else declared_mode(entry, item)}
              for item in entry.get("mounts", []) if isinstance(item, dict) and isinstance(item.get("target"), str)
              and item["target"].startswith("/") and item["target"].isprintable() and len(item["target"]) <= 200]
    return {"entry": f"{shown(prefix)}:{shown(entry.get('name'))}", "prefix": shown(prefix),
            "name": shown(entry.get("name")), "title": shown(entry.get("title", "")),
            "network": shown(network_value(entry.get("network", "none"))), "hosts": [shown(host) for host in entry.get("hosts", [])],
            "published": bool(entry.get("digest")), "signature": {"good": "good", "bad": "bad"}.get(signature, "none"),
            # (0.1.232) what it pins (mcp update compares a definition with it) and whether it has a Bubblewrap form
            "digest": catalog_pin(entry)["image"], "bubblewrap": bool(catalog_pin(entry)["rootfs"]),
            # (0.2.80) the size of its rootfs archive in bytes, where the catalog names one: its image takes about
            # three times that (sandbox-ai install --plan)
            "rootfs_size": rootfs_size(entry),
            "catalog": shown(catalog_label(entry["_catalog"])) if isinstance(entry.get("_catalog"), str) else None,
            "env": variables, "mounts": mounts, "tool_timeout": entry_tool_timeout(entry),
            # (0.1.98) what Add… on another host shows as this machine's does: its description and the limits it
            # recommends (recommended_limits: checked, {} when it names none)
            "description": shown(entry.get("description") or "", 1000), "limits": recommended_limits(entry),
            # (0.1.249) whether it works behind Tor (mcp-live --mcp-vpn skips one that cannot)
            "tor": dict(zip(("support", "note"), tor_support({}, entry))),
            # (0.2.25) a server whose target is yours: added with targets, the variables that name its target (the
            # add forms propose what is typed there for release: propose_given)
            "targets": {"from": target_specs({"source": entry.get("id")}, entry)}
            if target_specs({"source": entry.get("id")}, entry) is not None else None,
            # (0.2.54) the license terms you accept before it is added (CodeQL's): the words, where the full text is,
            # whether you accepted them (once per user; mcp_terms.py), and where that is kept
            "terms": terms_json(entry)}


def rootfs_size(entry):
    """The size in bytes of ENTRY's rootfs archive as its catalog names it, else None."""
    rootfs = entry.get("rootfs") if isinstance(entry.get("rootfs"), dict) else {}
    size = rootfs.get("size")
    return size if isinstance(size, int) and not isinstance(size, bool) and size > 0 else None


def terms_json(entry):
    """The license terms of ENTRY as `mcp catalog --json` says them (mcp_terms.public), None for an entry without; one
    whose terms are malformed says so ({"error": ...}): never shown as an entry without terms."""
    try:
        return terms_module().public(terms_module().checked(entry))
    except ValueError as exc:
        return {"error": shown_text(str(exc))[:300]}


_copy = None


def copy_module():
    """mcp_copy.py: mcp export, import and copy (a server of one host taken over by another), with this module's
    names."""
    global _copy
    if _copy is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_copy", HERE / "mcp_copy.py")
        with LOADING:
            if _copy is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                loaded.bind(globals())
                _copy = loaded
    return _copy


_build = None


def build_module():
    """mcp_build.py: mcp add --build (a catalog entry without a signed image, built here from its source), with this
    module's names."""
    global _build
    if _build is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_build", HERE / "mcp_build.py")
        with LOADING:
            if _build is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                loaded.bind(globals())
                _build = loaded
    return _build


_terms = None


def terms_module():
    """mcp_terms.py: the license terms of a catalog entry (CodeQL's), accepted once per user."""
    global _terms
    if _terms is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_terms", HERE / "mcp_terms.py")
        with LOADING:
            if _terms is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _terms = loaded
    return _terms


def build_question(text, yes=False):
    """The human's answer to TEXT (mcp add --build: what is built, from which commit, unsigned): yes with YES
    (--yes: asked already, by the app or the web interface), else asked on a terminal; without one, refused."""
    if yes:
        return True
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        raise ValueError("nothing is built without a yes: run it on a terminal, or look at what would be built "
                         "(--build-plan) and pass --yes with its --commit and --source-sha256")
    print(f"sandbox-ai mcp: {shown_text(text)}", file=sys.stderr)
    try:
        return input("sandbox-ai mcp: build it? [y/N] ").strip().lower() in ("y", "yes", "j", "ja")
    except EOFError:
        return False


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


PINS = {}


_change = None


def change_module():
    """mcp_change.py: `sandbox-ai mcp change` (an attached server's limits and folders while the start runs)."""
    global _change
    with LOADING:
        if _change is None:
            spec = importlib.util.spec_from_file_location("sandbox_mcp_change", HERE / "mcp_change.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _change = loaded
    return _change


def pins_module():
    """mcp_pins.py: the tool definitions pinned per project (sandbox-ai mcp tools)."""
    with LOADING:
        if "mcp_pins" not in PINS:
            spec = importlib.util.spec_from_file_location("sandbox_mcp_pins", HERE / "mcp_pins.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            PINS["mcp_pins"] = loaded
        return PINS["mcp_pins"]


def build_cli(a, sources):
    """mcp add NAME --build | --build-plan (mcp_build.py)."""
    if a.commit is not None and not re.fullmatch(r"[0-9a-f]{40}", a.commit):
        raise ValueError("--commit takes the full commit (40 hex digits)")
    if a.source_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", a.source_sha256):
        raise ValueError("--source-sha256 takes 64 hex digits")
    if a.no_pull:
        raise ValueError("--no-pull is for an image that is pulled; --build builds one")
    builder = build_module()
    options = {"local": a.local, "mounts": a.mount, "env": a.env, "network": a.network, "memory": a.memory,
               "pids": a.pids, "vpn": a.vpn, "backend": a.backend, "cpus": a.cpus, "tmp": a.tmp,
               "allow_private": a.allow_private, "allow_tcp": a.allow_tcp, "allow_hosts": a.allow_host}
    if a.build_plan:
        found = builder.build_and_add(a.name, options, sources, unsigned=a.unsigned, commit=a.commit,
                                      source_sha256=a.source_sha256, plan_only=True,
                                      out=lambda text: print(text, file=sys.stderr))
        print(json.dumps(found, indent=2))
        return 0
    try:
        builder.build_and_add(a.name, options, sources, unsigned=a.unsigned, commit=a.commit,
                              source_sha256=a.source_sha256, confirm=lambda text: build_question(text, a.yes),
                              accept_terms=a.accept_terms, confirm_terms=terms_module().terminal_question)
    except builder.BuildFailed as exc:
        # The log's end first, then what failed and where the whole log is: the last line (the app shows it).
        if exc.tail:
            print("sandbox-ai mcp: the log's end:\n" + shown_text(exc.tail), file=sys.stderr)
        print(f"sandbox-ai mcp: {exc.summary}" + (f"; the whole log: {exc.log}" if exc.log else ""), file=sys.stderr)
        return 1
    return 0


def endpoint_asked(name, read=None):
    """The address of server NAME on a machine of yours (x64dbg's plugin in your VM), typed on the terminal: its URL,
    or None (empty, the end of input)."""
    try:
        text = (read or (lambda prompt: (print(prompt, end="", file=sys.stderr, flush=True), input())[1]))(
            f"agent-sandbox: {name} is not added: its address on your machine, to add it now (http://ADDRESS:9094/; "
            "empty: cancel): ")
    except (EOFError, KeyboardInterrupt):
        return None
    return str(text or "").strip() or None


def endpoint_cli(a):
    """`sandbox-ai mcp endpoint NAME files|check [--json]` (endpoints.py): an endpoint entry's server on a machine of
    yours - its files written with the steps there, or whether it answers."""
    E = endpoints_module()
    definition = definitions().get(a.name)
    if not isinstance(definition, dict) or "endpoint_entry" not in definition:
        said = f"no server {a.name} on a machine of yours"
        # (on a terminal its address asked right there, then it is added and this goes on - dead-end round R30)
        url = None if a.json or not launcher().FIXES.on_terminal() else endpoint_asked(a.name)
        if not url:
            raise ValueError(f"{said}: sandbox-ai mcp add x64dbg --endpoint http://ADDRESS:9094/ (an endpoint entry "
                             "of the catalog)")
        command = ["sandbox-ai", "mcp", "add", "x64dbg", *(["--as", a.name] if a.name != "x64dbg" else []),
                   "--endpoint", url]
        if launcher().FIXES.run_one(command, True)[0] != 0:
            raise ValueError(f"{said}: it was not added")
        definition = definitions().get(a.name)
        if not isinstance(definition, dict) or "endpoint_entry" not in definition:
            raise ValueError(f"{said}: it was not added")
    if a.endpoint_command == "files":
        written = E.files(a.name, definition, destination=a.out)
        steps = E.steps(a.name, definition, written)
        warning = E.bind_warning(definition)
        if a.json:
            print(json.dumps({"name": a.name, "files": written, "steps": steps, "warning": warning}, indent=2))
        else:
            for item in written:
                print(f"{item['path']}\n  SHA-256 {item['sha256']} - for {item['for']}")
            for number, text in enumerate(steps, 1):
                print(f"{number}. {text}")
            if warning:
                print(f"warning: {warning}")
        return 0
    secret = definition.get("endpoint_token")
    token = (secret_value if a.json else offered_secret_value(secret_value, f"the token of {a.name}"))(secret) \
        if secret else None
    if secret and token is None:
        text = f"the secret {secret} is not set: sandbox-ai secrets set {secret} (the token of {E.label(definition)})"
        print(json.dumps({"name": a.name, "ok": False, "error": text}, indent=2) if a.json else f"sandbox-ai mcp: {text}")
        return 1
    found = E.probe(definition["endpoint"], lan=E.is_lan(definition), token=token)
    if found["ok"] and a.name in read_config()[1]:
        record = {**definition["endpoint_entry"], "server": found["server"], "tools": len(found["tools"]),
                  "checked": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        write_definition(a.name, validated_image({**definition, "endpoint_entry": record}, a.name))
    if a.json:
        print(json.dumps({"name": a.name, "endpoint": definition["endpoint"], **found,
                          "warning": E.bind_warning(definition)}, indent=2))
    else:
        print(E.probe_text({**definition, "_name": a.name}, found))
    return 0 if found["ok"] else 1


def burp_cli(a):
    """`sandbox-ai mcp burp extension|check [--as NAME] [--json]` (burp.py)."""
    B = burp_module()
    definition = definitions().get(a.local)
    if not B.is_burp(definition):
        # (what adds it - host mode, your own Burp - asked once on a terminal and done, then this goes on; without
        # one its fix block, which the app and the web page run in a terminal: dead-end round R30)
        said = f"no Burp server {a.local}"
        command = ["sandbox-ai", "mcp", "add", "burp", *(["--as", a.local] if a.local != "burp" else [])]
        F = launcher().FIXES
        if a.json or F.step_offered(f"{said}: add it (host mode: your own Burp)", command) != 0:
            raise ValueError(F.refusal(said, [F.fix("mcp", a.local, said, "add it (host mode: your own Burp; "
                                                    "--burp-mode container --burp-jar PATH: your jar in its "
                                                    "container)", [command], duration="a download")],
                                       flag=None, again="run it again"))
        definition = definitions().get(a.local)
        if not B.is_burp(definition):
            raise ValueError(f"{said}: it was not added")
    record = definition["burp"]
    if a.burp_command == "extension":
        written = B.extension(definition)
        if a.json:
            print(json.dumps({"name": a.local, **written}, indent=2))
        else:
            print(f"{written['path']}\nSHA-256 {written['sha256']} (from {written['image']})\nIn Burp: Extensions, "
                  "Add, Extension type Java, this file; then its MCP tab, Enabled (Server host 127.0.0.1)")
        return 0
    if record["mode"] != "host":
        text = (f"{a.local} runs Burp Suite {B.edition_title(record.get('edition'))} in its container (container "
                "mode): its tools answer once Burp started there, for each connection (sandbox-ai mcp start "
                f"{a.local})")
        print(json.dumps({"name": a.local, "mode": record["mode"], "edition": record.get("edition"), "ok": None,
                          "text": text}, indent=2) if a.json else text)
        return 0
    url = definition["endpoint"]
    found = B.probe(url)
    warning = B.bind_warning(B.http_module().checked_url(url)[1])
    if found["ok"]:
        changed = {**definition, "burp": {**record, "edition": found["edition"],
                                          "checked": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}}
        if a.local in read_config()[1]:
            write_definition(a.local, validated_image(changed, a.local))
    if a.json:
        print(json.dumps({"name": a.local, "mode": "host", "endpoint": url, **found, "warning": warning}, indent=2))
    else:
        print(B.probe_text(url, found))
        if warning:
            print(f"warning: {warning}")
    return 0 if found["ok"] else 1


def parser():
    """The parser of `sandbox-ai mcp` (cli)."""
    parser = argparse.ArgumentParser(prog="sandbox-ai mcp", formatter_class=help_style,
                                     description="Manage local MCP servers that run in their own sandboxes. Agents use "
                                                 "them with --mcp NAME.")
    parser.add_argument("-V", "--version", action=LauncherVersion)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="Defined servers, their status and the starts they serve")
    pinned = commands.add_parser("tools", help="The tool definitions pinned for a project (a change is asked)",
                                 description="The MCP tool definitions pinned for a project: a later change of a "
                                             "server's tools, prompts, resources or resource templates is asked "
                                             "about (approval kind mcp-tools).")
    pinned.add_argument("name", nargs="?", metavar="NAME", help="one server: its pinned tools with their definitions")
    pinned.add_argument("--project", metavar="DIR", default=".", help="the project (its main workspace; default: here)")
    pinned.add_argument("--forget", action="store_true", help="drop NAME's pin: its next list is pinned anew")
    pinned.add_argument("--repin", action="store_true", help="pin the list NAME's relay saw last instead (where the "
                                                             "hidden-text checker finds something in it: shown, and "
                                                             "asked on a terminal)")
    pinned.add_argument("--force", action="store_true", help="with --repin: pin it even with findings of the "
                                                             "hidden-text checker (for scripts)")
    pinned.add_argument("--all", action="store_true", help="the pins of every project, each with its folder")
    pinned.add_argument("--json", action="store_true", help="as JSON (for programs)")
    listing.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    start = commands.add_parser("start", help="Start a server sandbox now")
    start.add_argument("name")
    start.add_argument("-b", "--backend", choices=["podman", "bwrap"], default="podman", help="the sandbox backend of the server: podman or bwrap")
    start.add_argument("-v", "--vpn", metavar="PROFILE", help="Put this VPN profile in front (sandbox-ai vpn list)")
    start.add_argument("-f", "--for", dest="for_start", metavar="START",
                       help="for this agent start (sandbox-ai list): started as it starts it (its backend and rules) "
                            "and attached to it (as mcp attach)")
    start.add_argument("-r", "--restart", action="store_true",
                       help="with --for: a running start is restarted with it now (the agent continues its "
                            "conversation)")
    start.add_argument("-j", "--json", action="store_true",
                       help="the result as JSON (for programs); a refusal with its fixes")
    starts_module().module("sessions").add_again_options(start)  # (with --restart: what the restart does with them)
    starts_module().module("sessions").add_kept_options(start)  # (so too: what you kept 'always', R2-7)
    attaching = commands.add_parser("attach", help="Connect a server to an agent start (kept for its later starts)",
                                    usage="sandbox-ai mcp attach NAME START [--live | --restart] [--json]\n"
                                          "       sandbox-ai mcp attach --helper AGENT START --live [--json]")
    attaching.add_argument("name", metavar="NAME", help="the server (sandbox-ai mcp list); with --helper: START")
    attaching.add_argument("start", metavar="START", nargs="?", help="the agent start (sandbox-ai list)")
    attaching.add_argument("-H", "--helper", metavar="AGENT", choices=["claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode"],
                           help="the agent AGENT as a helper (an MCP server of its own sandbox), as --helper at a start")
    attaching.add_argument("-r", "--restart", action="store_true",
                           help="a running start is restarted with it now (the agent continues its conversation); "
                                "without it (and without --live) a running start reaches the server from its next "
                                "start")
    attaching.add_argument("-l", "--live", action="store_true",
                           help="into the running sandbox now, without a restart: its relay is opened and the agent's "
                                "MCP configuration updated (Claude Code: /mcp; Codex: after sandbox-ai kits "
                                "restart-agent START, inside its sandbox; OpenCode and the others: their next start, "
                                "or resume START --restart)")
    attaching.add_argument("-m", "--mount", action="append", default=[], metavar="TARGET=HOST[:ro|rw]",
                           help="with --live: a folder of the server's definition from another folder for this "
                                "start, as --mcp-mount NAME:TARGET=HOST takes it - for /work also exchange (a folder "
                                "of the session, the agent's /mcp/NAME; the default), empty (only the server sees "
                                "it) or workspace (the start's project); repeatable")
    attaching.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    starts_module().module("sessions").add_again_options(attaching)  # (with --restart: as resume --restart has them)
    starts_module().module("sessions").add_kept_options(attaching)  # (so too: what you kept 'always', R2-7)
    detaching = commands.add_parser("detach", help="take a server from an agent start",
                                              description="Take a server from an agent start (and with --live from "
                                                          "its running sandbox now).",
                                    usage="sandbox-ai mcp detach NAME START [--live] [--json]\n"
                                          "       sandbox-ai mcp detach --helper AGENT START [--live] [--json]")
    detaching.add_argument("name", metavar="NAME", help="the server; with --helper: START")
    detaching.add_argument("start", metavar="START", nargs="?", help="the agent start (sandbox-ai list)")
    detaching.add_argument("-H", "--helper", metavar="AGENT", choices=["claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode"], help="detach from this agent's helper start instead of NAME's start")
    detaching.add_argument("-l", "--live", action="store_true",
                           help="close its relay in the running sandbox now (the agent's connections to it end)")
    detaching.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    checking = commands.add_parser(
        "check", help="Start each server as a start would and ask it for its tools: ok, or why",
        description="Check MCP servers the way a start uses them: each is started as a start starts it (its "
                    "definition, limits, folder defaults and VPN; servers bound to the start's workspace get an "
                    "empty one), answers MCP initialize and tools/list through the same bridge an agent's connection "
                    "takes, and is stopped again if the check started it. One line per server: ok, or the reason and "
                    "the fix. The exit status is 1 when one failed.")
    checking.add_argument("names", nargs="*", metavar="NAME", help="the servers to check (default with --all: every "
                                                                  "defined one)")
    checking.add_argument("-a", "--all", action="store_true", help="every defined server")
    checking.add_argument("-b", "--backend", choices=["podman", "bwrap"], default="podman",
                          help="the sandbox backend to start them with: podman or bwrap")
    checking.add_argument("-v", "--vpn", metavar="PROFILE", help="put this VPN (or Tor) profile in front of each "
                                                                "server that reaches the network")
    checking.add_argument("-t", "--timeout", type=int, default=CHECK_SECONDS, metavar="SECONDS",
                          help=f"how long each server has to start and answer (default {CHECK_SECONDS})")
    checking.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    selftesting = commands.add_parser(
        "selftest", help="Start each server for real and speak MCP to it: ok, or why and the fix",
        description="The real test of MCP servers on this host: each is started as a start starts it (prerequisites "
                    "such as nft and nsenter, its image by its pinned digest, its rules and folders; a folder bound to "
                    "the start's workspace gets an empty temporary one), answers MCP initialize and tools/list "
                    "(and the catalog's own smoke calls when this host has the catalog checkout), and is stopped "
                    "again if the test started it; a running one is only asked for its tools. No network question is "
                    "asked and nothing new opened. One result per server: ok (tools, seconds) or the reason and the "
                    "fix - on a terminal what the failed ones lack is offered (with --fix done without asking) and "
                    "they are tested again. The exit status is 0 only if every server passed.")
    selftesting.add_argument("names", nargs="*", metavar="NAME", help="the servers to test (default: every defined one)")
    selftesting.add_argument("-b", "--backend", choices=["podman", "bwrap"], default="podman",
                             help="the sandbox backend to start them with: podman or bwrap")
    selftesting.add_argument("-t", "--timeout", type=int, default=SELFTEST_SECONDS, metavar="SECONDS",
                             help=f"how long each server has in all (default {SELFTEST_SECONDS})")
    selftesting.add_argument("-j", "--json", action="store_true",
                             help='print [{"name", "ok", "seconds", "tools", "reason", "fix"}] (for programs)')
    allowing = commands.add_parser(
        "allow", help="Release a target for a running server now (--keep: every start too)",
        description="Open a target for the running server NAME (and its instances) now: its connections and the next "
                    "ones reach it within a second, until it stops. --keep keeps it in its definition for every later "
                    "start. A cloud's metadata service as you name it, --allow-tcp ADDRESS:PORT or a network that holds it (with a "
                    "warning: it hands the server this host's cloud credentials), never by a name; refused while a start it "
                    "serves runs in the security "
                    "modes high or paranoid. What its rules refused, and the command that opens it: sandbox-ai mcp "
                    "show NAME, sandbox-ai logs.")
    allowing.add_argument("name", metavar="NAME")
    allowing.add_argument("-at", "--allow-tcp", action=ListAppend, default=[], metavar="IP:PORT",
                          help="An address and TCP port (192.168.1.33:27042, [fd00::7]:8080); repeatable")
    allowing.add_argument("-ap", "--allow-private", action=ListAppend, default=[], metavar="CIDR",
                          help="A network (192.168.1.0/24; an address: 192.168.1.33/32); repeatable")
    allowing.add_argument("-ah", "--allow-host", action=ListAppend, default=[], metavar="NAME:PORT",
                          help="A name and TCP port (gitea.example.org:443): looked up now and pinned, an answer in "
                               "your network too; repeatable")
    allowing.add_argument("-k", "--keep", action="store_true",
                          help="Also keep it in its definition (sandbox-ai mcp set): every later start reaches it")
    allowing.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    changing = commands.add_parser("change", help="An attached server's limits and folders for a running start, now",
                                   description=change_module().DESCRIPTION)
    change_module().add_arguments(changing)
    logging = commands.add_parser(
        "logs", help="What went wrong: its error output, failed calls, ends, refusals",
        description="Server NAME's logs in one place, for it and each of its instances (NAME.HASH): the newest lines "
                    "of its supervisor.log (its sandbox's starts and ends and the server's own error output, each "
                    "line marked mcp-server:), its failed tool calls with their error text and its ends by itself "
                    "(mcp-calls.jsonl), the connections its rules refused (egress-refused.jsonl) and its last "
                    "failure; each file's path (every call, not only the failed ones, is in its mcp-calls.jsonl).")
    logging.add_argument("name", metavar="NAME")
    logging.add_argument("-n", "--lines", type=int, default=LOGS_LINES, metavar="N",
                         help=f"the newest N lines of its supervisor.log (default {LOGS_LINES}; 0: none)")
    logging.add_argument("-f", "--follow", action="store_true",
                         help="then go on printing what its supervisor.log gets (Ctrl+C ends it)")
    logging.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    exchanging = commands.add_parser(
        "exchange", help="A session's MCP folders (exchange, empty): where, how big; --empty empties one",
        description="The folders sandbox-ai makes for a session's MCP servers: the exchange folder (the server's /work, "
                    "the agent's /mcp/NAME) and the empty one (only the server's). Their size, and the free space of "
                    "their disk; with --empty one is emptied (the folder stays). They go with the session.")
    exchanging.add_argument("start", nargs="?", metavar="START", help="only this start's (sandbox-ai list)")
    exchanging.add_argument("server", nargs="?", metavar="NAME", help="only this server's")
    exchanging.add_argument("-e", "--empty", action="store_true", help="empty the folder of START's server NAME now")
    exchanging.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    showing = commands.add_parser("show", help="One server: what it is, its folders, network, limits, variables")
    showing.add_argument("name")
    showing.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    commands.add_parser("stop", help="Stop a server sandbox: all of its instances (NAME.HASH: that one)").add_argument(
        "name")
    removing = commands.add_parser("remove", help="Remove a server of yours (mcp.json): stopped, detached, deleted",
                                   description="Take server NAME out of your mcp.json: its running instances stop, the "
                                               "starts that name it go without it (taken out of their options; a "
                                               "running one's relay closed), a remote server's login is deleted here. "
                                               "Asked first; its image stays (sandbox-ai gc).")
    removing.add_argument("name")
    removing.add_argument("-y", "--yes", action="store_true", help="Without the question (scripts)")
    removing.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    setting = commands.add_parser("set", help="change a server of yours (mcp.json)",
                                         description="Change a server of yours (mcp.json): its limits for every "
                                                     "start, its network, folders, variables, VPN; checked as add "
                                                     "checks them.")
    setting.add_argument("name")
    setting.add_argument("-M", "--memory", metavar="SIZE", help="Memory limit, e.g. 2g; default: back to the default")
    setting.add_argument("-C", "--cpus", metavar="N", help="CPU limit, e.g. 2 or 1.5; default: back to the default")
    setting.add_argument("-p", "--pids", metavar="N", help="Process limit, 16-4096; default: back to the default")
    setting.add_argument("-t", "--tmp", metavar="SIZE",
                         help="Size of its /tmp, e.g. 1g (memory: at most the memory limit); default: back to 64m")
    setting.add_argument("-R", "--recommended", action="store_true",
                         help="The limits its catalog entry recommends (those given here win)")
    setting.add_argument("-n", "--network", choices=NetworkChoices((*NETWORK_WORDS.values(), SESSION_WORD)),
                         help="the network of the server: egress-all (your default mcp_egress_default: what its "
                              "session's agent may reach, a question for the rest, or the whole internet), session "
                              "(that, whatever your default says), internet (the whole internet, whatever the session "
                              "allows: a warning), "
                              "allowlist (only the hosts its catalog entry declares), lan (the internet and your local "
                              "network: a warning), targets (only what you release: --allow-tcp, --allow-private, "
                              "--allow-host) or offline; none and full, their older names, are taken too")
    setting.add_argument("--tls-check", choices=tuple(TLS_CHECK_WORDS), metavar="on|off|default",
                         help="the TLS name check of this server's connections (egress-all or session): on - they must name "
                              "(SNI, or a plain request's Host) a host its session allows, else refused and asked; off; default: "
                              "your default mcp_tls_check (off)")
    setting.add_argument("-ap", "--allow-private", action=ListAppend, metavar="CIDR",
                         help="A network of yours the server may reach too (192.168.1.0/24; a warning), all of them; "
                              "one or more, separated by commas or spaces; repeatable")
    setting.add_argument("-at", "--allow-tcp", action=ListAppend, metavar="IP:PORT",
                         help="An address and TCP port of your network it may reach too (192.168.1.20:8080, "
                              "[fd00::7]:8080; a warning), all of them; one or more, separated by commas or spaces; "
                              "repeatable")
    setting.add_argument("-ah", "--allow-host", action=ListAppend, metavar="NAME:PORT",
                         help="A targets server's target by name (gitea.example.org:443): looked up when each "
                              "connection begins and pinned, an answer in your network too; all of them; one or more, "
                              "separated by commas or spaces; repeatable")
    setting.add_argument("--allow-given", dest="allow_given", action="store_const", const="yes",
                         help="Release the target named by a variable you give it (-e GITEA_HOST=...) without "
                              "asking (a targets server)")
    setting.add_argument("--no-allow-given", dest="allow_given", action="store_const", const="no",
                         help="Do not propose the target named by a variable you give it")
    setting.add_argument("--no-allow", action="store_true",
                         help="None of your network again (takes --allow-private, --allow-tcp and --allow-host away)")
    setting.add_argument("-m", "--mount", action="append", metavar="TARGET=HOST[:ro|rw]",
                         help="The folders (TARGET: in the server's container, of those its catalog entry takes; "
                              "HOST: a folder on this machine, a writable one is created; held to the host-path "
                              "policy of its start); one left out gets its default (/work the start's workspace, any "
                              "other one a folder of the server's own; HOST default: back to it); repeatable")
    setting.add_argument("--no-mounts", action="store_true", help="No folders (not even their defaults)")
    setting.add_argument("-e", "--env", action="append", metavar="NAME[=VALUE|@SECRET]",
                         help="The variables, all of them: NAME (your environment's, else the secret NAME), "
                              "NAME=VALUE (a value that is no secret, kept in the definition) or NAME@SECRET (that "
                              "secret of sandbox-ai secrets); repeatable")
    setting.add_argument("--no-env", action="store_true", help="No variables")
    setting.add_argument("-v", "--vpn", metavar="PROFILE", help="Its network only through this VPN profile")
    setting.add_argument("--no-vpn", action="store_true", help="No VPN of its own")
    setting.add_argument("-T", "--tool-timeout", metavar="SECONDS",
                         help="How long an agent waits for one call of it, 10-3600 seconds (a server whose commands "
                              "run long); default: back to sandbox-ai's (660)")
    setting.add_argument("-s", "--stop", action="store_true",
                         help="Stop its running instances now: the next start that uses it starts it with the change")
    setting.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    updating = commands.add_parser("update", help="take the newer image a server's catalog pins (signature checked)",
                                   description="Your servers whose catalog pins a newer image than they run (a "
                                               "definition keeps the digest it was added with) get it: the catalog "
                                               "read now, its signature checked as mcp add checks it, the image "
                                               "pulled by its digest; their folders, variables, limits, network and "
                                               "VPN stay. Asked first.")
    updating.add_argument("names", nargs="*", metavar="NAME", help="these servers (default: every server of yours "
                                                                     "from a catalog)")
    updating.add_argument("--check", action="store_true", help="only say which have a newer image; change nothing")
    updating.add_argument("-y", "--yes", action="store_true", help="without the question (scripts)")
    updating.add_argument("-N", "--no-pull", action="store_true", help="do not pull the new image (it is there)")
    updating.add_argument("-U", "--unsigned", action="store_true",
                          help="a server added unsigned: take its unsigned catalog's image (never in the security "
                               "modes high and paranoid)")
    updating.add_argument("--mode", choices=["open", "lax", "low", "medium", "high", "paranoid"],
                          help="the security mode it is judged in (default: your defaults' mode, else medium)")
    updating.add_argument("-c", "--catalog", action="append", default=[], metavar="FILE_OR_URL",
                          help="read this catalog instead of each server's own; repeatable")
    updating.add_argument("-s", "--stop", action="store_true",
                          help="stop their running instances now: the next start that uses them starts the new image")
    updating.add_argument("-r", "--restart", action="store_true",
                          help="restart their running instances now with the new image: the starts they serve reach "
                               "it at their next connection (their open MCP connections end)")
    restarting = commands.add_parser("restart", help="Restart a server's running instances (after mcp update)",
                                     description="Each running instance of the server is stopped and started again "
                                                 "as it was started (its start's options, its VPN), under its own "
                                                 "name: the starts it serves reach what its definition names now "
                                                 "with their next connection; their open MCP connections end.")
    restarting.add_argument("name", metavar="NAME")
    restarting.add_argument("-o", "--older", action="store_true",
                            help="only the instances that run an older image than its definition names")
    restarting.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    updating.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    catalog = commands.add_parser("catalog", help="Servers of the MCP catalogs (sandbox-ai-mcp, axross-mcp-hub)")
    catalog.add_argument("-c", "--catalog", action="append", default=[], metavar="FILE_OR_URL",
                         help="Read this catalog instead of the default ones; repeatable")
    catalog.add_argument("-j", "--json", action="store_true",
                         help="{entries: [...], problems: [...]}: each entry with the variables its catalog declares")
    added = commands.add_parser("add", help="Add a catalog server: pull its image by digest, write its definition")
    added.add_argument("name", help="Catalog entry, e.g. duckduckgo or hub:binwalk")
    added.add_argument("-a", "--as", dest="local", metavar="NAME", help="Name for --mcp (default: the entry's)")
    added.add_argument("-m", "--mount", action="append", default=[], metavar="TARGET=HOST[:ro|rw]",
                       help="A folder of the server (TARGET: in its container, one its catalog entry takes - "
                            "exiftool's and binwalk's /work, engram's and memory's data; HOST: a folder on this "
                            "machine, a writable one is created); held to the host-path policy of its start before "
                            "anything is pulled (not HOME itself, nothing of sandbox-ai's own); repeatable. A folder "
                            "left out gets its default: /work the workspace of the start that uses the server, any "
                            "other one a folder of the server's own (HOST default: that default)")
    added.add_argument("-e", "--env", action="append", default=[], metavar="NAME[=VALUE|@SECRET]",
                       help="A variable of the entry: NAME passes your environment's NAME, else the secret NAME "
                            "(required where the entry requires it, else only where there is one); NAME=VALUE keeps a "
                            "value that is no secret in the definition (ALLOW_PRIVATE_TARGETS=1; never a secret's); "
                            "NAME@SECRET takes the secret SECRET of sandbox-ai secrets; repeatable")
    added.add_argument("-n", "--network", choices=NetworkChoices((*NETWORK_WORDS.values(), SESSION_WORD)),
                       help="Override the entry's network: egress-all (your default mcp_egress_default: what its "
                            "session's agent may reach, a question for the rest, or the whole internet), session "
                            "(that, whatever your default says), internet (the whole internet: a warning), "
                            "allowlist (only the hosts its entry declares: the default of such an entry), lan (the "
                            "internet and your local network: a warning), targets (only what you release: the "
                            "default of a server whose target is yours - frida, gitea, grafana, kubernetes, imap, "
                            "burp) or offline; none and full, their older names, are taken too")
    added.add_argument("--tls-check", choices=tuple(TLS_CHECK_WORDS), metavar="on|off|default",
                       help="the TLS name check of this server's connections (egress-all or session): on - they must name "
                            "(SNI, or a plain request's Host) a host its session allows, else refused and asked; off; default: "
                            "your default mcp_tls_check (off)")
    added.add_argument("-ap", "--allow-private", action=ListAppend, default=[], metavar="CIDR",
                       help="A network of yours it may reach too, e.g. 192.168.1.0/24 (a warning); one or more, "
                            "separated by commas or spaces; repeatable")
    added.add_argument("-at", "--allow-tcp", action=ListAppend, default=[], metavar="IP:PORT",
                       help="An address and TCP port of your network it may reach too, e.g. 192.168.1.20:8080 "
                            "(SearXNG on your LAN; a warning); one or more, separated by commas or spaces; "
                            "repeatable")
    added.add_argument("-ah", "--allow-host", action=ListAppend, default=[], metavar="NAME:PORT",
                       help="A targets server's target by name, e.g. gitea.example.org:443: looked up when each "
                            "connection begins and pinned (an answer in your network too); one or more, separated "
                            "by commas or spaces; repeatable")
    added.add_argument("--allow-given", dest="allow_given", action="store_const", const="yes",
                       help="Release the target named by a variable you give it (-e GITEA_HOST=...) without asking "
                            "(a targets server: frida, gitea, grafana, imap); on a terminal it is asked, without one "
                            "the command is said")
    added.add_argument("--no-allow-given", dest="allow_given", action="store_const", const="no",
                       help="Do not propose the target named by a variable you give it")
    added.add_argument("-M", "--memory", metavar="SIZE", help="Memory limit, e.g. 2g (default 512m)")
    added.add_argument("-C", "--cpus", metavar="N",
                       help="CPU limit of each connection's container, e.g. 2 or 1.5 (default: half this host's CPUs)")
    added.add_argument("-p", "--pids", type=int, metavar="N", help="Process limit (default 128)")
    added.add_argument("-t", "--tmp", metavar="SIZE",
                       help="Size of its /tmp, e.g. 1g (default 64m; memory, so at most the memory limit)")
    added.add_argument("-c", "--catalog", action="append", default=[], metavar="FILE_OR_URL", help="also read this catalog (a file or an https URL; repeatable)")
    added.add_argument("-N", "--no-pull", action="store_true", help="Do not pull the image (it is there already)")
    added.add_argument("-b", "--backend", choices=["podman", "bwrap", "both"],
                       help="Podman (the image), Bubblewrap (the image's rootfs, checked and unpacked) or both; "
                            "default: Podman when it is there")
    added.add_argument("-U", "--unsigned", action="store_true",
                       help="Take an entry whose catalog is not signed by a trusted key (sandbox/mcp-signers); a "
                            "signature that does not verify is refused anyway")
    added.add_argument("-v", "--vpn", metavar="PROFILE",
                       help="Its network only through this VPN profile, with a kill switch (a server with network)")
    added.add_argument("--burp-mode", choices=list(burp_module().MODES),
                       help="The catalog's burp: host (the default: your own Burp, Community or Professional, loads "
                            "the extension jar - sandbox-ai mcp burp extension - and is reached on 127.0.0.1:9876 from "
                            "this host, never from an agent's sandbox) or container (your Burp jar runs headless in the "
                            "server's container: --burp-jar)")
    added.add_argument("--burp-url", metavar="URL",
                       help="Host mode: your Burp's MCP endpoint if not http://127.0.0.1:9876/mcp (this host's "
                            "loopback only)")
    added.add_argument("--burp-jar", metavar="PATH",
                       help="Container mode: your Burp jar (Community or Professional, PortSwigger's JAR download; "
                            "never passed on): linked into the server's own folder, its SHA-256 recorded and checked "
                            "before every start")
    added.add_argument("--burp-edition", choices=list(burp_module().EDITIONS),
                       help="Container mode: the edition of the jar (default: from its name); professional needs your "
                            "licence key as the secret BURP_LICENSE, activated online once in the container")
    added.add_argument("--endpoint", metavar="URL",
                       help="An endpoint entry (its server runs on a machine of yours: x64dbg in your Windows VM): "
                            "its MCP endpoint, http://ADDRESS:PORT/ - the machine's host-only address as digits (a "
                            "private address, never 0.0.0.0 or a public one); the relay alone reaches it")
    added.add_argument("--endpoint-token", metavar="SECRET",
                       help="An endpoint entry: the sandbox-ai secret with its token (default: the entry's, x64dbg: "
                            "X64DBG_TOKEN; sandbox-ai secrets set NAME), sent by the relay as the Bearer token - the "
                            "agent never sees it")
    remote_module().add_parser_options(added)
    added.add_argument("-B", "--build", action="store_true",
                       help="An entry with no signed image yet (not published): build it here with Podman from its "
                            "reviewed source - the catalog's repository at the catalog's exact commit, servers/NAME, "
                            "as its CI builds it - check it with its smoke test, and add it UNSIGNED (built here, not "
                            "signed). Asked first, naming the commit and the source archive's SHA-256")
    added.add_argument("--build-plan", action="store_true",
                       help="What --build would build (catalog, repository, commit, the source archive's SHA-256, the "
                            "question) as JSON; nothing is built")
    added.add_argument("--commit", metavar="SHA",
                       help="With --build: only this commit (the one asked about); refused when the catalog is at "
                            "another one now")
    added.add_argument("--source-sha256", metavar="HEX",
                       help="With --build: only a source archive of this SHA-256 (the one asked about)")
    added.add_argument("-y", "--yes", action="store_true",
                       help="With --build: build without the question (asked already: give --commit and "
                            "--source-sha256 of what was asked)")
    added.add_argument("--accept-terms", action="store_true",
                       help="An entry whose license has terms to accept (CodeQL: GitHub's CodeQL Terms; sandbox-ai mcp "
                            "catalog --json shows them): you have read them and accept - kept once for your user "
                            "(~/.config/sandbox-ai/mcp-terms.json), the server is given the variable its entry names "
                            "(--env CODEQL_TERMS_ACCEPTED=1 says the same). Without it the terms are shown and asked "
                            "on a terminal; elsewhere the command is refused")
    burping = commands.add_parser("burp", help="Burp Suite: its extension jar, its endpoint checked",
                                  description="The catalog's burp (sandbox-ai mcp add burp): host mode reaches the "
                                              "MCP extension in your own Burp from this host, container mode runs "
                                              "your Burp jar headless in the server's container.")
    burp_commands = burping.add_subparsers(dest="burp_command", metavar="COMMAND", required=True)
    for command, text in (("extension", "write the extension jar of the server's signed image for your Burp (sandbox-ai's "
                                        "data folder, burp/burp-mcp-all.jar) and show its path and SHA-256"),
                          ("check", "host mode: does Burp's MCP extension answer on its endpoint, with how many tools, "
                                    "Community or Professional (kept in the definition); a bind address other than "
                                    "loopback is warned about")):
        burp_command = burp_commands.add_parser(command, help=text, description=text[0].upper() + text[1:] + ".")
        burp_command.add_argument("-a", "--as", dest="local", default="burp", metavar="NAME",
                                  help="the server's name (default burp)")
        burp_command.add_argument("-j", "--json", action="store_true", help="the result as JSON")
    remote_module().login_parser(commands)
    endpointing = commands.add_parser("endpoint", help="a server on a machine of yours (x64dbg): its files, its check",
                                      description="An endpoint entry's server (sandbox-ai mcp add x64dbg --endpoint "
                                                  "URL) runs on a machine of yours - x64dbg in your Windows VM - and "
                                                  "is reached by the relay at its address.")
    endpointing.add_argument("name", metavar="NAME", help="the server's name (x64dbg)")
    endpoint_commands = endpointing.add_subparsers(dest="endpoint_command", metavar="COMMAND", required=True)
    for command, text in (("files", "write the files its signed image carries for that machine (x64dbg: the plugin "
                                    ".dp64 and .dp32; default: sandbox-ai's data folder, endpoints/NAME/), each checked "
                                    "against its SHA-256, and show the steps there"),
                          ("check", "does it answer at its endpoint (initialize, tools/list, with its token): its "
                                    "name, its tools (kept in the definition)")):
        endpoint_command = endpoint_commands.add_parser(command, help=text, description=text[0].upper() + text[1:] + ".")
        endpoint_command.add_argument("-j", "--json", action="store_true", help="the result as JSON")
        if command == "files":
            endpoint_command.add_argument("-o", "--out", metavar="DIR", help="write them here instead")
    exporting = commands.add_parser("export", help="what a server of yours is, for another host (no secret's value)",
                                    description="What the server NAME of your mcp.json is, as another host needs to "
                                                "know it (mcp import, mcp copy): a catalog server's entry and the "
                                                "choices you made, a server of your own's definition; the names of the "
                                                "secrets it uses, never a value; its host folders; its image.")
    exporting.add_argument("name")
    exporting.add_argument("-j", "--json", action="store_true", help="the document (what mcp import reads)")
    exporting.add_argument("--image", action="store_true",
                           help="its Podman image as podman save writes it, on standard output (mcp copy "
                                "--copy-image)")

    def resolving(command):
        command.add_argument("-a", "--as", dest="as_name", metavar="NEWNAME", help="under this name there")
        command.add_argument("--replace", action="store_true",
                             help="replace a server of that name there (asked first; --yes when nothing can ask)")
        command.add_argument("-y", "--yes", action="store_true", help="with --replace: without asking")
        command.add_argument("-P", "--path", action="append", default=[], metavar="OLD=NEW",
                             help="the source's folder OLD is NEW there (NEW=OLD keeps it; @workspace: the "
                                  "workspace of the start that uses it); a folder of the source is never mounted "
                                  "there unasked; repeatable")
        command.add_argument("-D", "--drop-path", action="append", default=[], metavar="OLD",
                             help="the source's folder OLD is a path of that machine, which means nothing there: "
                                  "the server's default folder there instead (/work: the start's workspace; any "
                                  "other: a folder of its own made there, new and empty); a command server's option "
                                  "naming OLD is left out; repeatable")
        command.add_argument("--secrets-later", action="store_true",
                             help="copied although a secret it uses is missing there (keep it before it starts)")
        command.add_argument("--pull-image", action="store_true",
                             help="a server of your own whose image is not there: Podman pulls it there by its digest")
        command.add_argument("--no-vpn", action="store_true", help="without the VPN profile it is behind")
        command.add_argument("-U", "--unsigned", action="store_true",
                             help="a catalog server its source took unsigned: take it unsigned there too")
        command.add_argument("--current-pin", action="store_true",
                             help="a catalog server: the image the catalog there pins, where it pins another")
        command.add_argument("-c", "--catalog", action="append", default=[], metavar="FILE_OR_URL",
                             help="the catalog to read there for a catalog server (default: the one it came from)")
        command.add_argument("-n", "--dry-run", action="store_true", help="say what would be done; change nothing")
        command.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    importing = commands.add_parser("import", help="take in a server another host exported (checked as add checks)",
                                    description="Take in the server of an export (sandbox-ai mcp export NAME --json "
                                                "on another host): a catalog server is added from the catalog as "
                                                "this host reads it (its signature checked here), a server of your "
                                                "own's definition is checked as mcp.json is. What this host cannot "
                                                "take as it is - a name it has, a secret it lacks, a folder of the "
                                                "source, an image it lacks, a VPN profile it lacks - is said with "
                                                "how to resolve it, and nothing is written.")
    importing.add_argument("file", metavar="FILE", help="the export (- reads standard input)")
    resolving(importing)
    copying = commands.add_parser("copy", help="copy servers from one host to another (sandbox-ai hosts)",
                                  description="Copy MCP servers from one host to another (sandbox-ai hosts; local: "
                                              "this machine): each exported there (mcp export), checked on the "
                                              "target (mcp import --dry-run: every problem of every server said, "
                                              "nothing written while there is one), then imported there. A catalog "
                                              "server is added from its catalog there (the same pinned image), never "
                                              "copied raw; secrets travel by name only.")
    copying.add_argument("names", nargs="+", metavar="NAME", help="servers of the source host (mcp list there)")
    copying.add_argument("-f", "--from", dest="source", required=True, metavar="HOST",
                         help="the host they are on (local: this machine)")
    copying.add_argument("-t", "--to", dest="target", required=True, metavar="HOST",
                         help="the host to copy them to (local: this machine)")
    copying.add_argument("--attach", metavar="RUN",
                         help="then attach them to this running start of the target (mcp attach --live there)")
    copying.add_argument("--copy-image", action="store_true",
                         help="a server of your own whose image the target lacks: sent from the source (podman save "
                              "| podman load, its size said); used only if it keeps its pinned digest there")
    resolving(copying)
    pulling = commands.add_parser("pull", help="pull a server's image again by its digest (Podman lost it)",
                                  description="Pull the image of an MCP server again by its digest, once Podman no "
                                              "longer has it (what a start lacks offers it); nothing for one there "
                                              "already. An image named by a tag or built here is added again "
                                              "instead (mcp remove, mcp add).")
    pulling.add_argument("name")
    pulling.add_argument("--image", metavar="REF@sha256:DIGEST",
                         help="this image (the start's own: a project file's server), not the one of your mcp.json")
    loading = commands.add_parser("image-load", help="load a server's image from standard input (mcp copy)",
                                  description="Load an image archive from standard input into Podman (what mcp copy "
                                              "--copy-image sends); it counts only when Podman then has REF, the "
                                              "server's pinned image.")
    loading.add_argument("ref", metavar="REF", help="REGISTRY/PATH@sha256:DIGEST")
    return parser


def cli(argv):
    a = parser().parse_args(argv)
    if a.command == "tools":  # mcp_pins.py, with the same options
        return pins_module().main(list(argv[1:]))
    if a.command == "change":  # mcp_change.py, with the same options
        return change_module().main(list(argv[argv.index("change") + 1:]))
    if a.command in ("export", "import", "copy", "image-load"):
        copier = copy_module()
        if a.command == "export":
            if a.image:
                return copier.save_image(a.name)
            document = copier.export(a.name)
            print(json.dumps(document, indent=2) if a.json else copier.export_text(document))
            return 0
        if a.command == "import":
            return copier.import_main(a)
        if a.command == "copy":
            return copier.copy_main(a)
        return copier.load_image(a.ref, out=lambda text: print(text, file=sys.stderr))
    if a.command == "burp":
        return burp_cli(a)
    if a.command == "login":
        return remote_module().login_main(a, definitions(), write_definition, added=remote_added)
    if a.command == "logout":
        return remote_module().logout_main(a, definitions())
    if a.command == "add" and (a.url or (a.name in remote_module().REMOTE_PRESETS and not a.catalog)):
        if a.local and a.url:
            raise ValueError("with --url NAME is the server's name: --as is not needed")
        if a.api_key_header and not a.api_key:
            raise ValueError("--api-key-header goes with --api-key")
        if a.api_key and (a.no_login or a.oauth_client_id or a.oauth_scope or a.oauth_client_document):
            raise ValueError("--api-key is the server's login: not with --no-login or --oauth-*")
        add_remote(a.local or a.name, a.url, transport="sse" if a.sse else "http", login=not a.no_login,
                   client_id=a.oauth_client_id, scope=a.oauth_scope, client_document=a.oauth_client_document,
                   key=a.api_key, header=a.api_key_header,
                   offer=lambda name: launcher().FIXES.next_offered(
                       f"type the API key of {name}" if a.api_key else f"log in to {name} in your browser",
                       ["sandbox-ai", "mcp", "login", name]))
        return 0
    if a.command == "add" and (a.sse or a.no_login or a.oauth_client_id or a.oauth_scope or a.oauth_client_document
                               or a.api_key or a.api_key_header):
        raise ValueError("--sse, --no-login, --api-key and --oauth-* are for a remote server (--url)")
    if a.command == "endpoint":
        return endpoint_cli(a)
    if a.command in ("catalog", "add"):
        sources = [(f"c{index}", value) for index, value in enumerate(a.catalog)] or None
    if a.command == "catalog":
        entries, problems = catalog_entries(sources)
        if a.json:
            print(json.dumps({"entries": [catalog_json(prefix, entry) for prefix, entry in
                                          sorted(entries, key=lambda pe: (pe[0], str(pe[1].get("name"))))],
                              "problems": [shown_text(str(problem))[:600] for problem in problems]},
                             indent=2))
            return 0
        for problem in problems:
            print(f"sandbox-ai mcp: catalog not read: {problem}", file=sys.stderr)
        t, rows = textout(), []

        def shown(text):  # (one cell, whatever a catalog holds: a newline in a title never makes another row)
            return shown_text(" ".join(str(text).split()))
        for prefix, entry in sorted(entries, key=lambda pe: (pe[0], str(pe[1].get("name")))):
            signature = (entry.get("_signature") or {}).get("state")
            network = "targets" if network_value(entry.get("network")) == "full" and own_target_entry(entry) else \
                str(network_word(network_value(entry.get("network", "none"))))
            what = shown(str(entry.get("title", ""))) + ("" if entry.get("digest") else " (not published yet)") + (
                f"; hosts {shown(', '.join(entry.get('hosts', [])))}" if entry.get("hosts") else "")
            rows.append([f"{shown(prefix)}:{shown(str(entry.get('name')))}", shown(network),
                         t.state("signed" if signature == "good" else "SIGNATURE BAD" if signature == "bad"
                                 else "unsigned"), what])
        t.table(["ENTRY", "NETWORK", "SIGNATURE", "WHAT"], rows, out=print, indent=0,
                empty="no catalog entries (sandbox-ai mcp catalog --catalog URL|FILE)")
        return 0
    if a.command == "add" and (a.build or a.build_plan):
        try:
            return build_cli(a, sources)
        except ValueError as exc:
            # (published meanwhile: its signed image added instead when asked - dead-end r9 s5a; it named the add)
            if getattr(exc, "code", None) != "published" or a.build_plan or not launcher().FIXES.step_asked(
                    f"{shown_text(str(exc).partition(': sandbox-ai mcp add')[0])}: add that one instead",
                    ["sandbox-ai", "mcp", "add", a.name]):
                raise
            return cli([word for word in argv if word not in ("--build", "--yes")])
    if a.command == "add":
        for option, given in (("--commit", a.commit), ("--source-sha256", a.source_sha256), ("--yes", a.yes)):
            if given:
                raise ValueError(f"{option} is for --build")
        try:
            given = {"mode": a.burp_mode, "url": a.burp_url, "jar": a.burp_jar, "edition": a.burp_edition}
            endpoint = {key: value for key, value in (("url", a.endpoint), ("token_secret", a.endpoint_token)) if value}
            add(a.name, a.local, a.mount, a.env, a.network, a.memory, a.pids, sources, pull=not a.no_pull, vpn=a.vpn,
                unsigned=a.unsigned, backend=a.backend, cpus=a.cpus, tmp=a.tmp, allow_private=a.allow_private,
                allow_tcp=a.allow_tcp, burp={k: v for k, v in given.items() if v} if any(given.values()) else None,
                endpoint=endpoint or None, allow_hosts=a.allow_host, allow_given=a.allow_given,
                accept_terms=a.accept_terms, confirm_terms=terms_module().terminal_question,
                tls_check=TLS_CHECK_WORDS[a.tls_check] if a.tls_check else None)
        except ValueError as exc:
            if getattr(exc, "code", None) != "build" or not (sys.stdin.isatty() and sys.stderr.isatty()):
                raise
            # Not published yet: on a terminal it goes on into the build's own question (what is built, from which
            # commit, unsigned - No first), as a start does; without one the refusal names --build (audit r2, C18).
            print(f"sandbox-ai mcp: {shown_text(str(exc).partition(': sandbox-ai mcp add')[0])}", file=sys.stderr)
            a.build = True
            return build_cli(a, sources)
        except subprocess.CalledProcessError as exc:
            # Its image could not be pulled (its last lines are said above): nothing is added - a message, never a
            # traceback (the app's Preparing tab shows this).
            local = a.local or str(a.name).rpartition(":")[2]
            print(f"sandbox-ai mcp: {shown_text(local)} is not added: pulling its image failed (exit status "
                  f"{exc.returncode}); check the network and Podman (sandbox-ai doctor), then add it again",
                  file=sys.stderr)
            return 1
        return 0
    if a.command == "pull":
        try:
            return pull_again(a.name, a.image)
        except subprocess.CalledProcessError as exc:
            print(f"sandbox-ai mcp: the image of {shown_text(a.name)} was not pulled (exit status {exc.returncode}); "
                  "check the network and Podman (sandbox-ai doctor)", file=sys.stderr)
            return 1
    if a.command == "update":
        say = (lambda text: print(text, file=sys.stderr)) if a.json else print
        result = update_servers(a.names, check=a.check, yes=a.yes, pull=not a.no_pull, unsigned=a.unsigned,
                                mode=a.mode or configured_mode(), stop_running=a.stop, out=say,
                                catalogs=[(f"c{index}", source) for index, source in enumerate(a.catalog)] or None,
                                restart=a.restart)
        if a.json:
            print(json.dumps(result, indent=2))
        return 0
    if a.command == "restart":
        say = (lambda text: print(text, file=sys.stderr)) if a.json else print
        result = restart_instances(a.name, out=say, only_older=a.older)
        if a.json:
            print(json.dumps(result, indent=2))
        return 1 if result["not_restarted"] else 0
    if a.command == "remove":
        interactive = sys.stdin.isatty() and sys.stderr.isatty() and not a.json

        def ask(question):
            print(f"sandbox-ai mcp: {shown_text(question)}", file=sys.stderr)
            return input("Remove it? [y/N] ").strip().lower() in ("y", "yes", "j", "ja")
        result = remove_server(a.name, yes=a.yes, ask=ask if interactive else None,
                               out=(lambda text: print(text, file=sys.stderr)) if a.json else print)
        if a.json:
            print(json.dumps(result, indent=2))
        return 0 if result["removed"] else 1
    if a.command == "set":
        changes = set_changes(a)

        def changed():
            return set_server(a.name, changes, stop_running=a.stop,
                              out=(lambda text: print(text, file=sys.stderr)) if a.json else print,
                              allow_given=a.allow_given)
        # (a catalog's server that is not added: what adds it offered on a terminal, then the change - R30)
        result = changed() if a.json else lacking_offered(changed, "mcp set", "set it again")
        if a.json:
            print(json.dumps(result, indent=2))
        return 0
    if a.command == "list":
        try:
            served = serving()
        except (OSError, ValueError) as exc:  # the starts could not be read: the servers are listed anyway
            print(f"sandbox-ai mcp: the starts they serve are unknown: {exc}", file=sys.stderr)
            served = {}
        found = server_list(served)
        if a.json:
            print(json.dumps(found, indent=2))
            return 0
        printable, t = shown_text, textout()
        rows, notes = [], []
        for e in found:
            login = e.get("login") or {}
            rows.append([e["name"], t.state(e["status"]) + (f" (needs {e['needs']})" if e.get("needs") else "")
                         + (" (older image)" if e.get("older") else "") + (" (!)" if e["last_problem"] else "")
                         + (" (needs login)" if login.get("needed") and not login.get("logged_in") else ""),
                         "-" if e["kind"] == "remote" else
                         limits_text(e["limits"]) + (" (below its catalog's)" if e["below_recommended"] else ""),
                         printable(", ".join(e["serves"]) or "-"),
                         printable(e["catalog"] + (", built here, not signed" if e.get("built") else
                                                   {True: ", signed", False: ", unsigned", None: ""}[e["signed"]])),
                         printable(e["command"])])
            if e["below_recommended"]:
                notes.append(f"{e['name']}: below the limits its catalog recommends ({limits_text(e['below_recommended'])})"
                             f": sandbox-ai mcp set {e['name']} --recommended")
            for i in e["instances"]:
                if i.get("leftover"):
                    notes.append(printable(f"{i['instance']}: {i['leftover']}; sandbox-ai mcp stop {i['instance']} "
                                           "ends it (sandbox-ai gc ends all of them)"))
            if e.get("newer"):
                notes.append(printable(newer_text(e["name"], e["newer"])))
            if e.get("older"):
                notes.append(printable(older_text(e["name"], e["older"])))
            if e.get("egress_note"):
                notes.append(printable(f"{e['name']}: {e['egress_note']}"))
            if e.get("refused"):
                newest = e["refused"][-1]
                notes.append(printable(f"{e['name']}: its network rules refused {newest.get('address')}:"
                                       f"{newest.get('port')}/{newest.get('protocol')} at {newest.get('time')} ("
                                       f"{newest.get('why')})" + (f"; release it: {newest['release']}"
                                                                  if newest.get("release") else "")
                                       + f" - sandbox-ai mcp show {e['name']} lists the newest"))
            if e["last_problem"]:
                problem = e["last_problem"]
                notes.append(printable(f"{e['name']}: {problem.get('time')}: {problem.get('what')}: {problem.get('why')}"
                                       f". Fix: {problem.get('fix')}" + (f" (its log: {problem['log']})"
                                                                         if problem.get("log") else "")))
            # Its instances with limits or folders of their own (--mcp-limits, --mcp-mount), below it.
            rows += [[f"  {i['instance']}", t.state(i["status"]), limits_text(i["limits"]), "-", "",
                      printable(", ".join([f"{m.get('target')}={m.get('host')}:{m.get('mode')}"
                                           for m in i.get("mounts") or [] if isinstance(m, dict)] + (
                          [f"linked to {i['linked'].get('service')}:{i['linked'].get('port')} of the run "
                           f"{i['linked'].get('run')}"] if isinstance(i.get("linked"), dict) else [])))]
                     for i in e["instances"] if i["instance"] != e["name"]]
        # (a narrow terminal: LIMITS, CATALOG, SERVES left out - mcp show and --json say them)
        headers, rows = t.fit_columns(["NAME", "STATUS", "LIMITS", "SERVES", "CATALOG", "COMMAND"], rows, (2, 4, 3))
        t.table(headers, rows, out=print, indent=0,
                empty="no MCP servers (sandbox-ai mcp catalog lists those to add)")
        if notes:
            print()
            for note in notes:
                for part in t.wrap(note, t.width()):
                    print(part)
        list_fixes_offered(found)
        return 0
    if a.command == "exchange":
        return exchange_cli(a)
    if a.command == "show":
        return show(a.name, a.json)
    if a.command == "logs":
        if a.lines < 0:
            raise ValueError("--lines N: 0 or more")
        return logs(a.name, a.lines, a.follow, a.json)
    if a.command == "allow":
        result = allow_running(a.name, {"allow_tcp": a.allow_tcp, "allow_private": a.allow_private,
                                        "allow_hosts": a.allow_host}, keep=a.keep,
                               out=(lambda text: None) if a.json else print)
        if a.json:
            print(json.dumps(result, indent=2))
        return 0
    if a.command == "selftest":
        if not 5 <= a.timeout <= 3600:
            raise ValueError("--timeout must be 5 to 3600 seconds")
        rows = selftest_servers(a.names, a.timeout, out=(lambda text: print(text, file=sys.stderr)) if a.json
                                else print, backend=a.backend)
        if not a.json:  # (what the failed ones lack offered on a terminal, then they are tested again)
            rows = rows_fixed(rows, lambda names: selftest_servers(names, a.timeout, out=print, backend=a.backend),
                              key="name", about="mcp selftest")
        if a.json:
            print(json.dumps(rows, indent=2))
        else:
            failed = [row["name"] for row in rows if not row["ok"]]
            print(f"{len(rows) - len(failed)} of {len(rows)} ok" + (f"; failed: {', '.join(failed)}" if failed else ""))
        return 1 if any(not row["ok"] for row in rows) else 0
    if a.command == "check":
        if bool(a.names) == a.all:
            raise ValueError("give the servers to check (NAME ...) or --all")
        if not 5 <= a.timeout <= 3600:
            raise ValueError("--timeout must be 5 to 3600 seconds")
        say = (lambda text: print(text, file=sys.stderr)) if a.json else print
        # (a server that is not added: what adds it offered on a terminal, then the check - dead-end round R20)
        rows = (check_servers(a.names, a.backend, a.vpn, a.timeout, out=say) if a.json else
                lacking_offered(lambda: check_servers(a.names, a.backend, a.vpn, a.timeout, out=say),
                                "mcp check", "check again"))
        rows = rows if a.json else rows_fixed(rows, lambda names: check_servers(names, a.backend, a.vpn, a.timeout,
                                                                             out=say))
        if a.json:
            print(json.dumps(rows, indent=2))
        else:
            failed = [row["server"] for row in rows if row["result"] == "failed"]
            print(f"{len(rows) - len(failed)} of {len(rows)} ok" + (f"; failed: {', '.join(failed)}" if failed else ""))
            for row in rows:  # (limits below its catalog's: raised when asked - dead-end r9 s5a)
                if "--recommended" in str(row.get("note") or ""):
                    launcher().FIXES.next_offered(f"raise {row['server']}'s limits to its catalog's",
                                                  ["sandbox-ai", "mcp", "set", row["server"], "--recommended"])
        return 1 if any(row["result"] == "failed" for row in rows) else 0
    if a.command == "start" and a.for_start is None:
        if a.restart:
            raise ValueError("--restart goes with --for START")
        given = launcher().parse_args(["codex", "--backend", a.backend])
        given.mcp_workspace = None  # (no start's: a server bound to the start's workspace is refused, start_folders)

        def started():
            servers = start_servers(given)
            if a.name not in servers:  # (what adds it - its catalog's, a remote preset - offered: dead-end round R20)
                raise unknown_server(given, a.name, servers)
            # What an agent start with --mcp NAME checks first (its image there, its folders, policy, secrets):
            # "started" was said for a server whose every connection would then fail (its image never pulled).
            fixes = []
            problems = [problem for problem in start_problems(given, [a.name], fixes=fixes)[0]
                        if not (a.vpn and problem.startswith(f"MCP server {a.name}: its VPN: "))]  # (in front)
            if problems:
                raise refused_with(problems, fixes, f"the MCP server {a.name}")
            return ensure_running(a.name, given, a.vpn)
        try:
            # What it lacks (its image not built: dead-end audit r4, Q4) and what is in its way (an instance of
            # another definition, behind another VPN: its stop - dead-end round R01, a line to type before) asked
            # about on a terminal and done, with --fix without asking, then the start; --json (the app, the web
            # page): the refusal with its fixes, which they offer.
            state = started() if a.json else lacking_offered(started, f"mcp start {a.name}", "start it again")
        except ValueError as exc:
            if not a.json:
                raise
            print(f"sandbox-ai mcp: {exc}", file=sys.stderr)
            return launcher().live_refused(exc)
        claim_server(instance_of(given, a.name))  # (it runs already for a start: the person's word makes it theirs)
        if a.json:
            print(json.dumps({"server": a.name, "state": state, "instance": instance_of(given, a.name),
                              "message": f"MCP server {a.name} {'runs' if state == 'running' else 'started'}"}))
        return 0
    if a.command in ("attach", "detach"):
        if (a.start is None) != bool(a.helper):
            raise ValueError(f"give {'--helper AGENT START' if a.helper else 'NAME START'}")
        name, target = (None, a.name) if a.helper else (a.name, a.start)
        say = (lambda text: print(text, file=sys.stderr)) if a.json else print
        if a.command == "detach" or a.live:
            if a.command == "attach" and a.restart:
                raise ValueError("--live attaches without a restart; --restart restarts: choose one")
            mounts = [word for value in getattr(a, "mount", None) or [] for word in ("--mcp-mount", f"{name}:{value}")]
            try:
                result = (detach(name, target, a.helper, a.live, out=say) if a.command == "detach" else
                          attach_offered(lambda: attach_live(name, target, a.helper, out=say, extra=mounts),
                                         f"mcp attach {name}", as_json=a.json))
            except ValueError as exc:
                restart = getattr(exc, "restart", None) or (["resume", target, "--restart", "--mcp", name] if name
                                                            else None)
                if not a.json and a.command == "attach" and restart and (
                        getattr(exc, "code", None) or launcher().LIVE_REASONS.get(getattr(exc, "reason", None))
                ) == "restart":
                    # (only a restart gives it: asked on a terminal and done here - audit r2, C14)
                    print(f"sandbox-ai mcp: {exc}", file=sys.stderr)
                    status = launcher().FIXES.restart_offered(exc, restart)
                    if status is not None:
                        return status
                    return 1
                if not a.json or a.command == "detach":
                    raise
                # (a restart gives it: the server joins the start's options and its sandbox starts again)
                print(f"sandbox-ai mcp: {exc}", file=sys.stderr)  # (as without --json; the structure on stdout)
                return launcher().live_refused(exc, restart=restart)
            if a.json:
                print(json.dumps(result, indent=2))
            return 0
        if a.helper:
            # A helper joins a start that runs (--live), or comes with a new start; a stopped start keeps its options.
            raise ValueError(f"--helper AGENT joins a running start: sandbox-ai mcp attach --helper {a.helper} "
                             f"{shown_text(target)} --live while it runs; for a start that does not run, "
                             f"give --helper {a.helper} to a new start (its kept options stay as they are)")
        a.name, a.start = name, target
        if getattr(a, "mount", None):
            raise ValueError("--mount goes with --live (a start that does not run keeps what it has: sandbox-ai mcp "
                             "change NAME START --mount ... --keep, once it runs)")
    if a.command in ("start", "attach"):
        interactive = sys.stdin.isatty() and sys.stdout.isatty() and not a.json

        def ask(question):
            answer = input(f"{shown_text(question)} [y/N] ")
            return answer.strip().lower() in ("y", "yes", "j", "ja")
        say = (lambda text: print(text, file=sys.stderr)) if a.json else print
        if (a.again or a.again_only or a.no_again or a.take_kept or a.no_take_kept) and not a.restart:
            raise ValueError("--again, --again-only, --no-again, --take-kept and --no-take-kept answer the questions "
                             "of a restart: they go with --restart")
        sessions = starts_module().module("sessions")
        try:
            result = attach_offered(lambda: attach(a.name, a.for_start if a.command == "start" else a.start,
                                                   restart=a.restart, start_server=a.command == "start",
                                                   vpn=getattr(a, "vpn", None), ask=ask if interactive else None,
                                                   out=say, again=sessions.again_choice(a),
                                                   take_kept=sessions.kept_choice(a)),
                                    f"mcp {a.command} {a.name}", as_json=a.json)
        except ValueError as exc:
            if not a.json:  # (mcp start --for --json too: its refusal with its fixes - dead-end round R01)
                raise
            print(f"sandbox-ai mcp: {exc}", file=sys.stderr)
            return launcher().live_refused(exc)
        if a.json:
            print(json.dumps(result, indent=2))
        elif a.command == "attach" and isinstance(result, dict):
            return attach_next_offered(a.name, a.start, result) or 0
        return 0
    return stop(a.name)


def attach_next_offered(name, start, result, fixes=None):
    """After `mcp attach NAME START` kept it for START's next start (RESULT): on a terminal what gives it now asked
    and done right here - for a start that runs, attached to the running sandbox (--live), else (declined) its
    restart with it; for one that does not run, its start (dead-end r9 s5a: each was a line to type). The exit
    status of what ran, None when nothing did."""
    fixes = fixes or getattr(launcher(), "FIXES", None)
    if fixes is None:
        return None
    if result.get("attached") == "after a restart":
        status = fixes.next_offered("attach it to the running sandbox", ["sandbox-ai", "mcp", "attach", name, start,
                                                                         "--live"])
        return status if status is not None else fixes.restart_offered(None, ["mcp", "attach", name, start,
                                                                              "--restart"])
    if result.get("attached") == "next start":
        return fixes.next_offered(f"start {start} with it", ["sandbox-ai", "resume", start])
    return None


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


def watched(directory, instance, definition, command):
    """COMMAND (one connection's container or Bubblewrap scope) under --internal-watch."""
    limits = default_limits(definition) or {}
    return [*cached_script("mcp.py"), "--internal-watch", str(directory), instance,
            str(limits.get("tmp", "64m")), str(limits.get("memory", "?")), str(limits.get("pids", "?")), "--",
            *command]


def full_text(exc):
    """"; the file system of PATH (...): N free, M inodes free ..." for an OSError EXC that is a full file system
    (ENOSPC, EDQUOT) with a file name - which file system, never "the disk" - else ""."""
    import errno
    if not isinstance(exc, OSError) or exc.errno not in (errno.ENOSPC, errno.EDQUOT) or not exc.filename:
        return ""
    with contextlib.suppress(Exception):
        found = statedirs_module().space(os.fsdecode(exc.filename))
        if found:
            return (f"; the file system of {statedirs_module().space_text(found)}: free space (sandbox-ai gc --check "
                    "shows what can go), then try again")
    return ""


def last_problem(instance):
    """The newest safeguards record of an instance (its state directory's: the container watch's, the bridge's), or
    None: {time, what, why, fix, log} - LOG the server's log (supervisor.log, where its own error output is)."""
    path = state_dir(instance) / WATCH_FILE
    if not path.is_file():
        return None
    records = safeguards_module().read(path, tail=1)
    if not records:
        return None
    entry = records[-1]
    return {**{key: entry.get(key) for key in ("time", "what", "why", "fix")},
            "log": str(state_dir(instance) / "supervisor.log")}
