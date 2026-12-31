# Part 4 of 5 of sandbox/mcp.py: not a module. mcp.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of mcp.py.
def helper_command(name, plan, a, directory, sock, gateway):
    """The launcher's command for helper NAME (agent_sandbox.add_helpers; its network PLAN, server_network): the
    agent in a sandbox of its own, with its login, its provider's hosts, kits, rules and hooks (unlike other
    servers), serving agent_mcp.py, which runs the agent for each task the lead gives it."""
    definition, _ = checked_plan(plan, "helper")
    agent = definition["helper"]
    rules = list(definition.get("rules") or [])
    if definition.get("project_rules") is not None:
        # The project's rules hold for the helper's own tools too; its sandbox reads no project file.
        path = directory / "project-rules.json"
        write_private(path, definition["project_rules"])
        rules.append(str(path))
    pod = pod_name(name)
    serve = ["python3", "-I", f"/opt/sandbox-ai/{AGENT_MCP.name}", agent,
             *(["--skip-permissions"] if definition.get("skip_permissions") else []),
             # On the run's LLM server: the options of the agent's command for that model (Codex's profile ...).
             *[word for option in definition.get("agent_options") or [] if isinstance(option, str)
               for word in ("--agent-option", option)]]
    # A helper on the run's LLM server (--llm): that server and model, the run's way to it, no provider host, no
    # login; else its own provider (its login and hosts).
    llm = definition.get("llm") if isinstance(definition.get("llm"), str) else None
    llm_words = ["--llm", llm, *[str(word) for word in definition.get("llm_options") or []]] if llm else []
    return [sys.executable, "-I", str(launcher().launcher_script()), agent,
            "--backend", a.backend, *(["--podman-url", a.podman_url] if a.podman_url else []),
            "--no-config", "--helper-of", name, *[value for path in rules for value in ("--rules", path)],
            *start_dns_words(a), *start_dns_allow_words(a),  # (the starts' DNS blocklists and exceptions: one setting)
            # What narrows the lead narrows its helper: the security mode, a read-only workspace, no login.
            "--mode", definition.get("mode") or "medium", "--telemetry", definition.get("telemetry") or "off",
            *(["--workspace-ro"] if definition.get("workspace_ro") else []),
            *(["--no-auth"] if definition.get("no_auth") else []),
            *(["--dangerously-skip-permissions"] if definition.get("skip_permissions") else []), *llm_words,
            # What narrows the lead on the same /work narrows its helper: what it hides, its budget, its privacy check.
            *[word for glob in definition.get("hide") or [] if isinstance(glob, str) for word in ("--hide", glob)],
            *(["--budget", str(definition["budget"])] if isinstance(definition.get("budget"), str) else []),
            *(["--privacy-check", "always"] if definition.get("privacy_check") == "always" else []),
            *(["--ask", definition["ask"]] if definition.get("ask") in ("on", "off", "allow") and
              definition.get("ask") != "on" else []),
            *(["--identity", definition["identity"]] if isinstance(definition.get("identity"), str) else []),
            *(["--git-identity"] if definition.get("git_identity") is True else []),
            *[word for value in definition.get("toolchains") or [] if isinstance(value, str)
              for word in ("--toolchain", value)],
            # An agent without a login (Goose, OpenHands, nanobot, Letta Code): the lead's keys, its only provider.
            *[word for key in definition.get("api_keys") or [] if isinstance(key, str)
              for word in ("--api-key", key)],
            "--state-dir", str(directory / "home"), "--mcp-socket-dir", str(sock),
            *(["--pod-name", pod] if a.backend == "podman" else []),
            *(["--mcp-approvals-dir", str(directory / "approvals")] if gateway and gateway.get("approvals") else []),
            *plan["launcher"],
            "--mount", f"{AGENT_MCP}:/opt/sandbox-ai/{AGENT_MCP.name}:ro",
            "--workspace", definition["workspace"], "--binary", "python3",
            "--", "-I", "/sandbox/runtime.py", "--internal-mcp-serve", f"{launcher().MCP_SERVE_DIR}/server.sock",
            *gateway_arguments(gateway), "--", *serve]


def started_for(a):
    """The start an MCP server is started for, recorded in its mcp.json (sandbox-ai list shows the server below it):
    {"start": the start directory's id or None, "run": the run id or None}, from the launcher's arguments A (its
    run_id and start key) or from a.started_for (mcp attach sets it); None for a server started on its own."""
    given = getattr(a, "started_for", None)
    if isinstance(given, dict):
        found = {key: given.get(key) if isinstance(given.get(key), str) else None for key in ("start", "run")}
    else:
        start = getattr(a, "start_key", None) or getattr(a, "start_id", None)
        run = getattr(a, "run_id", None)
        found = {"start": start if isinstance(start, str) else None, "run": run if isinstance(run, str) else None}
    if not any(found.values()):
        return None
    if not isinstance(given, dict):  # (the launcher starting it for its own start: it prepares that start until its
        with contextlib.suppress(Exception):  # run is registered - unused_reason keeps the server while it lives)
            found["launcher"] = {"pid": os.getpid(), "pid_start": net_module().process_start(os.getpid())}
    return found


def ensure_running_locked(name, a, vpn=None, instance=None, wait=True):
    """ensure_running under the lock of INSTANCE (start_instance: NAME, NAME.HASH with the start's own limits, folders
    or variables, or one of its own where NAME runs with another definition). WAIT False: a server it starts is left
    starting, and what it returns then is the function that waits until it is ready (begin_running)."""
    servers = start_servers(a)
    if name not in servers:
        raise ValueError(f"Unknown MCP server: {name}; defined: {', '.join(sorted(servers))}; add it with sandbox-ai "
                         "mcp add NAME (sandbox-ai mcp catalog lists the catalogs' servers)")
    limits, mounts = start_change(a, name)
    if mounts:  # the start's own folders: a writable one that is not there yet is made now (as mcp add makes it)
        check_start_mounts(a, {name: servers[name]}, create=True, out=lambda line: print(line, file=sys.stderr))
    mounts = start_folders(a, name, servers[name], mounts)  # (and the start's workspace where it is bound to it)
    make_workspace_folders(name, a, mounts)  # (its own folders of that workspace: there before it starts)
    base, definition = instance_for(name, servers[name], limits, mounts, start_env(a).get(name))
    definition = with_start_dns(a, definition)  # (the start's DNS blocklists: start_definition)
    definition, link, _note = linked(name, a, definition)  # (--mcp-service: the run's own instance, below)
    # What is started is what start_definition names - the session of an egress-all server too (review 0.2.81 e:
    # left out here, the server ran with no session and with another digest than the start's own check reckons).
    definition = with_start_session(a, definition)
    instance = instance if isinstance(instance, str) and server_of(instance) == name and \
        re.fullmatch(INSTANCE_PATTERN, instance) else base
    if link is not None:
        gateway = launcher().mcp_gateway(a, name, None, definition=definition)
        instance = linked_instance(name, definition_digest(
            {**definition, "gateway": gateway["rules"]} if gateway else definition, a.backend, a.podman_url),
            link["run"])
    directory = state_dir(instance)
    # How it is named in what is said: NAME, or NAME.HASH with its limits (an instance of a start's own limits) and
    # the folders of the start's own.
    label = name if instance == name else f"{instance} ({limits_text(default_limits(definition))}" + "".join(
        f"; {m['target']}={m['host']}:{m.get('mode', 'ro')}" for m in definition.get("mounts", [])
        if m["target"] in (mounts or {})) + ")"
    # The relay is the gateway: its rules come from this run's rulesets and are part of what the server is.
    gateway = launcher().mcp_gateway(a, name, directory / "approvals" if image_kind(definition)
                                     else launcher().MCP_APPROVALS_DIR, definition=servers[name])
    digest = definition_digest({**definition, "gateway": gateway["rules"]} if gateway else definition,
                               a.backend, a.podman_url)
    # Its network, decided in the one place for it (with VPN: behind that VPN, whatever the definition says).
    plan = server_network(instance, definition, vpn)  # (an instance: its own VPN container and pod)
    for line in metadata_said({"allow_tcp": definition.get("allow_tcp") or [],  # (said at each start too)
                               "allow_private": definition.get("allow_private") or []}):
        LOG.warning("mcp", f"{label}: {line}")
        print(f"agent-sandbox: MCP server {label}: {line}", file=sys.stderr)
    if plan.get("tor_note"):  # behind Tor, what of it does not work there (TOR_LIMITS), said as it starts
        LOG.info("mcp", plan["tor_note"])
        print(f"agent-sandbox: {plan['tor_note']}", file=sys.stderr)
    if image_kind(definition) and not is_remote(definition):  # (the DNS blocklists see a command server's lookups only)
        dns_note = dns_lists_image_note(name, a)
        if dns_note:
            LOG.info("mcp", dns_note)
            print(f"agent-sandbox: {dns_note}", file=sys.stderr)
    machine = launcher().on_machine(a) and image_kind(definition)
    if machine:
        # Its bridge runs in podman machine's VM, its Linux host (mcp_machine.py): what does not run there yet is
        # refused now, before anything is made.
        vpn_now = plan["vpn"] if plan.get("reaches") else None
        problem = machine_module().unsupported(name, definition, vpn=vpn_now)
        if problem:
            LOG.warning("mcp", f"{label}: refused - {problem}")
            error = ValueError(problem)
            offered = machine_module().unsupported_fixes(name, servers[name], vpn_now, launcher().FIXES.fix)
            if offered:  # (its own VPN taken away: offered, never only named - dead-end round R01)
                error.fixes = offered
            raise error
    # What would end each of its connections before the server answers (its image gone, no init for its containers,
    # its rootfs gone), refused now with the fix - for every way it is started or reused, as a start's own check
    # refuses it (runnable_problems): a running one too, whose image was removed meanwhile.
    problems, fixes = runnable_problems(name, definition, a, servers[name], image_there_before(a))
    if image_kind(definition) and plan.get("vpn") and plan.get("reaches") and \
            not plan.get("lent") and not plan.get("vpn_type"):
        # Its VPN profile cannot be read (gone, damaged): said now, as a start's own check says it - not as a VPN
        # container that never comes up. (A command server's launcher refuses it as any start does.)
        try:
            launcher().load_vpn_module().load_profile(plan["vpn"])
        except (OSError, ValueError) as exc:
            problems.append(f"MCP server {name}: its VPN: {exc}")
    if problems:
        LOG.warning("mcp", f"{label}: refused - " + "; ".join(problems))
        raise refused_with(problems, fixes, f"the MCP server {name}")
    if status(instance) == "running":
        if load_state(instance).get("definition") != digest:
            # Another project's definition of this name: its workspace must not reach this agent. Other rules
            # for it: they must not hold for this agent instead of its own.
            LOG.warning("mcp", f"{label}: refused - it runs with another definition or other rules")
            raise stop_first(f"MCP server {label} is running with a different definition or other rules; "
                             f"stop it first: sandbox-ai mcp stop {instance}", instance)
        # Behind the VPN this start puts it behind, or behind its own definition's (vpn None here): a server of
        # that definition started meanwhile with another (mcp start NAME --vpn OTHER) is not this one's way out.
        check_running_vpn(instance, vpn if vpn is not None else plan["vpn"] if plan["reaches"] else None)
        state = load_state(instance)
        try:
            # Shared by several starts: it is used again only while it still has its VPN (the tunnel's container
            # runs, its kill switch is in place, the server is in its namespace).
            verify_network(instance, {**plan, "vpn": state.get("vpn")}, a, state.get("podman_url"))
            usable = machine_ready(instance, a).get("ready",
                                                    (launcher().mcp_socket_dir(instance) / "server.sock").exists)()
        except ValueError as exc:
            print(f"agent-sandbox: MCP server {label} lost its VPN ({exc}); it is started again", file=sys.stderr)
            usable = False
        if usable:
            LOG.info("mcp", f"{label}: runs already (PID {state.get('pid')}); this start uses it")
            note_use_of(a, instance)  # (its run is registered only after its servers are up; a live attach's long ago)
            return "running"
        LOG.info("mcp", f"{label}: runs, but its socket or its VPN is gone; it is stopped and started again")
        stop_locked(instance)  # alive but its socket (or its VPN) is gone: replace it rather than start a second one
    held = held_elsewhere(instance, plan)  # a tunnel of its own of a profile another sandbox holds: said now
    if held:
        LOG.warning("mcp", f"{label}: refused - {held}")
        raise ValueError(held)
    lender = launcher().load_vpn_module() if plan["lent"] else None
    not_lent = lender.lent_tunnel_problem(plan["lent_by"], lender.lends_by_volume(a)) if lender is not None else None
    if not_lent:
        # (a run that ended, or one whose lender could not start: it went on without it and wrote down why)
        LOG.warning("mcp", f"{label}: refused - the run {plan['lent_by']} does not lend its tunnel: {not_lent}")
        raise ValueError(f"MCP server {label} borrows the tunnel of the run {plan['lent_by']} (--vpn {plan['vpn']}), "
                         f"which does not lend it now: {not_lent}")
    check_vpn_starts(instance, plan)  # never back outside the VPN of a running start that reaches it
    sock = launcher().mcp_socket_dir(instance)
    definition = plan["definition"]
    variables = {}
    if image_kind(definition):
        # Its variables (required ones, optional ones there are, plain values, secrets), every problem at once; its
        # containers get exactly these, each --env=NAME with the value in the bridge's environment.
        variables, problems = run_variables(name, definition)
        if problems:
            raise ValueError("; ".join(problems))
        if definition.get("ssh_key"):
            # What an upload is checked against beside keys - the secrets of this run, never kept with the definition
            variables.update(ssh_keys_module().start_variables(definition, a, launcher()))
        definition = run_definition(definition, variables)
        plan = {**plan, "definition": definition}
    # The server sandbox can write its socket directory: start from a fresh one. Questions of an earlier
    # server are void: their asker is gone.
    # Emptied where it is, never replaced (0.2.2): a running start's sandbox has this very folder bound (its relay
    # reaches server.sock in it), so a server restarted in place (mcp restart, mcp update --restart) is reached by
    # that start's next connection; a new folder would leave the start with the old, empty one.
    emptied(sock)
    shutil.rmtree(directory / "approvals", ignore_errors=True)
    for path in (directory, sock, directory / "home", directory / "work", directory / "approvals"):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.chmod(0o700)
    if image_kind(definition):
        check_image_mounts(name, definition)
        check_image_policy(name, definition)
        # A container (or a Bubblewrap sandbox of the image's rootfs) per connection, started by a small bridge on
        # this host: it brings its own isolation (image_command, mcp_rootfs.bwrap_args); the bridge only connects
        # the socket with its stdio. Bubblewrap when the run's backend is bwrap and the rootfs is there, or when
        # there is only the rootfs.
        # (With a VPN the plan has the Podman form only: a VPN is a container's network namespace.)
        engine = "bwrap" if "rootfs" in definition and (a.backend == "bwrap" or "image" not in definition) else "podman"
        if is_endpoint(definition):
            engine = "host"  # reached at its endpoint on this host: no container (mcp_http.py below)
        unenforced = unenforced_text(label) if engine == "podman" else None
        if unenforced:  # (said as the agent's own limits are: the human decides whether that is enough)
            LOG.info("mcp", unenforced)
            print(f"agent-sandbox: {unenforced}", file=sys.stderr)
        if machine:  # (its bridge, the egress guard and nft run in the VM: python3, nft and nsenter there)
            problem = machine_module().tools_problem()
            if problem:
                LOG.warning("mcp", f"{label}: refused - {problem}")
                raise ValueError(f"MCP server {label}: {problem}")
        elif plan.get("egress") and not plan["vpn"]:
            # Its egress rules are loaded with this host's nft: without it the server would reach your network.
            problem = egress_module().prerequisite_problem(engine)
            if problem:
                LOG.warning("mcp", f"{label}: refused - {problem}")
                raise ValueError(f"MCP server {label}: {problem}")
        # (on a Mac it listens in the Podman volume the agents' sandboxes mount, in the VM: mcp_machine.py)
        vm_socket = machine_module().volume_socket(launcher().mcp_volume(sock)) if machine else None
        bridge = [*cached_script("runtime.py"), "--internal-mcp-serve", vm_socket or str(sock / "server.sock"),
                  *gateway_arguments(gateway), "--"]
        if engine == "host":
            # Burp's MCP extension in your own Burp (burp.py's host mode): for each connection mcp_http.py on this
            # host speaks to its endpoint on loopback, behind the relay - the gateway with this start's MCP rules,
            # the records, the questions. No agent's sandbox reaches the port; this server has no network of its own.
            # An endpoint on a machine of yours (x64dbg's plugin in your VM, endpoints.py): --lan, its one private
            # address; its token from your secrets into mcp_http.py's environment (never an argument).
            cmd = [*bridge, sys.executable, "-I", str(HERE / "mcp_http.py"),
                   *(["--lan"] if endpoints_module().is_lan(definition) else []), definition["endpoint"]]
            if is_remote(definition):  # (hosted on the internet: https to that host alone, its login's token)
                cmd = [*bridge, *remote_module().relay_command(definition, sys.executable, HERE)]
        elif engine == "bwrap":
            if plan["vpn"]:
                raise ValueError(f"MCP server {name}: no VPN under Bubblewrap")  # (server_network refused it before)
            if not Path(definition["rootfs"]["path"]).is_dir():
                raise ValueError(f"MCP server {name}: its rootfs is gone ({definition['rootfs']['path']}); add it "
                                 "again: sandbox-ai mcp add ... --backend bwrap")
            checked = directory / "rootfs-definition.json"
            # With its egress (mcp_rootfs.run loads the rules into each connection's namespace before it runs).
            write_private(checked, {**definition, "egress": plan.get("egress")})
            # Each connection under the watch (what ends its processes is recorded: watched), Bubblewrap too.
            cmd = [*bridge, *watched(directory, instance, definition,
                                     rootfs_module().bwrap_command(checked, definition, launcher()))]
        elif not plan["vpn"]:
            cmd = [*bridge, *watched(directory, instance, definition, connection_command(plan))]
        else:
            # The VPN's container first (checked; a failure stops the server), then the bridge, whose connections'
            # containers join its network namespace through the guard (connection_command). The wrapper is the
            # supervisor: stopping it takes the tunnel down too, and the tunnel's end stops the server. The watch is
            # outside the guard: it hands the guard's podman run line a --cidfile (podman create takes it), nothing
            # that chooses a network.
            if plan["vpn_type"] == "tor" and not definition.get("mounts"):
                check_tor_image_user(name, definition["image"])  # with mounts it runs as 0:0 anyway
            # Behind the start's tunnel, lent: the VPN container borrows it (no tunnel, no key of its own).
            wrapper = ["--internal-mcp-borrow", str(plan["vpn"]), plan["vpn_container"], str(sock.resolve()),
                       plan["lent_by"]] if plan["lent"] else \
                ["--internal-mcp-vpn", str(plan["vpn"]), plan["vpn_container"], str(sock.resolve())]
            cmd = [sys.executable, "-I", str(HERE / "vpn.py"), *wrapper, "--", *bridge,
                   *watched(directory, instance, definition, connection_command(plan))]
        environment = dict(os.environ)
        environment.update(variables)
        for key in (endpoints_module().TOKEN_ENV, endpoints_module().HINT_ENV, "SANDBOX_AI_MCP_HTTP_OAUTH",
                    "SANDBOX_AI_MCP_HTTP_OAUTH_URL", "SANDBOX_AI_MCP_HTTP_BROKER", "SANDBOX_AI_MCP_HTTP_KEY",
                    "SANDBOX_AI_MCP_HTTP_HEADER"):
            environment.pop(key, None)  # (only this server's own, below)
        if engine == "host" and remote_module().needs_key(definition):
            # Its API key (dead-end round R30): the relay's mcp_http.py reads it from your secrets as it starts (a
            # name in its environment, never the key); on a Mac the relay runs in the VM, so the key goes there on
            # the tether's standard input as an endpoint's token does (never an argument).
            key = remote_module().key_value(name, ask=True)
            if key is None:
                raise ValueError(remote_module().start_problem(name, definition))
            if machine:
                environment[endpoints_module().TOKEN_ENV] = key
            else:
                environment["SANDBOX_AI_MCP_HTTP_KEY"] = name
            if definition["remote"].get("header"):
                environment["SANDBOX_AI_MCP_HTTP_HEADER"] = definition["remote"]["header"]
        if engine == "host" and remote_module().needs_login(definition):
            # Its OAuth login: the relay's mcp_http.py reads the tokens from your secrets for each request (a name,
            # never a token, in its environment) and refreshes them.
            environment["SANDBOX_AI_MCP_HTTP_OAUTH"] = name
            if machine:  # (macOS: the relay runs in the VM, the login stays here - the tether's token broker)
                environment[machine_module().OAUTH_URL_ENV] = definition["remote"]["url"]
        if engine == "host" and definition.get("endpoint_token"):
            token = secret_value(definition["endpoint_token"])
            if token is None:
                raise ValueError(f"MCP server {name}: its token is not set: sandbox-ai secrets set "
                                 f"{definition['endpoint_token']}")
            environment[endpoints_module().TOKEN_ENV] = token
        if engine == "host" and "endpoint_entry" in definition:
            hint = endpoints_module().guide(definition).get("hint")
            if hint:
                environment[endpoints_module().HINT_ENV] = hint.replace("{name}", name)
        # The bridge compares every folder with what was checked here before each connection's container.
        environment["SANDBOX_AI_MCP_MOUNTS"] = json.dumps(mount_records(definition))
        # What it cannot serve and a server that ended before it answered: said to the agent with the server's name
        # (sandbox-ai mcp show NAME) and recorded beside the container watch's records (last_problem).
        environment.update(SANDBOX_AI_MCP_NAME=name, SANDBOX_AI_MCP_INSTANCE=instance,
                           SANDBOX_AI_MCP_RECORDS=str(directory / WATCH_FILE))
        if plan["vpn"] and plan.get("egress"):
            # Its VPN container loads its egress rules (and pins its hosts through the tunnel); each connection's guard
            # checks them (vpn.mcp_wrapper, vpn.mcp_guard).
            environment[egress_module().EGRESS_ENV] = json.dumps(plan["egress"], sort_keys=True)
        # What was released while an earlier run of it ran (sandbox-ai mcp allow) lasted until that one ended.
        (directory / egress_module().RELEASED_FILE).unlink(missing_ok=True)
        # (and what a server started on its own was answered "for the run"; a session's are its run's)
        egress_module().session_module().forget_decisions(directory)
        egress_module().sweep_instance(instance, directory)  # (questions of a guard that was killed: closed)
        log = directory / "supervisor.log"
        token = None
        if machine:  # the Mac's supervisor: the tether; the variables go to the VM on its standard input
            token = os.urandom(8).hex()
            machine_module().forget_ready(directory)
            environment[machine_module().FORWARD_ENV] = json.dumps(sorted(
                {*variables, *(key for key in environment if key.startswith("SANDBOX_AI_MCP")),
                 egress_module().EGRESS_ENV} - {machine_module().FORWARD_ENV}))
            cmd = machine_module().tether_command(sock, directory, token, vm_socket, cmd)
        process = start_logged(cmd, directory, cwd=str(directory), env=environment)
        LOG.info("mcp", f"{label}: its bridge starts ({engine}, {'behind the VPN ' + plan['vpn'] if plan['vpn'] else 'no VPN'}"
                        f"), PID {process.pid}; its log: {log}")
        save_state(instance, {"pid": process.pid, "pid_start": launcher().process_start(process.pid, PROC),
                              "server": name, "limits": default_limits(definition),
                              "image": definition.get("image"), "backend": engine, "definition": digest,
                          # The folders it mounts (a start's own, --mcp-mount: shown by mcp list beside its instance).
                          **({"mounts": [{key: m.get(key, "ro") for key in ("target", "host", "mode")}
                                         for m in definition["mounts"]]} if definition.get("mounts") else {}),
                          **({"rootfs": definition["rootfs"]["sha256"]} if engine == "bwrap" else {}),
                          "vpn": plan["vpn"], "lent_by": plan["lent_by"],
                          # Linked to a service of one run (--mcp-service): that run's alone, stopped with it.
                          **({"linked_run": link["run"], "service_link": link} if link else {}),
                          **({"machine": {"socket": vm_socket, "volume": launcher().mcp_volume(sock), "token": token}}
                             if machine else {}),
                          "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                          "started_for": started_for(a)})
        def started():
            ready = {"ready": machine_module().ready_probe(directory, token)} if machine else {}
            waited(instance, lambda: wait_for_socket(sock / "server.sock", log, process, name=label, **ready), log)
            verified_or_stopped(instance, plan, a)
            form = (f"Bubblewrap, rootfs {definition['rootfs']['sha256'][:12]}" if engine == "bwrap"
                    else f"reached at {definition['endpoint']} from " + ("podman machine's VM" if machine else
                                                                          "this host") if engine == "host"
                    else f"container {definition['image']}")
            # What it reaches (the start's summary): its network as this start runs it - a linked one's as targets.
            reach = "" if engine == "host" else f"; network: {network_label(plan['definition'])}"
            needs = None
            with contextlib.suppress(Exception):  # (what it is made for and is not given: a word, not a failure)
                needs = server_needs(definition, behind=plan.get("vpn_type") or "", given=start_env(a).get(name, {}))
            print(f"agent-sandbox: MCP server {label} started ({form}){reach}" + (f"; needs {needs}" if needs else ""),
                  file=sys.stderr)
            return "started"
        return started() if wait else started
    pod = pod_name(instance)
    if a.backend == "podman" and launcher().remove_stale_pod(a, pod, sock.resolve()):
        print(f"agent-sandbox: removed pod {pod} left behind by an earlier MCP server {instance}", file=sys.stderr)
    if "helper" in definition:
        cmd = helper_command(name, plan, a, directory, sock, gateway)
        process = start_logged(cmd, directory)
        LOG.info("mcp", f"{name}: the helper {definition['helper']} starts in its own sandbox, PID {process.pid}; its "
                        f"log: {directory / 'supervisor.log'}")
        save_state(name, {"pid": process.pid, "pid_start": launcher().process_start(process.pid, PROC),
                          "command": cmd[cmd.index("--", cmd.index("--internal-mcp-serve")) + 1:],
                          "helper": definition["helper"], "backend": a.backend, "podman_url": a.podman_url,
                          "definition": digest, "vpn": plan["vpn"], "lent_by": plan["lent_by"],
                          "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                          "started_for": started_for(a)})
        def started():
            waited(instance, lambda: wait_for_socket(sock / "server.sock", directory / "supervisor.log", process,
                                                     name=name, **machine_ready(name, a)), directory / "supervisor.log")
            verified_or_stopped(instance, plan, a)
            print(f"agent-sandbox: helper {definition['helper']} ({name}) started in its own sandbox", file=sys.stderr)
            return "started"
        return started() if wait else started
    cmd = server_command(instance, plan, a, directory, sock, gateway)
    log = directory / "supervisor.log"
    process = start_logged(cmd, directory)
    LOG.info("mcp", f"{label}: starts in its own sandbox ({a.backend}"
                    f"{', behind the VPN ' + plan['vpn'] if plan['vpn'] else ''}), PID {process.pid}; its log: {log}")
    save_state(instance, {"pid": process.pid, "pid_start": launcher().process_start(process.pid, PROC),
                          "server": name, "limits": default_limits(definition),
                          "command": definition["command"], "backend": a.backend,
                          "podman_url": a.podman_url, "definition": digest, "vpn": plan["vpn"],
                          "lent_by": plan["lent_by"], "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                          "started_for": started_for(a)})
    def started():
        waited(instance, lambda: wait_for_socket(sock / "server.sock", log, process, name=label,
                                                 **machine_ready(instance, a)), log)
        verified_or_stopped(instance, plan, a)
        print(f"agent-sandbox: MCP server {label} started in its own sandbox", file=sys.stderr)
        return "started"
    return started() if wait else started


def emptied(directory):
    """DIRECTORY with nothing in it, the folder itself kept (its inode: a bind mount of it stays valid); a link or a
    file in its place is removed (and the folder made by the caller)."""
    path = Path(directory)
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        with contextlib.suppress(OSError):
            path.unlink()
        return
    if not path.is_dir():
        return
    for child in list(path.iterdir()):
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child, ignore_errors=True)
        else:
            with contextlib.suppress(OSError):
                child.unlink()


def waited(instance, wait, log):
    """WAIT() (a server's socket awaited), with its time and its failure in launcher.log (the server's own log: LOG)."""
    begun = time.monotonic()
    try:
        wait()
    except Exception as exc:
        LOG.warning("mcp", f"{instance}: did not come up after {time.monotonic() - begun:.1f} s (its log: {log})", exc)
        with contextlib.suppress(AttributeError, TypeError):
            exc.launch_logged = True  # (the start's own line names the server without saying all of this again)
        raise
    LOG.info("mcp", f"{instance}: its socket is there after {time.monotonic() - begun:.1f} s")


def server_command(name, plan, a, directory, sock, gateway):
    """The launcher's command for the command server NAME (its network PLAN, server_network): the server in a
    sandbox of its own with no credentials, its own options, and the VPN the plan puts in front."""
    definition, _ = checked_plan(plan, "command")
    return [sys.executable, "-I", str(launcher().launcher_script()), definition.get("agent", "codex"),
            "--backend", a.backend, *(["--podman-url", a.podman_url] if a.podman_url else []),
            "--no-provider-defaults", *server_options(definition, plan["vpn"]), "--no-auth", "--no-config",
            "--state-dir", str(directory / "home"), "--mcp-socket-dir", str(sock),
            *(["--pod-name", pod_name(name)] if a.backend == "podman" else []),
            *(["--mcp-approvals-dir", str(directory / "approvals")] if gateway and gateway.get("approvals") else []),
            *plan["launcher"],
            "--workspace", definition.get("workspace") or str(directory / "work"), "--binary", "python3",
            "--", "-I", "/sandbox/runtime.py", "--internal-mcp-serve", f"{launcher().MCP_SERVE_DIR}/server.sock",
            *gateway_arguments(gateway), "--", *definition["command"]]


def start_logged(cmd, directory, **options):
    """Start a server's supervisor CMD with its output through the log reader (`mcp.py --internal-log DIR`,
    a process of its own: the server outlives this launcher)."""
    read, write = os.pipe()
    try:
        with open(os.devnull, "rb") as null:
            subprocess.Popen([*cached_script("mcp.py"), "--internal-log", str(directory)],
                             stdin=read, stdout=null, stderr=null, start_new_session=True)
        return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=write, stderr=write, start_new_session=True,
                                **options)
    finally:
        os.close(read)
        os.close(write)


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
    as desktop notifications, as an agent's do."""
    stop = threading.Event()
    with contextlib.suppress(Exception):  # notifications are a convenience; the log must be written regardless
        spec = importlib.util.spec_from_file_location("approvals_for_mcp", HERE / "approvals.py")
        approvals = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(approvals)
        threading.Thread(target=approvals.watch, args=(Path(directory) / "approvals", stop), daemon=True).start()
    try:
        split_log(directory, sys.stdin.buffer)
    finally:
        stop.set()
    return 0


def option_value(options, name):
    """The last value of option NAME in OPTIONS (as on a command line), or None."""
    value = None
    for index, token in enumerate(options):
        if token == name and index + 1 < len(options):
            value = options[index + 1]
        elif token.startswith(name + "="):
            value = token.partition("=")[2]
    return value


def stop(name, timeout=30):
    """Stop server NAME: all of its instances (NAME and the NAME.HASH of starts with limits of their own); an instance
    NAME.HASH alone."""
    if "." in name or not re.fullmatch(MCP_NAME_PATTERN, name):
        with server_lock(name):
            return stop_locked(name, timeout)
    others = [instance for instance in instances(name, include_stopped=True)
              if instance != name and status(instance) == "running"]
    with server_lock(name):
        stop_locked(name, timeout, quiet=bool(others))
    for instance in others:
        with server_lock(instance):
            stop_locked(instance, timeout)
    return 0


def stop_locked(name, timeout=30, quiet=False):
    if status(name) != "running":
        if not quiet:  # (QUIET: other instances of it are stopped instead)
            print(f"sandbox-ai mcp: MCP server {name} is not running", file=sys.stderr)
        return 0
    pid = load_state(name)["pid"]
    LOG.info("mcp", f"{name}: stopping its supervisor (PID {pid})")
    with contextlib.suppress(ProcessLookupError):  # it ended right after the check: stopped all the same
        os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + timeout
    while status(name) == "running" and time.monotonic() < deadline:
        time.sleep(0.2)
    if status(name) == "running":
        LOG.warning("mcp", f"{name}: its supervisor (PID {pid}) did not end within {timeout} s of SIGTERM: killed")
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
        time.sleep(0.5)
        state = load_state(name)
        if state.get("backend") == "podman":
            engine = SimpleNamespace(podman_url=state.get("podman_url"))
            try:
                # Without its supervisor the pod would keep running the server; only our labelled one goes.
                launcher().remove_stale_pod(engine, pod_name(name), launcher().mcp_socket_dir(name).resolve())
            except (ValueError, subprocess.CalledProcessError) as exc:
                LOG.warning("mcp", f"{name}: its pod could not be removed", exc)
                print(f"agent-sandbox: {exc}", file=sys.stderr)
    (launcher().mcp_socket_dir(name) / "server.sock").unlink(missing_ok=True)
    (state_dir(name) / egress_module().RELEASED_FILE).unlink(missing_ok=True)  # (released until it stops)
    egress_module().session_module().forget_decisions(state_dir(name))  # (answered for its run, started on its own)
    egress_module().sweep_instance(name, state_dir(name))  # (questions of a guard that was killed: closed)
    (state_dir(name) / IN_USE_FILE).unlink(missing_ok=True)  # (the note of who reused it goes with it)
    print(f"sandbox-ai mcp: MCP server {name} stopped", file=sys.stderr)
    return 0


# --- a target released while a server runs (sandbox-ai mcp allow; docs/design/mcp-targets.md) --------------------
#
# Each connection's watch (mcp_egress.Watch) reads the instance's egress-released.json every second and opens what is
# new in that connection's rules (their chain "released", after the metadata services' refusal); a new connection
# opens it before the server runs. It lasts until the instance stops (stop_locked, and its next start, remove it);
# --keep writes it into the definition too (mcp set), for every later start. Refused where a start the server serves
# runs in a security mode that refuses opening by options (high, paranoid: modes.runtime_refusal of its run record).

RELEASE_OPTIONS = {"allow_tcp": "--allow-tcp", "allow_private": "--allow-private", "allow_hosts": "--allow-host"}
# The start option each stands for in a run's mode record ("refuses"): what the mode keeps closed for the agent stays
# closed for the servers it reaches.
RELEASE_MODE_OPTIONS = {"allow_tcp": "--allow-tcp", "allow_private": "--allow-net", "allow_hosts": "--allow-host"}


def released_of(instance):
    """What was released for the running INSTANCE (its egress-released.json), {} when nothing."""
    return egress_module().read_released(state_dir(instance) / egress_module().RELEASED_FILE)


def serving_runs(name, runs=None):
    """{run: record} of the running agent starts that reach server NAME (or an instance of it): their run records
    (net.running) - "mcp_servers", "mcp_instances", "mode". Without RUNS, the runs whose launcher was killed while their
    pod still runs (orphaned) count too: their agents reach their servers all the same."""
    if runs is None:
        orphans = {}
        runs = {**net_module().running(orphans)}
        for run, record in orphans.items():
            runs.setdefault(run, record)
    found = {}
    for run, record in runs.items():
        if not isinstance(record, dict) or record.get("kind") == "mcp" or str(run).startswith("mcp-"):
            continue
        servers = [server for server in record.get("mcp_servers") or [] if isinstance(server, str)]
        chosen = record.get("mcp_instances") if isinstance(record.get("mcp_instances"), dict) else {}
        if name in servers or any(isinstance(value, str) and server_of(value) == name for value in chosen.values()):
            found[run] = record
    return found


def release_refusal(name, wanted, runs=None):
    """Why releasing WANTED ({key: [values]}) for server NAME while it runs is refused, or None: a start it serves runs
    in a security mode that refuses the option it stands for (high, paranoid)."""
    options = [RELEASE_MODE_OPTIONS[key] for key in RELEASE_OPTIONS if wanted.get(key)]
    for run, record in sorted(serving_runs(name, runs).items()):
        refused = launcher().MODES.runtime_refusal(record.get("mode"), options, record.get("run", run))
        if refused:
            mode = (record.get("mode") or {}).get("name", "?") if isinstance(record.get("mode"), dict) else "?"
            return (f"MCP server {name} serves {shown_text(str(record.get('run', run)))}, which runs in the "
                    f"security mode {mode}: nothing is opened there while it runs, for the agent or its servers. "
                    f"What holds: the server reaches what its definition released at its start ({refused})")
    return None


def allow_running(name, wanted, keep=False, out=print, runs=None):
    """sandbox-ai mcp allow NAME: WANTED ({"allow_tcp": [IP:PORT], "allow_private": [CIDR], "allow_hosts": [NAME:PORT]})
    opened for the running instances of server NAME now (their connections and the next ones), until each stops;
    KEEP also keeps it in its definition (mcp set) for every later start. {"server", "released": {...}, "instances",
    "kept", "message"}. ValueError for what cannot be released: a server that is no image server with network, a
    value that is not valid (every address), a start it serves in the modes high and paranoid. A cloud's metadata
    service you name, or a network that holds one, is released with a warning (metadata_said)."""
    wanted = {key: list(dict.fromkeys(str(value) for value in wanted.get(key) or [])) for key in RELEASE_OPTIONS}
    if not any(wanted.values()):
        raise ValueError("give what to release: --allow-tcp IP:PORT, --allow-private CIDR or --allow-host NAME:PORT")
    servers = definitions()
    if name not in servers:
        raise ValueError(f"no MCP server {name}; sandbox-ai mcp list shows them")
    definition = servers[name]
    kind = server_kind(definition)
    if kind == "command":
        # (its own sandbox's net allow does it, with what was given - dead-end r9 s5a: it named that line to type;
        # a NAME:PORT other than 443 has no net allow of its own)
        words = [word for value in wanted["allow_tcp"] for word in ("--allow-tcp", value)] + \
            [word for value in wanted["allow_private"] for word in ("--allow-net", value)] + \
            [word for value in wanted["allow_hosts"] for word in ("--allow-host", value.rsplit(":", 1)[0])]
        if any(not value.endswith(":443") for value in wanted["allow_hosts"]):
            raise ValueError(f"MCP server {name} runs a command in a sandbox of its own (the run mcp-{name}), whose "
                             "names are reached on TCP 443 only: give another port as its address (--allow-tcp "
                             "IP:PORT)")
        shown = ", ".join(v for vs in wanted.values() for v in vs)
        if keep:
            # (its own start options in your mcp.json, for every start of its sandbox - dead-end round R30: it named
            # a net allow line to type, which keeps nothing)
            own = read_config()[1].get(name)
            if not isinstance(own, dict):
                raise ValueError(f"MCP server {name} is not in {config_file()}: only a server of yours keeps what you "
                                 "release (--keep)")
            options, given = list(own.get("options", [])), launcher().canonical_options(words)
            options += [word for pair in zip(given[::2], given[1::2]) if not any(
                options[i:i + 2] == list(pair) for i in range(len(options))) for word in pair]
            write_definition(name, validated({name: {**own, "options": options}}, config_file())[name])
        status, said = launcher().FIXES.run_one(["sandbox-ai", "net", "allow", f"mcp-{name}", *words])
        if status != 0 and not keep:
            raise ValueError(f"MCP server {name}: its sandbox mcp-{name} did not open it"
                             + (f": {said[-1]}" if said else f" (exit status {status})"))
        message = (f"MCP server {name} reaches {shown} now (its sandbox mcp-{name}), until it stops"
                   if status == 0 else f"MCP server {name} reaches {shown} from its next start")
        if keep:
            message += "; kept in its options for every start"
        out(message)
        return {"server": name, "released": {key: values for key, values in wanted.items() if values},
                "instances": [f"mcp-{name}"] if status == 0 else [], "kept": bool(keep), "message": message}
    if definition.get("endpoint"):
        raise ValueError(endpoint_refusal(name, definition, "sandbox-ai mcp allow"))
    if kind != "image":
        raise ValueError(f"MCP server {name} has no network of its own to open (a helper)")
    if network_value(definition.get("network", "none")) == "none":  # (a link of its start is no network either)
        return offline_released(name, wanted, out, runs)
    for key, values in wanted.items():
        for value in values:
            # (a metadata service you name, or a network of it: released, with a warning - metadata_said below)
            checked_allowed(key, [value], RELEASE_OPTIONS[key])
    refused = release_refusal(name, wanted, runs)
    if refused:
        raise ValueError(refused)
    if not keep and not instances(name) and launcher().FIXES.choice_asked(
            f"MCP server {name} does not run: keep {', '.join(v for vs in wanted.values() for v in vs)} in its "
            "definition for every start"):
        keep = True  # (what --keep does, asked - No first: it widens every later start; dead-end r9 s5a)
    if keep:
        # Checked first, as mcp set checks it (an --allow-host needs --network targets): nothing is released otherwise.
        old_definition = read_config()[1].get(name)
        if not isinstance(old_definition, dict):
            raise ValueError(f"MCP server {name} is not in {config_file()}: only a server of yours keeps what you "
                             "release (--keep)")
        changes = {key: list(dict.fromkeys([*old_definition.get(key, []), *values]))
                   for key, values in wanted.items() if values}
        set_definition(name, changes)
    running = instances(name)
    if not running and not keep:
        raise ValueError(f"MCP server {name} does not run: what you release while it runs lasts until it stops. For "
                         f"every start: sandbox-ai mcp allow {name} ... --keep (or sandbox-ai mcp set {name})")
    for instance in running:
        path = state_dir(instance) / egress_module().RELEASED_FILE
        have = released_of(instance)
        merged = {key: list(dict.fromkeys([*have.get(key, []), *wanted[key]])) for key in RELEASE_OPTIONS}
        write_private(path, {key: values for key, values in merged.items() if values})
    shown = ", ".join(value for values in wanted.values() for value in values)
    for line in metadata_said({"allow_tcp": wanted["allow_tcp"],  # (what it hands the server: said first)
                               "allow_private": wanted["allow_private"]}):
        out(f"sandbox-ai mcp: {line}")
    result = {"server": name, "released": {key: values for key, values in wanted.items() if values},
              "instances": running, "kept": bool(keep)}
    text = (f"MCP server {name} reaches {shown} now ({', '.join(running)}: its connections and the next ones, within a "
            "second), until it stops" if running else f"MCP server {name} does not run")
    if keep:
        set_server(name, {key: list(dict.fromkeys([*(read_config()[1].get(name) or {}).get(key, []), *values]))
                          for key, values in wanted.items() if values}, out=lambda line: None)
        text += (f"; kept in its definition for every later start (a start from now on gets an instance with it: "
                 f"sandbox-ai mcp show {name})")
    LOG.info("mcp", f"{name}: released while it runs: {shown}" + (" (kept)" if keep else ""))
    result["message"] = text
    out(text)
    return result


def offline_released(name, wanted, out=print, runs=None):
    """`mcp allow NAME ...` of an image server that is offline (no network at all: nothing to open while it runs):
    on a terminal asked once - No first, it widens every later start - and done right here: the network targets with
    WANTED kept in its definition (mcp set), its running instances restarted with it after a second question. No
    terminal (--json: the app, the web page): the refusal with those commands as its fix, which they run in a terminal
    of the host and then release it again (dead-end round R30: "sandbox-ai mcp set NAME --network targets ..." to
    type). allow_running's result."""
    for key, values in wanted.items():
        for value in values:
            checked_allowed(key, [value], RELEASE_OPTIONS[key])
    refused = release_refusal(name, wanted, runs)
    if refused:
        raise ValueError(refused)
    shown = ", ".join(value for values in wanted.values() for value in values)
    said = f"MCP server {name} is offline (no network at all): nothing can be opened while it runs"
    if not isinstance(read_config()[1].get(name), dict):
        raise ValueError(f"{said}, and it is not in {config_file()}: only a server of yours takes a network")
    old = read_config()[1][name]
    # (what it keeps of these already, and what is released now: mcp set replaces each list)
    changes = {"network": "targets", **{key: list(dict.fromkeys([*old.get(key, []), *values]))
                                        for key, values in wanted.items() if values}}
    words = [word for key, flag in (("allow_tcp", "--allow-tcp"), ("allow_private", "--allow-private"),
                                    ("allow_hosts", "--allow-host")) for value in changes.get(key, [])
             for word in (flag, value)]
    command = ["sandbox-ai", "mcp", "set", name, "--network", "targets", *words]
    running = instances(name)
    F = launcher().FIXES
    if not F.choice_asked(f"{said}: give it the network targets with {shown}, kept for every start"):
        commands = [command, *([["sandbox-ai", "mcp", "restart", name]] if running else [])]
        raise ValueError(F.refusal(said, [F.fix("mcp-network", name, said, f"give it the network targets with {shown}",
                                                commands, duration="seconds", network=True,
                                                security=f"{name} reaches {shown} at every start")],
                                   flag=None, again="release it again"))
    set_server(name, changes, out=lambda line: None)
    text = f"MCP server {name} reaches {shown} from its next start (network targets, kept in its definition)"
    restarted = []
    if running and F.next_offered(f"restart {', '.join(running)} with it", ["sandbox-ai", "mcp", "restart", name]) == 0:
        restarted = running
        text = f"MCP server {name} reaches {shown} now ({', '.join(running)} restarted with the network targets)"
    LOG.info("mcp", f"{name}: offline before, network targets with {shown} (kept)")
    out(text)
    return {"server": name, "released": {key: values for key, values in wanted.items() if values},
            "instances": restarted, "kept": True, "message": text}


def refused_records(name, limit=50):
    """The newest LIMIT refused connections of server NAME and its instances (their egress-refused.jsonl), oldest
    first: [{"time", "server", "address", "protocol", "port", "why", "release"}]."""
    found = [record for instance in instances(name, include_stopped=True) for record in refused_of(instance, limit)]
    return sorted(found, key=lambda record: str(record.get("time", "")))[-limit:]


def refused_of(instance, limit=50):
    """The newest LIMIT refused connections of INSTANCE alone (its egress-refused.jsonl), oldest first."""
    path = state_dir(instance) / egress_module().REFUSED_LOG
    try:
        with open(path, "rb") as stream:
            stream.seek(max(0, stream.seek(0, os.SEEK_END) - (1 << 20)))
            lines = stream.read().decode("utf-8", "replace").splitlines()[-limit:]
    except OSError:
        return []
    found = []
    for line in lines:
        with contextlib.suppress(ValueError, RecursionError):
            record = json.loads(line)
            if isinstance(record, dict) and isinstance(record.get("address"), str):
                found.append(record)
    return found


def lent_instances(run):
    """The running instances that borrow the tunnel of the run RUN (their state's "lent_by")."""
    root = state_dir("x").parent
    try:
        names = sorted(path.name for path in root.iterdir() if path.is_dir() and not path.is_symlink())
    except OSError:
        return []
    return [name for name in names if re.fullmatch(INSTANCE_PATTERN, name) and load_state(name).get("lent_by") == run
            and status(name) == "running"]


def stop_lent(run, timeout=30):
    """When the run RUN ends (agent_sandbox, before its tunnel goes): every server that borrows its tunnel is stopped -
    it served that run alone, and without the tunnel it would reach nothing (its kill switch holds). Returns their
    names; one that cannot be stopped is said and logged, the others are stopped all the same."""
    stopped = []
    for name in lent_instances(run):
        try:
            with server_lock(name):
                stop_locked(name, timeout, quiet=True)
            stopped.append(name)
        except (OSError, ValueError) as exc:
            LOG.warning("mcp", f"{name}: borrowed the tunnel of the run {run}, which ends; it could not be stopped", exc)
            print(f"agent-sandbox: MCP server {name} could not be stopped ({exc}); it reaches nothing without the "
                  f"tunnel of {run} (sandbox-ai mcp stop {name})", file=sys.stderr)
    return stopped


# --- servers nothing uses any more (a run's end, sandbox-ai gc, sandbox-ai list) ----------------------------------
#
# A server started FOR a start (its mcp.json's "started_for": --mcp, a helper, a team's board, mcp attach, a link or a
# lent tunnel) serves the starts that reach it; when the last of them ends, nothing needs it and it is ended
# (stop_unused: at a run's end, by sandbox-ai gc and its daily pass). Who uses it is read from the registry of the
# runs that live (net.running, with those whose launcher is gone but whose pod runs: they reach it all the same),
# never from a counter that can drift. What a person started on its own (sandbox-ai mcp start NAME: no
# "started_for") is theirs and stays until `mcp stop`, as does one started for a kept start that is not running
# (mcp start NAME --for START, mcp attach: it waits for that start's next start).

UNUSED_GRACE = 600  # seconds: a server started or reused this recently may belong to a start that is still preparing
CLOCK_BACK = 86400  # seconds: a time this far ahead is a clock that was wrong, not a start that began a moment ago
IN_USE_FILE = "in-use.json"  # {"uses": [{"run", "time"}], "run", "time" (the last)}: the runs that reused it lately


def recently(then, now=None):
    """Whether the wall-clock time THEN (seconds since the epoch) is within UNUSED_GRACE seconds before NOW - or ahead of
    it, up to CLOCK_BACK: a clock set back is taken as "a moment ago", never as long ago (nothing is ended on it)."""
    delta = (time.time() if now is None else now) - then
    return -CLOCK_BACK <= delta < UNUSED_GRACE


def read_uses(instance):
    """[(run, time)] of the notes in INSTANCE's in-use.json (note_use); [] when there is none or it is damaged."""
    try:
        data = json.loads((state_dir(instance) / IN_USE_FILE).read_text())
        entries = data["uses"] if isinstance(data.get("uses"), list) else [data]  # (the one note of 0.2.73 itself)
        return [(item["run"], float(item["time"])) for item in entries
                if isinstance(item, dict) and isinstance(item.get("run"), str)]
    except (OSError, ValueError, KeyError, TypeError, RecursionError, AttributeError):
        return []


def note_use(instance, run):
    """Note that the start RUN reuses the running INSTANCE now (a start registers its run only after its servers are
    up: until then nothing says it needs them, so another run's end or gc leaves a server used this recently alone).
    Every run that reused it lately stays noted (one that ends must not wipe the note of another that prepares).
    Called under the server's lock. Never an error of the start."""
    if not isinstance(run, str) or not run:
        return
    with contextlib.suppress(OSError, ValueError):
        now = time.time()
        uses = [(other, when) for other, when in read_uses(instance) if other != run and recently(when, now)]
        uses.append((run, now))
        write_private(state_dir(instance) / IN_USE_FILE,
                      {"uses": [{"run": other, "time": when} for other, when in uses], "run": run, "time": now})


def note_use_of(a, instance):
    """note_use for the start A: its run (a.run_id), else the run it was started for (a.started_for: mcp attach --live
    to a run that registered long ago names its server in run.json only once the relay is open)."""
    note_use(instance, getattr(a, "run_id", None) or (started_for(a) or {}).get("run"))


def used_recently(instance, ending=None, now=None):
    """Whether a run other than ENDING reused INSTANCE within UNUSED_GRACE seconds (note_use)."""
    return any(run != ending and recently(when, now) for run, when in read_uses(instance))


def claim_server(instance):
    """`mcp start NAME` on a server that runs already, started for a start: it is the person's now (no "started_for":
    started on its own), and stays when that start ends. Nothing is made for a server that has no state."""
    if not load_state(instance).get("started_for"):
        return
    with server_lock(instance):
        state = load_state(instance)
        if state.get("started_for"):
            state["started_for"] = None
            save_state(instance, state)


def started_epoch(state):
    """The time INSTANCE's state says it was started, in seconds since the epoch, or None."""
    try:
        import calendar  # (here: list and mcp list load no calendar module)
        return calendar.timegm(time.strptime(str(state.get("started")), "%Y-%m-%dT%H:%M:%SZ"))
    except (ValueError, TypeError, OverflowError):
        return None


def live_registry():
    """{run: record} of the runs that live: registered as running, or orphaned (their launcher is gone, their pod
    runs on: their agents reach their servers all the same), or not to be judged now (their launcher is gone and Podman
    does not say whether their pod runs; their run.json is being written): those use everything (instance_users)."""
    orphans, unjudged = {}, {}
    runs = dict(net_module().running(orphans, unjudged))
    for found in (orphans, unjudged):  # (unjudged: Podman did not answer, or run.json is being written: it may use all)
        for run, record in found.items():
            runs.setdefault(run, record)
    return runs


def instance_users(instance, runs, ending=None):
    """The ids of the live runs RUNS ({run: record}, live_registry) that reach INSTANCE of its server, not the run
    ENDING (it is going: its record may still be there)."""
    name = server_of(instance)
    found = []
    for run, record in runs.items():  # (a run that cannot say what it reaches reaches everything: never nothing)
        if not isinstance(record, dict) or record.get("kind") == "mcp" or str(run).startswith("mcp-") or \
                ending is not None and ending in (run, record.get("run")):
            continue
        if record.get("unknown") or record.get("unreadable") or not isinstance(record.get("mcp_servers"), list):
            found.append(run)  # (not judged now, being written, or of a sandbox-ai that did not record its servers)
    for run, record in serving_runs(name, runs).items():
        if ending is not None and ending in (run, record.get("run")):
            continue
        chosen = record.get("mcp_instances") if isinstance(record.get("mcp_instances"), dict) else {}
        if chosen.get(name, name) == instance and run not in found:
            found.append(run)
    return found


def start_exists(start):
    """Whether the kept start START (its id: its session directory) is still there; True when that cannot be told."""
    try:
        sessions = starts_module().module("sessions")
        return (sessions.session_dir(start) / "session.json").is_file()
    except Exception:  # noqa: BLE001 - not told: the server is left alone
        return True


def launcher_lives(given):
    """Whether the launcher GIVEN ({"pid", "pid_start"} of started_for: the one that started the server for its start)
    still runs - that very process (its start time: a reused PID is not it). Anything else: False."""
    if not isinstance(given, dict) or not isinstance(given.get("pid"), int) or isinstance(given.get("pid"), bool):
        return False
    start = given.get("pid_start")
    if not isinstance(start, int) or isinstance(start, bool):
        return False  # (no start time: a reused PID could pass for it - the grace alone holds then)
    try:
        return bool(net_module().alive(given["pid"], start))
    except Exception:  # noqa: BLE001 - not told: the grace alone holds
        return False


def unused_reason(instance, runs, ending=None, now=None):
    """Why the running INSTANCE serves nobody any more, in words - or None: a live run reaches it (RUNS: live_registry,
    without the run ENDING), it was started on its own (a person's: mcp stop ends it), it was started for a start that
    waits for its next start, or it was started or reused so recently that its start may be preparing still."""
    state = load_state(instance)
    if instance_users(instance, runs, ending):
        return None
    owner = state.get("started_for") if isinstance(state.get("started_for"), dict) else {}
    runs_named = [value for value in (state.get("linked_run"), state.get("lent_by"), owner.get("run"))
                  if isinstance(value, str) and value]
    start = owner.get("start") if isinstance(owner.get("start"), str) and owner.get("start") else None
    if not runs_named and start is None:
        return None  # (no owner: started on its own, or before 0.1.78)
    if any(run in runs and run != ending for run in runs_named):
        return None  # (the run it was started for lives: it may still be getting ready to reach it)
    if owner.get("run") != ending and launcher_lives(owner.get("launcher")):
        return None  # (the launcher that started it still prepares its start: its run is not registered yet)
    if used_recently(instance, ending, now):
        return None
    began = started_epoch(state)
    if owner.get("run") != ending and began is not None and recently(began, now):
        return None
    if runs_named:
        return f"the run {shown_text(runs_named[0])} it was started for has ended and no start uses it"
    if not start_exists(start):
        return "the start it was started for was deleted and no start uses it"
    return None  # (kept for a start that does not run: its next start reaches it)


def running_instances():
    """The names of the instances of every server with a state here whose supervisor runs."""
    root = state_dir("x").parent
    try:
        names = sorted(path.name for path in root.iterdir() if path.is_dir() and not path.is_symlink())
    except OSError:
        return []
    return [name for name in names if re.fullmatch(INSTANCE_PATTERN, name) and status(name) == "running"]


def unused_instances(ending=None, reached=(), runs=None):
    """[{"instance", "why"}] of the running instances nobody uses any more: with ENDING (a run that ends), those it
    reached (REACHED: their names) or was the owner of (started for it, linked to its service, borrowing its tunnel);
    without, every one."""
    running = running_instances()
    if not running:
        return []  # (most hosts: nothing to look at, and no registry of runs to read)
    runs = live_registry() if runs is None else runs
    found = []
    for instance in running:
        if ending is not None:
            state = load_state(instance)
            owner = state.get("started_for") if isinstance(state.get("started_for"), dict) else {}
            if instance not in reached and ending not in (state.get("linked_run"), state.get("lent_by"),
                                                           owner.get("run")):
                continue
        why = unused_reason(instance, runs, ending)
        if why:
            found.append({"instance": instance, "why": why})
    return found


def stop_unused(ending=None, reached=(), dry_run=False, timeout=30, runs=None, out=None):
    """End the servers nobody uses any more (unused_instances): at the end of the run ENDING those it reached or
    started, else (sandbox-ai gc) all. DRY_RUN: only list them. Each is checked again under its lock, so a start that
    reaches it meanwhile keeps it; one that cannot be stopped is said and left, the others are stopped all the same.
    Returns [{"instance", "why", "stopped"}]. OUT: where what is said goes (default standard error)."""
    say = out or (lambda line: print(line, file=sys.stderr))
    done = []
    for item in unused_instances(ending, reached, runs):
        instance = item["instance"]
        if dry_run:
            done.append({**item, "stopped": False})
            continue
        try:
            with server_lock(instance):
                if unused_reason(instance, live_registry() if runs is None else runs, ending) is None:
                    continue  # (a start reached it meanwhile)
                LOG.info("mcp", f"{instance}: {item['why']}: it is stopped")
                stop_locked(instance, timeout, quiet=True)
            done.append({**item, "stopped": True})
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            LOG.warning("mcp", f"{instance}: nothing uses it any more; it could not be stopped", exc)
            say(f"agent-sandbox: MCP server {instance} serves nobody any more but could not be stopped ({exc}); "
                f"sandbox-ai mcp stop {instance}")
            done.append({**item, "stopped": False})
    return done


# --- an MCP server for a named start (mcp start NAME --for START, mcp attach NAME START) ---------------------

# Why a running sandbox reaches a new MCP server only after a restart unless it is attached with --live: its agent
# (claude, codex or opencode) reads its MCP servers when it starts (--mcp-config, -c mcp_servers, opencode.json).
LIVE = ("a running sandbox cannot take a new MCP server while it runs unless it is attached with --live: its agent "
        "(claude, codex or opencode) reads its MCP servers when it starts (--mcp-config, -c mcp_servers, "
        "opencode.json); --live opens the server's relay in the running sandbox now (Codex sees it after sandbox-ai "
        "kits restart-agent START, inside its sandbox; OpenCode only after a new start)")

_starts = None


def starts_module():
    global _starts
    if _starts is None:
        spec = importlib.util.spec_from_file_location("starts_for_mcp", HERE / "starts.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _starts is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _starts = loaded
    return _starts


def start_arguments(data, extra=(), run=None):
    """The launcher's arguments of a kept start (its session.json DATA) with EXTRA options, prepared as its next
    start prepares them (preset, project file, security mode) and checked as it checks them: a ValueError names
    what the administrator's policy or the start's security mode refuses (the same words as at a start).

    RUN: the run (run.json, with "directory") of the running sandbox these arguments act on - agents add, a helper,
    mcp attach --live, browser start, kits attach, mcp change, a bridge's side: its project file is the one its START
    read (started_project), never the file as it is now, which its agent can write (/work/.sandbox-ai.json). A file
    that changed since is said in a.project_changed (and recorded as a safeguard of the run), never obeyed. Without
    RUN: a new start's arguments - the file as it is now, trusted or refused (a restart, the next start)."""
    l = launcher()
    sessions = starts_module().module("sessions")
    with sessions.in_directory(data["cwd"]):
        argv, _ = l.load_presets_module().apply(l.canonical_options([data["agent"], *sessions.run_options(data), *extra]),
                                                canonical=l.canonical_options, with_mode=True,
                                                credential=l.copies_credential, private=l.private_source)
        argv = l.canonical_options(argv)
        try:
            a = l.parse_args(argv)
        except SystemExit:
            raise ValueError("the start's saved options no longer parse; start it anew") from None
        if run is not None:
            config_path, document = started_project(a, run, data)
            changed = project_change(a, run, data, config_path)
        else:
            config_path, document = l.load_project_config(a)
            changed = None
        merged = l.merge_config(argv, a, document) if document else argv
        if document:
            a = l.parse_args(merged)
        user_defaults, policy = l.load_user_defaults(a), l.load_policy()
        a = l.MODES.apply(l.launcher_namespace(), merged, a, document, config_path, user_defaults, policy)
        a.project_config, a.project_document = (str(config_path) if config_path else None), document
        a.project_changed = changed
        l.check_policy(a, policy)
        l.MODES.check(l.launcher_namespace(), a, policy)
        a.mcp_workspace = start_workspace(a)  # (its first workspace as its own folder resolves it: start_folders)
    return a


def run_arguments(record):
    """The launcher's arguments of the running sandbox RECORD (run.json, with "directory") from its own record alone:
    the options it started with (start_options: its command line with its project file's options, a value of --env
    left out) and the project file as its start read it (started_project) - for a run whose kept start cannot be read
    where this runs (a bridge's half on another host). ValueError when its run kept neither (an older sandbox-ai):
    nothing is made up for it."""
    l = launcher()
    options, agent = record.get("start_options"), record.get("agent")
    if not isinstance(options, list) or not all(isinstance(word, str) for word in options) or \
            agent not in l.AGENT_PROGRAMS or not isinstance(record.get("project_file"), dict):
        raise ValueError(f"{run_shown(record)}: its run keeps no record of the options it started with (an older "
                         "sandbox-ai)")
    try:
        a = l.parse_args(l.canonical_options([agent, *options]))
    except SystemExit:
        raise ValueError(f"{run_shown(record)}: the options it started with do not parse here") from None
    # (its project file's options are among them already: only the file's other keys - rules, servers, mode)
    config_path, document = started_project(a, record)
    user_defaults, policy = l.load_user_defaults(a), l.load_policy()
    argv = [agent, *options]
    a = l.MODES.apply(l.launcher_namespace(), argv, a, document, config_path, user_defaults, policy)
    a.project_config, a.project_document = (str(config_path) if config_path else None), document
    a.project_changed = None
    l.check_policy(a, policy)
    return a


def run_shown(record, data=None):
    return shown_text(record.get("name") or (data or {}).get("name") or record.get("run") or "the run")


def started_project(a, record, data=None):
    """(path, document) of the project file the running sandbox RECORD (its run.json) started with: its start's
    record of it (agent_sandbox.project_record, in the run's folder, which no sandbox reaches), checked as a start
    checks it - never the file as it is now. A run of an older sandbox-ai kept no such record: one whose rulesets'
    record says it read no project file gets none, as does one whose file is not in your trusted list (a start reads
    only a trusted file, and nothing in a sandbox can take one out of that list: its start read none - or you took
    it out since, your word); else the strictest reading there is - the file now, only while it is exactly what you
    trusted - and a ValueError with the ways out otherwise (never "no project file" for a file you trust)."""
    import hashlib
    l = launcher()
    shown = run_shown(record, data)
    if a.no_config:
        return None, None  # (its options say so, as at its start)
    summary = record.get("project_file")
    if isinstance(summary, dict) and isinstance(record.get("directory"), str):
        try:
            kept = l.read_project_record(Path(record["directory"]) / l.PROJECT_RECORD)
        except ValueError as exc:
            raise restart_needed(f"{shown}: {exc}; nothing was changed - {shown} runs on; restart it to add this: "
                                 f"sandbox-ai resume {shown} --restart") from None  # (offered: code restart - r9 s5a)
        if kept is not None and kept["path"] == summary.get("path") and kept["path"] is None:
            return None, None
        if kept is not None and kept["path"] == summary.get("path") and kept["text"] is not None:
            path = Path(kept["path"])
            a.project_text, a.project_sha256 = kept["text"], kept["sha256"]
            return path, l.checked_project_document(a, path, kept["text"].encode())
        # (named in run.json, not there or its bytes not known): read as for a run of an older sandbox-ai
    sources = record.get("rules_sources")
    if not isinstance(summary, dict) and isinstance(sources, dict) and "project_config" in sources \
            and sources["project_config"] is None:
        a.project_text = a.project_sha256 = None
        return None, None  # (an older sandbox-ai's run whose start read no project file: its rulesets say so)
    path, now = l.project_file_path(a), None
    trusted = l.trusted_configs(note=lambda text: None)
    if str(path) not in trusted:
        a.project_text = a.project_sha256 = None
        return None, None  # (never trusted: its start did not read it)
    with contextlib.suppress(OSError, ValueError):
        if path.exists() or path.is_symlink():
            now = hashlib.sha256(l.read_config_bytes(path)).hexdigest()
    if now is not None and trusted.get(str(path)) != now:
        raise ValueError(
            f"{shown} was started by an older sandbox-ai, which kept no copy of the project file its start read, and "
            f"{l.printable(path)} is not what you trusted (changed since, or new - its agent may have written it): "
            f"nothing was changed, {shown} runs on. Review the file and trust it once it is right (sandbox-ai wizard "
            f"trust {shlex.quote(str(path))}), or put back the one you trusted")
    try:
        return l.load_project_config(a)
    except ValueError as exc:
        raise ValueError(f"{shown} was started by an older sandbox-ai, which kept no copy of the project file its "
                         f"start read; the file now cannot be used for it: {exc}") from None


def project_note(a, result, out=None):
    """A project file changed under the running sandbox (a.project_changed, started_project): into RESULT's "notes"
    (the app and the web show them), said with OUT. RESULT is returned."""
    text = getattr(a, "project_changed", None)
    if text:
        notes = result.setdefault("notes", [])
        if text not in notes:
            notes.append(text)
            if out is not None:
                out(f"  note: {text}")
    return result


PROJECT_CHANGED = "project-file-changed"  # in a run's folder: the change of its project file reported last


def project_change(a, record, data, recorded):
    """The words for a project file that changed since the running sandbox RECORD started (it appeared, changed or
    was removed) and is not what you trust now - recorded once as a safeguard of the run; None when it is as its
    start read it, or the change is one you trusted (net allow --keep, wizard trust): that one waits for its next
    start. RECORDED: the path its start read (None: none)."""
    import hashlib
    l = launcher()
    if a.no_config:
        return None
    path = Path(recorded) if recorded else l.project_file_path(a)
    try:
        now = hashlib.sha256(l.read_config_bytes(path)).hexdigest()
    except FileNotFoundError:
        now = None
    except (OSError, ValueError):
        now = "unreadable"  # (a link, a directory, too large: not what its start read)
    before = getattr(a, "project_sha256", None) if recorded else None
    if now == before or now not in (None, "unreadable") and \
            l.trusted_configs(note=lambda text: None).get(str(path)) == now:
        return None
    shown, shown_path = run_shown(record, data), l.printable(path)
    what = "appeared" if not recorded else "was removed" if now is None else "changed"
    text = (f"the project file {shown_path} of {shown} {what} while it runs (by its agent?): what was added now uses "
            f"the configuration {shown} started with; review the file before its next start")
    report_project_change(record, path, text, now)
    return text


def report_project_change(record, path, text, now):
    """TEXT as a safeguard of the run RECORD (safeguards.jsonl: the app, the web and sandbox-ai safeguards show it),
    once for each content NOW of the file; never fatal: what keeps it from being recorded is said in launcher.log."""
    try:
        report_change(record, path, text, now)
    except Exception as exc:  # noqa: BLE001 - never fatal: said where it can be read
        LOG.warning("mcp", f"{record.get('name') or record.get('run')}: the change of {shown_text(path)} was not "
                           "recorded as a safeguard", exc)


def report_change(record, path, text, now):
    """report_project_change's work; it raises."""
    directory = Path(record["directory"])
    marker = directory / PROJECT_CHANGED
    seen = None
    with contextlib.suppress(OSError):
        seen = launcher().read_config_bytes(marker, 256).decode().strip()
    if seen == str(now):
        return
    guards = starts_module().module("safeguards")
    files = guards.run_files(record)
    if files:
        quoted = shlex.quote(str(path))
        guards.append(files[0], [guards.record(
            "workspace-review", shown_text(path), text,
            f"look at it before the next start: an agent's change is never trusted along - trust it once it is "
            f"right (sandbox-ai wizard trust {quoted}), or remove it", run=record.get("run"), target=str(path))])
    fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(str(now))


def serving(found=None):
    """{server: [start names]}: the agent starts that reach each MCP server now (their run says so), or will at
    their next start (their saved options name it)."""
    found = starts_module().entries(True, prune=False) if found is None else found
    served = {}
    for entry in found:
        if entry.get("kind") == "mcp":
            continue
        for name in dict.fromkeys((entry.get("mcp") or []) + (entry.get("mcp_running") or [])):
            served.setdefault(name, []).append(entry["name"])
    return served


def attach(name, start, restart=False, start_server=False, vpn=None, ask=None, out=print, again=None, take_kept=None):
    """Connect the MCP server NAME to the agent start START (by name or id): kept in its options (--mcp NAME, for
    its later starts too), checked as its start checks it (policy, security mode, the server's definition). A
    stopped start reaches it from its next start; a running one only after a restart (LIVE says why), done now
    with RESTART (or when ASK(question) says yes), else named. START_SERVER (mcp start --for): the server is
    started now as that start starts it (its backend and rules). AGAIN: what the restart does with what the run released
    "for the run" (keep.again_at_resume: True, False, a list of ids; None: your again_at_resume - asked on a
    terminal, without one nothing is released again unasked: the caller asks first and says --again, --again-only or
    --no-again). TAKE_KEPT: whether that start takes in what you kept 'always' that it does not read (None: asked on a
    terminal; R2-7). {"server", "start", "state", "attached":
    "already" | "next start" | "restarted" | "after a restart", "server_started": bool, "message"}."""
    printable = shown_text
    starts = starts_module()
    entry = starts.find(start)
    shown = printable(entry["name"])
    if entry["kind"] == "mcp":
        raise ValueError(f"{shown} is an MCP server's sandbox: a server is attached to an agent's start")
    if entry["state"] == "damaged":
        raise ValueError(f"{shown} is damaged (see sandbox-ai list); repair or delete it first")
    if not entry.get("directory"):
        raise ValueError(f"{shown} is a run without a kept start, which keeps nothing to start again with, and {LIVE}; "
                         f"end it (sandbox-ai stop {shown}) and start anew with --mcp {name}")
    sessions = starts.module("sessions")
    key = entry["id"]
    data = sessions.load(key)
    running = entry["state"] in ("running", "paused")
    # Refused what its start would refuse. A running one: with the project file its start read (mcp start --for
    # starts the server for it as it runs; a restart checks its new start as a start: check_restart); a stopped one:
    # as its next start reads the file.
    record = net_module().running().get(entry.get("run") or "") if running else None
    a = start_arguments(data, ["--mcp", name], run=record)
    servers = definitions(a.project_document)
    if name not in servers:
        raise unknown_server(a, name, servers)
    if running and isinstance(entry.get("run"), str):
        a.run_id = entry["run"]  # (the run that lends its tunnel to the start's own servers while it runs)
    if getattr(a, "vpn", None):
        # A server that would leave outside the start's VPN (Tor: outside Tor), or one running already without it, is
        # refused now: not after a restart has stopped the start.
        check_running_vpn(instance_of(a, name), server_vpn(a, name, vpn))
    result = project_note(a, {"server": name, "start": entry["name"], "state": entry["state"], "server_started": False},
                          out)
    named = name in starts.mcp_names(data["options"])
    # A run of a version that did not record its servers (no "mcp_running"): its options are taken for it.
    if named and (not running or name in entry.get("mcp_running", [name])):
        result.update(attached="already", message=f"{shown} uses the MCP server {name} already")
        LOG.info("mcp", f"attach {name} to {entry['name']}: {result['attached']}")
        out(result["message"])
        return result
    if start_server and name in start_links(a):
        raise ValueError(f"MCP server {name} is linked to a service of {shown} (--mcp-service): it comes up with "
                         f"{shown}'s start, not on its own (mcp start --for)")
    if start_server:
        a.started_for = {"start": key, "run": entry.get("run")}
        # As the start starts it: behind its VPN where the server reaches the network (with Tor: Tor only); behind
        # its tunnel, borrowed, where the start lends it - only while it runs (else it comes up with its next start).
        if not running and lent_of(server_vpn(a, name, vpn))[0]:
            out(f"MCP server {name} borrows the tunnel of {shown}'s --vpn {a.vpn} (one key, one tunnel); it comes up "
                f"with {shown}'s next start")
        else:
            result["server_started"] = ensure_running(name, a, server_vpn(a, name, vpn)) == "started"
    if running and not restart and ask is not None:
        restart = ask(f"{shown} runs; {LIVE}. Restart it now with {name}? The agent continues its conversation.")
    if running and restart:
        # Its new start checked first (the server's image, folders, rules, room on the disks): one that would fail
        # leaves it running as it was - stopped first, a server that could not be added ended the session.
        # What you kept 'always' that its start does not read: said (--take-kept, --no-take-kept: the app, the web
        # interface ask first) or asked on a terminal, as resume --restart does (review 2026-12-21 R2-7).
        # (one a canary paused: asked first, with the canary named - never --fix's or --restart's yes)
        canary = sessions.canary_gate(key, "stop it and start it again")
        take_kept = sessions.kept_answer(key, sessions.load(key), take_kept, out=out)
        sessions.check_restart(key, mcp=[name], **({"take_kept": take_kept} if take_kept is not None else {}))
        why = f"to start it again with the MCP server {name}"
        out(f"{shown}: stopping it {why}")
        # (what it released for the run: kept with the session, offered again at the start below - as every restart
        # does it, resume --restart and agents swap too)
        starts.keep_module().remember_running(entry["name"])
        sessions.stop(key, by=f"sandbox-ai mcp attach {name} {entry['name']} --restart ({why})", canary=canary)
        try:
            with sessions.session_lock(key):
                sessions.resume_locked(key, mcp=[name], again=again, **({"canary": True} if canary else {}),
                                       **({"take_kept": take_kept} if take_kept is not None else {}))
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
            LOG.warning("mcp", f"attach {name} to {entry['name']}: stopped, and its new start failed", exc)
            raise sessions.restart_failed(key, why, exc) from None
        result.update(attached="restarted", state="running",
                      message=f"{shown} runs again with the MCP server {name}; the agent continues its conversation")
        LOG.info("mcp", f"attach {name} to {entry['name']}: {result['attached']}")
        out(result["message"])
        return result
    sessions.add_mcp(key, [name])
    if running:
        result.update(attached="after a restart",
                      message=f"{shown} reaches the MCP server {name} from its next start on, not now: {LIVE}. "
                              f"Restart it now (the agent continues its conversation): sandbox-ai mcp attach {name} "
                              f"{shown} --restart (or: sandbox-ai resume {shown} --restart), or attach it to the "
                              f"running sandbox: sandbox-ai mcp attach {name} {shown} --live")
    else:
        result.update(attached="next start", message=f"{shown} reaches the MCP server {name} from its next start on: "
                                                     f"sandbox-ai resume {shown}")
    LOG.info("mcp", f"attach {name} to {entry['name']}: {result['attached']}")
    out(result["message"])
    return result


# --- an MCP server for a running sandbox, while it runs (mcp attach|detach NAME START --live) ----------------------
#
# The host starts the server if it does not run (as the start would: ensure_running, with the start's own options,
# policy and security mode), opens the server's socket directory (O_PATH) and hands that descriptor to the run's
# supervisor over its control socket (op mcp-open): the supervisor opens a relay for it at /run/sandbox-mcp/NAME, as
# it does at a start for each --mcp server, with the run's broker (questions), taint and mcp-calls.jsonl, behind the
# same gateway (the server's own rules are in the server's relay, as at a start). No mount is made: the agent never
# reaches the server's directory. Then the run records it (run.json mcp_servers), the start keeps it (--mcp NAME, or
# --helper AGENT, for its later starts) and the agent's MCP configuration gets it where the agent reads one at run
# time (LIVE_AGENTS). `detach --live` closes the relay (the agent's connections to it end at once).

# What each agent makes of a server attached while it runs: where it is written for it, and what the human does.
LIVE_AGENTS = {
    "claude": {"config": "~/.claude.json (mcpServers, user scope)", "restart": "maybe",
               "attach": "Claude Code: the server is in the sandbox's ~/.claude.json (user scope). Open /mcp in Claude "
                         "and look for {name}; Claude Code reads its MCP servers when it starts, and whether a "
                         "running one takes up a server added since is not documented: if /mcp does not list it, "
                         "restart the agent: {restart}.",
               "detach": "Claude Code: its connection to {name} ends now and its calls fail; /mcp may still list it "
                         "until the agent restarts ({restart})."},
    "codex": {"config": None, "restart": "required",
              "attach": "Codex reads its MCP servers only when it starts (its -c mcp_servers options): restart the "
                        "agent to use {name}: {restart}. Until then the relay is open, but Codex does not know it.",
              "detach": "Codex: its connection to {name} ends now and its calls fail; it still names the server until "
                        "the agent restarts ({restart})."},
    "opencode": {"config": None, "restart": "required",
                 "attach": "OpenCode reads its MCP servers only when it starts (OPENCODE_CONFIG_CONTENT): restart the "
                           "agent to use {name}: {restart}. Until then the relay is open, but OpenCode does not know "
                           "it.",
                 "detach": "OpenCode: its connection to {name} ends now and its calls fail; it still names the server "
                           "until the agent restarts ({restart})."},
}
AGENT_TITLES = {"hermes": "Hermes", "dsh": "DeepSeek Harness", "qwen": "Qwen Code", "goose": "Goose",
                "openhands": "OpenHands", "nanobot": "nanobot", "letta": "Letta Code", "opencode2": "OpenCode 2",
                "pi": "Pi", "omp": "oh-my-pi", "vibe": "Mistral Vibe", "zcode": "ZCode"}


def live_agent(agent):
    """LIVE_AGENTS' entry of AGENT; for any other agent (each reads its MCP servers only when it starts) one that names
    it by its own name - they were all told they were Codex."""
    if agent in LIVE_AGENTS:
        return LIVE_AGENTS[agent]
    title = AGENT_TITLES.get(agent) or "The agent"
    return {"config": None, "restart": "required",
            "attach": f"{title} reads its MCP servers only when it starts: restart the agent to use {{name}}: "
                      f"{{restart}}. Until then the relay is open, but {title} does not know it.",
            "detach": f"{title}: its connection to {{name}} ends now and its calls fail; it still names the server "
                      "until the agent restarts ({restart})."}


LIVE_ARGS_FILE = "agent-live-mcp.args"  # the launcher's AGENT_LIVE_MCP_FILE, in the run's session folder
LIVE_ARGS_TARGET = f"/sandbox/session/{LIVE_ARGS_FILE}"  # the launcher's AGENT_LIVE_MCP_TARGET: what its script reads


def restart_in_place(record, agent):
    """Whether `sandbox-ai kits restart-agent` starts the agent of the run RECORD again inside its sandbox AND it then
    sees the servers attached live: its run can (a detached tmux session with the agent in it, its restart script in
    its session folder) and AGENT reads them there - Claude Code ~/.claude.json (agent_config), Codex the words its
    restart script takes (live_args; a script of an older sandbox-ai takes none). Any other agent has its MCP servers
    from its start only (OpenCode's OPENCODE_CONFIG_CONTENT, ...): only a new start (resume --restart) gives it one."""
    l = launcher()
    kits = record.get("kits_live")
    session = record.get("session_dir")
    if not (isinstance(kits, dict) and kits.get("restart")) or not isinstance(session, str):
        return False
    script = Path(session) / l.AGENT_RESTART_FILE
    try:
        text = script.read_text() if script.is_file() and not script.is_symlink() else ""
    except OSError:
        return False
    if not text:
        return False
    if agent == "claude":
        return bool(record.get("agent_home"))
    return agent in l.LIVE_MCP_ARG_AGENTS and LIVE_ARGS_TARGET in text


def restart_text(record, agent, start):
    """The restart that gives AGENT of START a server attached (or detached) live: inside its sandbox where it can
    (restart_in_place), else the new start that keeps its session - said as such, before anything is done."""
    if restart_in_place(record or {}, agent):
        return (f"sandbox-ai kits restart-agent {start} (inside its running sandbox: the sandbox, its network and "
                "MCP servers stay; the conversation continues)")
    title = "Claude Code" if agent == "claude" else "Codex" if agent == "codex" else "OpenCode" \
        if agent == "opencode" else AGENT_TITLES.get(agent) or "the agent"
    return (f"it cannot see it after a restart inside its sandbox ({title}: "
            + ("its MCP servers come with its start" if agent not in ("claude", *launcher().LIVE_MCP_ARG_AGENTS) else
               "its run cannot start it again there - started by an older sandbox-ai, as a task or without tmux")
            + f"), so: sandbox-ai resume {start} --restart (its sandbox is started again; its HOME and conversation "
              "are kept, the conversation continues)")


def write_live_args(session, words_of):
    """The session folder SESSION's LIVE_ARGS_FILE: the words of WORDS_OF ({server: [word]}), one per line, for the
    restart script; none: the file goes. Replaced in one step, never through a link (the sandbox reads the folder
    read-only; only the host writes it)."""
    path = Path(session) / LIVE_ARGS_FILE
    words = [word for name in sorted(words_of) for word in words_of[name]]
    if any(not isinstance(word, str) or re.search(r"[\n\r\0]", word) for word in words):
        raise ValueError("a word of the restart's command line has a line break: not written")
    if not words:
        with contextlib.suppress(FileNotFoundError):
            path.unlink()
        return
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644), "w") as stream:
        stream.write("".join(f"{word}\n" for word in words))
    os.replace(temporary, path)


def live_args(record, a, name, add=True):
    """Codex (the launcher's LIVE_MCP_ARG_AGENTS): the words that name the server NAME on its command line (as a start
    gives them: mcp_agent_args, its wait for one call included) added to (or taken out of) those its restart inside the
    sandbox takes (write_live_args); kept in the run's LIVE_STATE ("args"), whose end takes them out
    (forget_live_config). A description of what was done, or None (another agent, no session folder)."""
    l = launcher()
    agent = record.get("agent")
    session = record.get("session_dir")
    if agent not in l.LIVE_MCP_ARG_AGENTS or not isinstance(session, str):
        return None
    state = live_state(record)
    known = state.get("args") if isinstance(state.get("args"), dict) else {}
    words_of = {key: value for key, value in known.items() if key != name and isinstance(value, list)}
    if add:
        one = SimpleNamespace(agent=agent, mcp=[name], project_document=getattr(a, "project_document", None),
                              helper_definitions=getattr(a, "helper_definitions", None))
        words_of[name] = list(l.mcp_agent_args(one))
    elif name not in known:
        return None
    write_live_args(session, words_of)
    write_private(Path(record["directory"]) / LIVE_STATE, {**state, "args": words_of})
    return f"the command line of its restart inside the sandbox ({LIVE_ARGS_FILE})"


LIVE_STATE = "mcp-live.json"  # in the run's directory: what attach --live wrote into the agent's configuration
_net = None


def net_module():
    global _net
    if _net is None:
        spec = importlib.util.spec_from_file_location("net_for_mcp", HERE / "net.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _net is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _net = loaded
    return _net


class NotLive(ValueError):
    """live_target's refusal: REASON ("server", "paused", "not-running", "no-kept-start", "no-run", "starting" - its
    run not registered yet -, "too-old", "remote") and STATE (the start's, as sandbox-ai list says it) - what callers
    that add something else than an MCP server (sandbox-ai agents, team from-session) say in their own words."""

    def __init__(self, text, reason, state=None, start=None):
        super().__init__(text)
        self.reason, self.state = reason, state
        if reason == "paused" and start:  # (--json: the start to resume first - launcher.live_refusal)
            self.resume = start


def live_target(start):
    """(entry, record, data): the running agent start START (sandbox-ai list), its run (run.json, with "directory")
    and its kept start (session.json); NotLive (a ValueError) when it cannot take a server while it runs."""
    printable = shown_text
    starts = starts_module()
    # (paused: resumed here after a yes - audit r4, Q7; stopped: started again after one - r5, T8: --live asks for it)
    entry = starts.find_awake(start, "the attach", stopped=True)
    shown = printable(entry["name"])
    state = entry.get("state")
    if entry["kind"] == "mcp":
        raise NotLive(f"{shown} is an MCP server's sandbox: a server is attached to an agent's start", "server", state)
    if entry["state"] == "paused":  # (the human's pause or a canary's: fixes.paused_refusal)
        paused = launcher().FIXES.paused_refusal(entry.get("directory"), shown, "attach", entry["name"])
        refusal = NotLive(str(paused), "paused", state, entry["name"])
        refusal.code = paused.code
        if paused.code != "paused":
            refusal.canary = getattr(paused, "canary", "")
        raise refusal
    if entry["state"] != "running":
        raise NotLive(f"{shown} does not run ({entry['state']}): --live is for a running sandbox; without it the "
                      "server is attached for its next start", "not-running", state)
    if not entry.get("directory"):
        raise NotLive(f"{shown} is a run without a kept start, which keeps nothing to check the server against; "
                      f"end it (sandbox-ai stop {shown}) and start anew with --mcp NAME", "no-kept-start", state)
    # (a start "running" whose run is not registered yet is still starting: waited for - starts.registered_run)
    record, now = starts.registered_run(entry, waiting=starts.waiting_note(shown))
    if record is None and now.get("state") == "running":
        raise NotLive(starts.still_starting(shown), "starting", state)
    if record is None and now.get("state") in ("stopped", "ended"):
        raise NotLive(f"{shown} does not run ({now['state']}): it ended while it started", "not-running",
                      now["state"])
    if record is None:
        raise NotLive(f"{shown}: its run is not found (has it ended?)", "no-run", state)
    if not record.get("mcp_live") or record.get("kind") != "agent":
        raise NotLive(f"{shown} was started by a version of sandbox-ai that cannot take an MCP server while it "
                      f"runs: restart it with the server (sandbox-ai mcp attach NAME {shown} --restart)", "too-old",
                      state)
    if record.get("podman_url"):
        raise NotLive(f"{shown} runs on another machine (--podman-url): an MCP server's socket on this host does "
                      f"not reach it while it runs; restart it with the server (--restart)", "remote", state)
    return entry, record, starts.module("sessions").load(entry["id"])


def live_arguments(data, record, name=None, helper=None, extra=(), ssh_key=None):
    """(a, server name): the start's arguments with --mcp NAME (or --helper AGENT, with EXTRA: in a run with --llm
    its --llm-for and --yes; or --ssh-key KEY: the server of that SSH key), checked as its start checks them
    (start_arguments: the administrator's policy, the security mode, the project file), and against the security mode
    the run has (run.json) if that is another one now. EXTRA for a server: its --mcp-mount NAME:TARGET=HOST words
    (`mcp attach --live --mount`)."""
    l = launcher()
    if ssh_key:
        a = start_arguments(data, ["--ssh-key", ssh_key], run=record)
        l.add_helpers(a)
        name = a.ssh_key_servers.get(ssh_key) or ssh_keys_module().server_name(ssh_key)
        return a, name
    a = start_arguments(data, ["--helper", helper, *extra] if helper else ["--mcp", name, *extra], run=record)
    if helper and record.get("vpn_profile") and not getattr(a, "vpn", None):
        a.vpn = record["vpn_profile"]  # (what the helper's question says: the run's VPN, its --llm server's too)
    if helper:
        # The helper's name hashes the main workspace as the start resolved it: the same server as its start's.
        a.workspaces = [record.get("workspace") or a.workspaces[0], *a.workspaces[1:]]
        l.add_helpers(a)
        name = l.helper_name(helper, a.workspaces[0])
    if name in start_links(a):
        # Its link is to a service of one run, made when that run starts (its instance goes with it): not live.
        raise restart_needed(f"MCP server {name} is linked to a service of the start (--mcp-service): it comes up "
                             "with the start - restart it with the server (sandbox-ai mcp attach NAME START --restart)")
    mode = (record.get("mode") or {}).get("name") if isinstance(record.get("mode"), dict) else None
    if mode in l.MODES.NAMES and mode != a.mode:
        found = l.MODES.widening(l.launcher_namespace(), a, mode)
        if found:
            raise ValueError(f"{found[0][0]} widens the security mode {mode} of this run: {found[0][1]}")
    return a, name


@contextlib.contextmanager
def run_lock(record):
    fd = os.open(Path(record["directory"]) / "mcp.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def record_server(record, name, add=True, instance=None, helper=None, where=None, ssh_key=None):
    """NAME in (or out of) run.json's mcp_servers: sandbox-ai list, mcp list and the front ends show whom it serves;
    INSTANCE, where it is not NAME (the start's own limits), in its mcp_instances (the kill switch finds its sandbox).
    A server attached while it runs is in its mcp_added too ({"name", "helper": AGENT or None}): what `sandbox-ai keep`
    offers for the project file (--mcp NAME, --helper AGENT); the start's own servers are not."""
    path = Path(record["directory"]) / "run.json"
    current = starts_module().read_json(path) or {}
    before = [n for n in current.get("mcp_servers") or [] if isinstance(n, str)]
    servers = [n for n in before if n != name]
    added = [e for e in current.get("mcp_added") or [] if isinstance(e, dict) and isinstance(e.get("name"), str)
             and e["name"] != name]
    if add and name not in before:
        added.append({"name": name, "helper": helper if isinstance(helper, str) else None,
                      # where a helper's model runs (agents list): "local: NAME:MODEL" or "its provider: HOSTS"
                      **({"where": where} if isinstance(where, str) else {}),
                      # the SSH key whose server it is (ssh-keys attach): `sandbox-ai keep` offers --ssh-key KEY
                      **({"ssh_key": ssh_key} if isinstance(ssh_key, str) else {})})
    elif add:  # attached already (at its start, or live before): as it was recorded
        added = [e for e in current.get("mcp_added") or [] if isinstance(e, dict) and isinstance(e.get("name"), str)]
    instances_ = {key: value for key, value in (current.get("mcp_instances") or {}).items()
                  if isinstance(key, str) and isinstance(value, str) and key != name} \
        if isinstance(current.get("mcp_instances"), dict) else {}
    if add and instance and instance != name:
        instances_[name] = instance
    starts_module().rewrite_json(path, {"mcp_servers": servers + ([name] if add else []),
                                        **({"mcp_added": added} if added or "mcp_added" in current else {}),
                                        **({"mcp_instances": instances_} if instances_ or "mcp_instances" in current
                                           else {})})


def live_state(record):
    try:
        data = json.loads((Path(record["directory"]) / LIVE_STATE).read_text())
    except (OSError, ValueError, RecursionError):
        return {"claude": [], "created": False}
    return data if isinstance(data, dict) else {"claude": [], "created": False}


CLAUDE_LOCK_STALE = 10.0  # seconds: proper-lockfile's default; Claude refreshes its lock's mtime meanwhile
CLAUDE_LOCK_WAIT = 15.0  # seconds to wait for Claude to give the lock back


@contextlib.contextmanager
def claude_config_lock(home, wait=CLAUDE_LOCK_WAIT, stale=CLAUDE_LOCK_STALE, clock=time.monotonic, sleep=time.sleep):
    """Hold Claude Code's lock on HOME/.claude.json as Claude takes it (proper-lockfile: the directory
    .claude.json.lock made with mkdir, its mtime refreshed while held, stale once older than STALE seconds, then
    taken over). ValueError when it is not given back within WAIT seconds (the agent may hold it: the file is left
    as it is). Made and removed through HOME's descriptor, never through a link the agent put there."""
    # (macOS has no O_PATH: a plain read-only descriptor of the folder, O_NOFOLLOW as well)
    base = launcher().procinfo().open_path(home, os.O_DIRECTORY | os.O_NOFOLLOW)
    name = ".claude.json.lock"
    deadline = clock() + wait
    try:
        while True:
            try:
                os.mkdir(name, 0o700, dir_fd=base)
                break
            except FileExistsError:
                try:
                    info = os.stat(name, dir_fd=base, follow_symlinks=False)
                    if stat.S_ISDIR(info.st_mode) and time.time() - info.st_mtime > stale:
                        os.rmdir(name, dir_fd=base)  # stale: its holder is gone (as proper-lockfile takes it over)
                        continue
                except FileNotFoundError:
                    continue
                except OSError:
                    pass
            if clock() >= deadline:
                raise ValueError("Claude Code holds ~/.claude.json's lock (~/.claude.json.lock) for longer than "
                                 f"{int(wait)} s; left as it is")
            sleep(0.1)
        try:
            yield
        finally:
            with contextlib.suppress(OSError):
                os.rmdir(name, dir_fd=base)
    finally:
        os.close(base)


def forget_live_entries(home):
    """At a start: take out of HOME's ~/.claude.json the MCP servers an attach --live of an earlier run wrote there
    (a bridge to the run's relay, exactly as agent_config writes it) and a launcher killed on the way left behind; a
    start names its servers with --mcp-config. The names taken out ([] when nothing was)."""
    l = launcher()
    path = Path(home) / ".claude.json"
    if not path.is_file() or path.is_symlink():
        return []
    removed = []

    def apply(document):
        servers = document.get("mcpServers")
        if not isinstance(servers, dict):
            return False
        for name, value in list(servers.items()):
            if isinstance(name, str) and re.fullmatch(l.MCP_NAME, name) and value == {
                    "type": "stdio", "command": "python3", "args": l.mcp_bridge_args(name), "env": {}}:
                del servers[name]
                removed.append(name)
        return bool(removed)
    try:
        with claude_config_lock(Path(home), wait=2.0):
            l.update_json_defaults(Path(home), ".claude.json", apply, l.CLAUDE_STATE_LIMIT, keep_mode=True)
    except (OSError, ValueError) as exc:
        LOG.warning("mcp", f"the live MCP servers were not taken out of {Path(home) / '.claude.json'}", exc)
    return removed


def bridge_module_mounted(record):
    """Whether the run RECORD's sandbox has /sandbox/mcp_bridge.py (run.json "mcp_bridge_module", written by the
    launchers that mount it, 0.2.68 on); an older run's bridges through its /sandbox/runtime.py, which every sandbox
    has."""
    return isinstance(record, dict) and record.get("mcp_bridge_module") is True


def agent_config(record, name, add=True):
    """Claude: mcpServers[NAME] (the bridge to the run's relay, as --mcp-config names it at a start) added to, or
    taken out of, the sandbox HOME's ~/.claude.json (user scope); a server of that name of its own stays as it is.
    What was written is kept in the run's directory (LIVE_STATE), so that the end of the run takes it out again
    (forget_live_config). Codex and OpenCode read none at run time: None. Returns a short description of what was
    done, or None."""
    l = launcher()
    if record.get("agent") != "claude" or not record.get("agent_home"):
        return None
    home = Path(record["agent_home"])
    wanted = {"type": "stdio", "command": "python3", "args": l.mcp_bridge_args(name), "env": {}}
    # (a run an older sandbox-ai started wrote its entry with the bridge in /sandbox/runtime.py: the same server)
    older = {**wanted, "args": ["-I", "/sandbox/runtime.py", *wanted["args"][2:]]} if wanted["args"][1:2] == [
        l.MCP_BRIDGE_PATH] else wanted
    state = live_state(record)
    created = []

    def apply(document):
        servers = document.get("mcpServers")
        if add:
            if servers is None:
                servers = document["mcpServers"] = {}
                created.append(True)
            if not isinstance(servers, dict):
                raise ValueError("~/.claude.json in the sandbox: mcpServers is no object; left as it is")
            if servers.get(name) in (wanted, older):
                return False
            if name in servers:
                raise ValueError(f"~/.claude.json in the sandbox names an MCP server {name} of its own; left as it is")
            # (a sandbox an older sandbox-ai started has no /sandbox/mcp_bridge.py mounted: its runtime.py bridges)
            servers[name] = wanted if bridge_module_mounted(record) else older
            return True
        if not isinstance(servers, dict) or servers.get(name) not in (wanted, older):
            return False
        del servers[name]
        if not servers and state.get("created"):
            del document["mcpServers"]
        return True
    if not add and not (home / ".claude.json").exists():
        return None
    # Claude Code saves ~/.claude.json under a lock of its own (proper-lockfile: the folder ~/.claude.json.lock):
    # taken here too, so that neither overwrites what the other just wrote; read, changed and replaced (atomically,
    # its mode kept) within it. A Claude that writes without the lock (older versions) can still lose a change
    # made in the moment between the read and the replace.
    with claude_config_lock(home):
        problem = l.update_json_defaults(home, ".claude.json", apply, l.CLAUDE_STATE_LIMIT, keep_mode=True)
    if problem:
        raise ValueError(f"~/.claude.json in the sandbox was left as it is ({problem})")
    names = [n for n in state.get("claude", []) if n != name] + ([name] if add else [])
    state = {**state, "claude": names, "created": bool(state.get("created") or created) and (add or bool(names))}
    write_private(Path(record["directory"]) / LIVE_STATE, state)
    return "~/.claude.json (mcpServers)"


def forget_live_config(directory):
    """At the end of a run (the launcher's cleanup): take out of the agent's configuration what attach --live put
    there (the next start names the servers it keeps with --mcp-config, as always); never raises."""
    with contextlib.suppress(Exception):
        record = {**json.loads((Path(directory) / "run.json").read_text()), "directory": str(directory)}
        for name in live_state(record).get("claude", []):
            with contextlib.suppress(Exception):
                agent_config(record, name, add=False)
        if isinstance(record.get("session_dir"), str):  # Codex's words for its restart (live_args)
            with contextlib.suppress(Exception):
                write_live_args(record["session_dir"], {})


def keep_server(key, name=None, helper=None, add=True, choice=None, ssh_key=None):
    """--mcp NAME (or --helper AGENT, with CHOICE: its --llm-for AGENT=MODEL|provider in a run with --llm; or --ssh-key
    KEY) into (or out of) the saved options of the start KEY; True if they changed."""
    sessions = starts_module().module("sessions")
    with sessions.session_lock(key):
        data = sessions.load(key)
        options = list(data["options"])
        option, value = ("--ssh-key", ssh_key) if ssh_key else ("--helper", helper) if helper else ("--mcp", name)
        short = launcher().SHORT_OPTIONS.get(option)
        given = [i for i, token in enumerate(options) if token in (option, short) and i + 1 < len(options)
                 and options[i + 1] == value]
        given += [i for i, token in enumerate(options) if token == f"{option}={value}"]
        if add and given:
            return False
        if add:
            data["options"] = sessions.added_options(data, mcp=[name]) if not (helper or ssh_key) else [
                *options, option, value, *(["--llm-for", choice] if choice else [])]
        else:
            if not given:
                return False
            for index in sorted(given, reverse=True):
                del options[index:index + (1 if "=" in options[index] else 2)]
            data["options"] = options
        sessions.save(key, data)
    return True


def socket_dir_handle(record, directory, identity):
    """The descriptor handed to the supervisor of the running sandbox RECORD for the server's socket DIRECTORY (still
    IDENTITY: device, inode): a detached read-only clone of that folder alone (workspaces.detached_copy), through
    which nothing else of the host is reached. ValueError when it cannot be made."""
    spec = importlib.util.spec_from_file_location("sandbox_workspaces_for_mcp", HERE / "workspaces.py")
    workspaces = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(workspaces)
    try:
        return workspaces.detached_copy(record, directory, identity)
    except (OSError, ValueError) as exc:
        raise restart_needed(f"the server's socket folder could not be handed over on its own ({exc}): restart the "
                             "start with the server instead (sandbox-ai mcp attach NAME START --restart)") from None


def restart_needed(text):
    """The refusal TEXT of a live attach that only a restart with the server gives (code "restart" for --json:
    launcher.live_refusal, whose caller names the restart's words)."""
    error = ValueError(text)
    error.code = "restart"
    return error


def unknown_server(a, name, servers):
    """The refusal of `mcp attach NAME` for a server that is not defined, with what adds it (the launcher's
    mcp_fixes: from its signed catalog, or built here unsigned - as a start offers it, judged by the start A's
    security mode): offered by the command on a terminal (attach_offered)."""
    error = ValueError(f"Unknown MCP server: {name}; defined: {', '.join(sorted(servers))}")
    error.fixes, error.mode = adding_fixes(a, [name])
    return error


def adding_fixes(a, names):
    """([fix], mode): what adds the MCP servers NAMES that are not defined (the launcher's mcp_fixes: from a catalog,
    built here unsigned, a remote server's preset), judged by the security mode of the start A - the user's default
    mode for arguments no mode was resolved for yet (`mcp start NAME`, `mcp check NAME`: dead-end round R20, they named
    `mcp add NAME` to type). ([], None) when nothing is found."""
    try:
        l = launcher()
        if getattr(a, "mode", None) is None:
            a = l.MODES.apply(l.launcher_namespace(), [a.agent, "--backend", a.backend], a, None, None,
                              l.load_user_defaults(a), l.load_policy())
        return l.mcp_fixes(a, l.load_mcp_module(), list(names)), getattr(a, "mode", None)
    except Exception as exc:  # noqa: BLE001 - only for the offer: the refusal stands as it is without it
        LOG.debug("mcp", f"what adds {', '.join(names)} was not found", exc)
        return [], None


def attach_offered(attach_once, about, as_json=False):
    """ATTACH_ONCE() - `mcp attach`'s work - and, when it is refused because the server is not defined (its fixes:
    unknown_server), what adds it offered on this terminal (launcher.offer_fixes) and the attach tried again once.
    AS_JSON (--json): nobody is asked - the refusal keeps its fixes for the program (launcher.live_refusal)."""
    try:
        return attach_once()
    except ValueError as exc:
        if not getattr(exc, "fixes", None) or as_json:
            raise
        launcher().offer_fixes(exc, mode=getattr(exc, "mode", None), about=about, again="attach it again")
        print("sandbox-ai mcp: what the attach lacked is there now: it goes on", file=sys.stderr)
        return attach_once()


def intro_refreshed(record, out=print):
    """The agent's intro (/sandbox/session/INTRO.md) of the running sandbox RECORD written again from what it has now
    (intro.py: its MCP servers are run.json's); never raises."""
    with contextlib.suppress(Exception):
        spec = importlib.util.spec_from_file_location("sandbox_intro_for_mcp", HERE / "intro.py")
        intro = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(intro)
        return intro.refreshed(record, out)
    return False


def stop_unreached(instance, name, record):
    """INSTANCE of server NAME stopped when no running start but the run RECORD's reaches it (an attach started it, and
    the run did not take it); True when it was stopped. Any other start that reaches it keeps it running."""
    for run, other in serving_runs(name).items():
        if run == record.get("run"):
            continue
        chosen = other.get("mcp_instances") if isinstance(other.get("mcp_instances"), dict) else {}
        if chosen.get(name, name) == instance:
            return False
    if status(instance) != "running":
        return False
    with server_lock(instance):
        stop_locked(instance, quiet=True)
    LOG.info("mcp", f"{instance}: stopped again - the attach of it to {record.get('run')} did not complete")
    return True


def machine_refusal(entry, name, helper=None, extra=()):
    """The refusal of a live attach to the running start ENTRY on macOS (attaching hands the server's socket folder to
    the run: a descriptor does not cross podman machine's VM) - code "restart" with the restart's words: the server
    NAME (or HELPER: resume's --helper, a helper's server is no server of mcp.json) given by a new start. The folders
    chosen for it (EXTRA: --mcp-mount NAME:TARGET=HOST) go with the restart (r8 C8-12). The dry run of `agents add
    --helper` says it too (dead-end round R07: it said nothing, then the add said the restart as words to type)."""
    printable = shown_text
    mounts = [str(word) for word in extra or () if str(word) != "--dry-run"]
    words = ["resume", entry["name"], "--restart", "--helper", helper, *mounts] if helper else \
        ["resume", entry["name"], "--restart", "--mcp", name, *mounts] if mounts else \
        ["mcp", "attach", name, entry["name"], "--restart"]
    how = " ".join(["sandbox-ai", *(printable(word) for word in words)])
    error = ValueError(f"on macOS a running start cannot take an MCP server (podman machine's VM takes no socket "
                       f"handed over): restart it with the server ({how})")
    # (for programs and the question on a terminal: the restart as words - launcher.live_refusal's "restart")
    error.code = "restart"
    error.restart = words
    return error


def attach_live(name, start, helper=None, out=print, extra=(), ssh_key=None):
    """`sandbox-ai mcp attach NAME START --live` (HELPER: --helper AGENT instead of NAME): the server into the
    running sandbox of START now, without a restart. {"server", "start", "run", "state", "attached": "live" |
    "already", "server_started", "kept", "agent", "agent_config", "agent_restart", "restart_in_place" (whether `kits
    restart-agent` gives the agent the server inside its running sandbox: restart_in_place), "relay", "message"}."""
    printable = shown_text
    entry, record, data = live_target(start)
    a, name = live_arguments(data, record, name, helper, extra, ssh_key)
    servers = {**definitions(a.project_document), **(getattr(a, "helper_definitions", None) or {})}
    if name not in servers:
        raise unknown_server(a, name, servers)
    shown = printable(entry["name"])
    if launcher().machine_record(record):
        raise machine_refusal(entry, name, helper, extra)
    net = net_module()
    listed = net.ask(record["directory"], {"op": "mcp-list"})
    if not listed.get("live"):
        # (only a restart gives it - code "restart" with its words: asked on a terminal, offered by the app and the
        # web; dead-end round R07: it was a plain refusal with the command to type)
        words = ["resume", entry["name"], "--restart", "--helper", helper] if helper else \
            ["mcp", "attach", name, entry["name"], "--restart"]
        error = restart_needed(f"{shown} made no place for MCP servers attached while it runs (started by an older "
                               f"version): restart it with the server (sandbox-ai {' '.join(map(printable, words))})")
        error.restart = words
        raise error
    agent = record.get("agent") if isinstance(record.get("agent"), str) else "codex"
    result = {"server": name, "start": entry["name"], "run": record.get("run"), "state": "running",
              "server_started": False, "agent": agent, "agent_config": None,
              "agent_restart": live_agent(agent)["restart"], "relay": f"{launcher().MCP_AGENT_DIR}/{name}/server.sock"}
    a.started_for = {"start": entry.get("id") if entry.get("directory") else None, "run": record.get("run")}
    if record.get("vpn_profile"):
        # The VPN the run has (its --llm server's, say), whatever its kept options say now; the run that lends its
        # tunnel (vpn.lends) to the servers it reaches.
        a.vpn, a.vpn_profile = record["vpn_profile"], None
        if isinstance(record.get("run"), str):
            a.run_id = record["run"]
    # Its own checks, as at a start; behind the run's VPN where it reaches the network (with Tor: Tor only). A server
    # that runs already without it is refused (ensure_running).
    result["server_started"] = ensure_running(name, a, server_vpn(a, name)) == "started"
    mount_exchange_live(record, a, name, out)  # its exchange folder (made by its start) on /mcp/NAME of the running sandbox
    try:
        with run_lock(record):
            # Read under the run's lock: another attach or detach may have changed it since the look above.
            listed = net.ask(record["directory"], {"op": "mcp-list"})
            if name in listed.get("servers", []):
                result["attached"] = "already"
            else:
                instance = instance_of(a, name)  # the one this start reaches: its own limits (--mcp-limits), if any
                directory = launcher().mcp_socket_dir(instance)
                fd = launcher().procinfo().open_path(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
                tree = None
                try:
                    info = os.fstat(fd)
                    if info.st_uid != os.getuid():
                        raise ValueError(f"{directory} is not yours: not handed to the sandbox")
                    # Never the host directory itself: '..' from its descriptor would reach the host's file system. A
                    # detached clone of the folder alone (socket_dir_handle) is all the supervisor gets.
                    tree = socket_dir_handle(record, directory, (info.st_dev, info.st_ino))
                    answer = net.ask(record["directory"], {"op": "mcp-open", "name": name,
                                                           "relay": launcher().mcp_relay_config(a, name)}, fds=[tree])
                finally:
                    os.close(fd)
                    if tree is not None:
                        os.close(tree)
                result["attached"] = "live" if answer.get("opened") else "already"
            record_server(record, name, instance=instance_of(a, name), helper=helper,
                          where=launcher().agents_live_where(a, helper) if helper else None, ssh_key=ssh_key)
            try:
                # Relayed already: a server of the start is on the agent's command line, one attached live was written
                # then; never twice.
                if result["attached"] == "live":
                    result["agent_config"] = agent_config(record, name) or live_args(record, a, name)
            except (OSError, ValueError) as exc:
                out(f"  the agent's configuration was not changed: {printable(str(exc))}")
    except BaseException:
        # What this attach started and the run did not take (its supervisor refused it, the handover failed) serves
        # nobody: stopped again, as `mcp change` stops the instance it started for a switch that was refused.
        if result["server_started"] and "attached" not in result:
            with contextlib.suppress(Exception):
                stop_unreached(instance_of(a, name), name, record)
        raise
    # The run's kill switch (sandbox-ai net cut) holds for the server it reaches now as well.
    runs = net.running()
    for run, error in net.propagate_cut(runs.get(record.get("run"), record), runs):
        out(f"  {printable(run)}: " + (f"the kill switch of {shown} could not be set there: {printable(error)}"
                                       if error else f"cut as {shown} is (sandbox-ai net cut)"))
    try:
        keep_server(entry["id"], name, helper, choice=next((value for value in extra if str(value).startswith(
            f"{helper}=")), None) if helper else None, ssh_key=ssh_key)  # False: named there already
        result["kept"] = True
    except (OSError, ValueError) as exc:
        result["kept"] = False
        out(f"  not kept for the next start: {printable(str(exc))}")
    # How the agent sees it: inside its sandbox where it can, else the new start that keeps its session - said before
    # anything is restarted (reported live: Codex given a server while it ran, `resume --restart` ended its sandbox).
    result["restart_in_place"] = restart_in_place(record, agent)
    how = live_agent(agent)["attach"].format(name=name, start=shown, restart=restart_text(record, agent, shown))
    # (that it is kept for its later starts: a note of what worked - result["kept"], launcher.log, debug mode)
    result["message"] = (f"{shown} reaches the MCP server {name} now"
                         f"{' (it was attached already)' if result['attached'] == 'already' else ''}. {how}")
    LOG.info("mcp", f"attach {helper and 'the helper ' + helper or name} to {entry['name']} --live: "
                    f"{result['attached']}" + ("" if result["kept"] else "; not kept for its later starts"))
    out(result["message"])
    if result["kept"]:
        LOG.note("  kept for its later starts", out)
    project_note(a, result, out)
    intro_refreshed(record, out)  # /sandbox/session/INTRO.md names it (a run with an intro)
    return result
