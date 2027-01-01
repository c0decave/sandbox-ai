# Part 4 of 9 of sandbox/agent_sandbox.py: not a module. agent_sandbox.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of agent_sandbox.py.
TOOLCHAINS_TARGET = "/opt/toolchains"  # every start's (toolchain_mounts: toolchains.MOUNT); no --mount on or below it


def later_mounts_win(values):
    """The --mount VALUES with one per destination: the later one where two name the same (a preset's options come
    before the command line's, which wins), at its own place; one that does not parse stays (parse_mount says why).
    Podman refused two at one destination ("duplicate mount destination") deep in the start, Bubblewrap took the
    later one quietly (review 0.2.92 launcher r1)."""
    kept, seen = [], set()
    for value in reversed(list(values or [])):
        parts = str(value).rsplit(":", 2)  # (a remote source keeps its own colons: DEST and the mode are the last two)
        dest = PurePosixPath(parts[1]) if len(parts) == 3 and parts[1].startswith("/") else None
        if dest is not None and dest in seen:
            continue
        seen.add(dest)
        kept.append(value)
    return kept[::-1]


def later_copies_win(values):
    """The --copy VALUES (SRC:HOME_RELATIVE_DEST) with one per destination, as later_mounts_win: the later one where two
    name the same file of the HOME (.npmrc and ./.npmrc alike), at its own place; one without a colon stays (validate
    says why). The first was copied in and the later one skipped without a word since a reused HOME keeps its file
    (prepare_home; review 0.2.92 launcher r2, G4)."""
    kept, seen = [], set()
    for value in reversed(list(values or [])):
        dest = PurePosixPath(str(value).rsplit(":", 1)[1]) if ":" in str(value) else None
        if dest is not None and dest in seen:
            continue
        seen.add(dest)
        kept.append(value)
    return kept[::-1]


def validate(a):
    if getattr(a, "llm_vpn_clash", None):
        # (--llm SERVER behind its VPN profile, and another --vpn: the start without one of them - what the start's own
        # options give asked, what a file gives named there; before, "drop --vpn X" to retype - dead-end round R29)
        raise option_ways(a, a.llm_vpn_clash, "--vpn", ["--llm"])
    check_user_homes(a)
    prefetch_image_check(a)  # (Podman answers while the checks below run: start_image_checks takes the answer)
    if a.offline and (git_token_values(a) or a.git_credentials):
        raise ValueError("Git tokens need network access to their server; drop "
                         + (given_from(a, "--offline") if a.offline is True and "offline" not in (a.profile or [])
                            else f"--offline (or --profile offline, from {option_origin(a, '--profile')})"))
    if a.offline and (a.allow or a.allow_host or a.allow_domain or a.allow_tcp or getattr(a, "allow_udp", None)
                      or a.allow_host_port or a.presets or a.frontier
                      or a.network or a.ip or a.ip6 or a.dns or a.nameserver or a.egress_all_allow
                      or a.subnet or a.subnet6):
        # (the ways on as fixes of the plan: without --offline, or without what opens network - dead-end round R02)
        # (what the start's own options give: an --allow-domain's hosts, a profile's host sets, --dns of a nameserver
        # go with the option that gave them)
        given = [option for option in (
            "--allow", "--allow-host", "--allow-domain", "--allow-tcp", "--allow-udp", "--allow-host-port",
            "--frontier", "--network", "--ip", "--ip6", "--dns", "--nameserver", "--egress-all-allow", "--subnet",
            "--subnet6",
            "--profile", *(f"--allow-{preset}" for preset in PRESETS)) if typed_count(a, option)]
        found = option_ways(a, "--offline conflicts with network permissions/options", "--offline", [],
                            lacking="--offline beside options that open network").fixes
        if given:
            found.append(without_options_fix(a, {option: None for option in given}, found[0]["missing"],
                                             found[0]["choice"], title="start offline, without " + " ".join(given)))
        raise FIXES.Missing("--offline conflicts with network permissions/options", found)
    if getattr(a, "llm_traffic_limit", None) is not None:
        check_traffic_limit(a.llm_traffic_limit, "--llm-traffic-limit")
    tcp_targets(a)
    check_udp_targets(a)
    git_tokens(a)
    if host_ports(a) and (a.backend != "podman" or a.network):
        # (the ways on as fixes of the plan: Podman, its own network, or the start without the port - dead-end R02)
        message = "--allow-host-port needs the Podman backend with its default pasta network"
        raise backend_ways(a, message, "--allow-host-port") if a.backend != "podman" else \
            option_ways(a, message, "--allow-host-port", ["--network"])
    for value in a.nameserver:
        try:
            ipaddress.ip_address(value)
        except ValueError:
            raise ValueError(f"--nameserver expects a single IP address: {value!r}") from None
        if "%" in value:  # A scope ID may hold any text, which would reach resolv.conf and nft.
            raise ValueError(f"--nameserver does not accept an IPv6 scope ID: {value!r}")
    if a.local_config and (a.agent != "opencode" or not a.local_config.expanduser().is_file()):
        raise conflict_ways(a, "--local-config requires OpenCode and an existing configuration file", ["--local-config"])
    for value in a.allow:
        if "%" in value:  # a scope ID may hold any text, which would reach nft
            raise ValueError(f"--allow does not accept an IPv6 scope ID: {value!r}")
        try:
            ipaddress.ip_network(value, strict=False)
        except ValueError:
            hint = "; a host name goes to --allow-host (-A)" if re.search(r"[A-Za-z]", value) else ""
            raise ValueError(f"--allow takes an address or a network (192.0.2.10, 192.0.2.0/24): {value!r}{hint}") \
                from None
    # --allow-domain first: its refusals name it, not the --allow-host '*.DOMAIN' it became (expand_domains).
    domains = {"*." + domain_of(value): value for value in a.allow_domain}
    by_proof = []  # the domains whose names open by their proven connections (real DNS: wildcard_with_dns)
    for host in a.allow_host:
        if host.startswith("*."):
            given = f"--allow-domain {domains[host]}" if host in domains else f"--allow-host {host}"
            try:
                RUNTIME.wildcard_suffix(host, shared_ok=host in (getattr(a, "shared_confirmed", None) or ()))
            except RUNTIME.SharedWildcardError as exc:
                raise ValueError(f"--allow-host {host}: {exc} (on a terminal the start asks; --yes answers yes "
                                 "for scripts)") from None
            except ValueError as exc:
                raise ValueError(f"--allow-host {host}: {exc}") from None
            if not asking(a) and not a.egress_all_allow:
                raise ValueError(wildcard_needs_questions(a, given, host[2:].lower()))
            if nameservers(a) and not a.egress_all_allow:
                wildcard_with_dns(a, given, host[2:].lower())
                by_proof.append(host[2:].lower())
            continue
        if len(host) > 253 or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", host) or any(
                not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part) for part in host.split(".")):
            raise ValueError(f"Invalid hostname: {host!r}")
        if re.fullmatch(r"[0-9.]+", host) and len(host.split(".")) == 4 and \
                all(part.isdigit() and int(part) < 256 for part in host.split(".")):
            # An address as a host: HTTPS alone, as for a name - never silent (user 2026-12-21: a scan of it was asked
            # about every other port, and nothing had said so).
            print(f"agent-sandbox: note: --allow-host {host} opens HTTPS (port 443) only; every port: --allow-net "
                  f"{host} (one port: --allow-tcp {host}:PORT)", file=sys.stderr)
    if by_proof:
        print(f"agent-sandbox: note: {wildcard_dns_note(a, by_proof)}", file=sys.stderr)
    if a.network and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", a.network):
        raise ValueError("--network must name an existing private Podman network")
    if a.network in ("host", "none", "private", "bridge", "default", "slirp4netns", "pasta"):
        raise ValueError("Use a named Podman network, not a special network mode")
    if (a.ip or a.ip6) and not a.network:
        # (the ways on: the start without the address, or in a Podman network of yours - its name is yours to say)
        error = conflict_ways(a, "Static IP requires --network", [o for o, v in (("--ip6", a.ip6), ("--ip", a.ip)) if v],
                              lacking="a static address (--ip, --ip6) without --network")
        error.fixes.insert(0, FIXES.fix("option", "with-network", error.fixes[0]["missing"], "start it in a Podman "
                                        "network of yours", choice=error.fixes[0]["choice"],
                                        manual="the network is yours to name: --network NAME, an existing Podman "
                                               "network (podman network ls)"))
        raise error
    for value, version in [(a.ip, 4), (a.ip6, 6)]:
        if value and (ipaddress.ip_address(value).version != version or "%" in value):
            raise ValueError(f"Expected IPv{version} address without scope ID")
    if a.backend == "bwrap" and (a.network or a.ip or a.ip6 or a.podman_url):
        given = [o for o, v in (("--network", a.network), ("--ip", a.ip), ("--ip6", a.ip6),
                                ("--podman-url", a.podman_url)) if v]
        error = backend_ways(a, "--network/--ip/--ip6/--podman-url apply only to Podman", given[0])
        error.fixes += [without_options_fix(a, {option: None}, error.fixes[0]["missing"], error.fixes[0]["choice"])
                        for option in given[1:]]
        raise error
    if a.backend == "bwrap" and getattr(a, "policy_lsm", None):
        error = backend_ways(a, f"the administrator's policy starts every sandbox in a confinement of this host's "
                                f"security module (lsm in {POLICY_FILE}), which Bubblewrap cannot apply",
                             "--backend")
        error.fixes = [item for item in error.fixes if item["id"] == "option:backend-podman"]  # (the policy stays)
        raise error
    syscall_filter(a)  # (SANDBOX_AI_SYSCALL_FILTER: a known value, and never off in a strict mode)
    own_address_subnets(a)  # (--allow-tcp, --allow-net of this computer's address: in the plan; hosts': settle_network)
    check_subnets(a)
    if a.backend == "podman" and a.runtime:
        raise backend_ways(a, "--runtime applies only to bwrap; install runtimes in the image", "--runtime", "bwrap")
    logins = [option for option, value in (("--copy-auth", a.copy_auth), ("--auth-file", a.auth_file),
                                            ("--auth-from-session", getattr(a, "auth_from_session", None)),
                                            ("--import-codex-auth", a.import_codex_auth), ("--no-auth", a.no_auth))
              if value]
    if len(logins) > 1:
        raise conflict_ways(a, "Choose one of --copy-auth, --auth-file, --auth-from-session, --import-codex-auth or "
                               "--no-auth", logins, lacking="more than one login: " + ", ".join(logins))
    if getattr(a, "auth_from_session", None) is not None:
        takes = load_session_login_module().AGENTS
        if a.agent not in takes:
            raise conflict_ways(a, f"--auth-from-session: {a.agent} has no login sandbox-ai takes from a session "
                                   f"(only {', '.join(takes)})", ["--auth-from-session"])
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", a.auth_from_session):
            raise ValueError(f"--auth-from-session: not a start's name: {printable(a.auth_from_session)[:80]}")
    load_claude_token_module().check_start(a)  # --auth-setup-token: Claude's start, the proxy, a token kept
    if a.copy_auth and a.agent in NO_LOGIN_AGENTS:
        raise conflict_ways(a, f"--copy-auth: {a.agent} has no login of its own to copy (nothing of the host's "
                               f"{a.agent} is copied in); give it a key with --api-key HOST=NAME, or a model server "
                               "with --llm", ["--copy-auth"])
    auth_targets = set(AUTH_TARGETS.values()) | {".claude.json"}
    if a.no_auth and any(":" in v and str(PurePosixPath(v.rsplit(":", 1)[1])) in auth_targets for v in a.copy):
        error = conflict_ways(a, "--no-auth conflicts with --copy of a credential file", ["--no-auth"])
        error.fixes.append(without_options_fix(a, {"--copy": 1}, error.fixes[0]["missing"], error.fixes[0]["choice"]))
        raise error
    if a.import_codex_auth and a.agent != "opencode":
        raise conflict_ways(a, "--import-codex-auth is supported only for OpenCode", ["--import-codex-auth"])
    for value in a.secret_env:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}(?:=[A-Za-z_][A-Za-z0-9_]{0,63})?", value):
            raise ValueError(f"--secret-env expects NAME or NAME=SECRET (letters, digits, _): {value!r}")
        if value.partition("=")[0] in SANDBOX_OWNED:  # (refused late by secret_environment, a dry run passed it)
            raise ValueError(f"Sandbox-owned variable cannot be overridden: {value.partition('=')[0]}")
    check_api_keys(a)
    check_budget(a)
    check_model_effort(a)
    check_show_thinking(a)
    check_codex_telemetry_args(a)
    check_identity(a)
    check_publish(a)
    for name in a.env:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise ValueError("--env expects a variable NAME, without a value")
        if name not in os.environ:
            raise FIXES.Missing(f"Host variable is not set: {name}", unset_variable_ways(a, name))
        if name in ("HOME", "PATH", "CODEX_HOME", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            raise ValueError(f"Sandbox-owned variable cannot be overridden: {name}")
    a.mount = later_mounts_win(a.mount)
    a.copy = later_copies_win(a.copy)
    for mount in a.mount:
        dest = PurePosixPath(parse_mount(mount)[1])
        if dest == PurePosixPath(TOOLCHAINS_TARGET) or PurePosixPath(TOOLCHAINS_TARGET) in dest.parents:
            raise ValueError(f"--mount {printable(mount)}: {TOOLCHAINS_TARGET} is sandbox-ai's (the toolchains of "
                             "--toolchain, the CPU count of new shells); mount it elsewhere, e.g. /opt/NAME")
    resource_limits(a)
    check_swap(a)
    check_platform(a)
    check_machine_shares(a)
    if a.podman_url and (a.device or a.gpu in ("dri", "rocm")):
        # (the start without them, a way of the plan: dead-end round R19)
        raise option_ways(a, "--device and --gpu dri|rocm name devices of this host; with --podman-url only "
                             "--gpu nvidia (the remote's CDI) is possible", None,
                          [option for option, value in (("--device", a.device), ("--gpu", a.gpu)) if value],
                          lacking="--device and --gpu dri|rocm name devices of this host, not of --podman-url's")
    try:
        devices(a)
    except ValueError as exc:
        if a.gpu and str(exc).startswith("--gpu "):
            raise gpu_ways(a, exc) from None
        # A --device that is not there (its node gone, a USB device not plugged in): the start without it, a way of
        # the plan - not only the refusal (dead-end round R11; a kept start's device unplugged since)
        said = str(exc)
        if getattr(exc, "fixes", None) or not said.startswith("--device ") or not re.search(
                r": (?:No such file or directory|no such USB device is plugged in)", said):
            raise
        raise FIXES.Missing(said, [without_options_fix(a, {"--device": 1}, said.split(" (lsusb")[0],
                                                       "device:gone")]) from None
    for name in a.kit:
        load_kits_module().kit_path(name, a.agent)
    for name in getattr(a, "skip_kit", ()):
        if name not in load_kits_module().default_kits():
            raise ValueError(f"--skip-kit {name}: not one of the kits every start gets "
                             f"({', '.join(load_kits_module().default_kits())})")
    check_kits_there(a)
    for value in a.copy:
        if ":" in value:
            dest = PurePosixPath(os.path.normpath(value.rsplit(":", 1)[1]))
            for managed in kit_managed_paths(a):
                if dest == managed or managed in dest.parents:
                    raise ValueError(f"--copy {dest}: sandbox-ai fills {managed} from the kits or the project "
                                     "memory; put the file into a kit (or start with --no-default-kit/--no-memory)")
        # What copy_private refuses, said before anything is made - a dry run (the app's and the Board's check) passed
        # it, the start refused it after its VPN and MCP servers were up (review 0.2.92 launcher r1).
        source, colon, target = value.rpartition(":")
        if not colon or not source:
            raise ValueError(f"--copy {printable(value)}: give SRC:HOME_RELATIVE_DEST (~/.npmrc:.npmrc)")
        if PurePosixPath(target).is_absolute() or ".." in PurePosixPath(target).parts or \
                not PurePosixPath(target).parts:
            raise ValueError(f"--copy {printable(value)}: the destination is a path in the sandbox HOME (/root), "
                             "relative to it (.npmrc, .config/app/settings.json)")
        if a.state_dir and os.path.lexists(Path(a.state_dir).expanduser().joinpath(*PurePosixPath(target).parts)):
            continue  # (a reused HOME - a kept start resumed - keeps its copy: prepare_home; the file may be gone)
        if not Path(source).expanduser().is_file():
            raise ValueError(f"--copy {printable(value)}: {printable(str(Path(source).expanduser()))} is "
                             + ("not a file" if Path(source).expanduser().exists() else "not there"))
    for value, option in ((a.name, "--name"), (a.project_name, "--project-name")):
        if value is not None and not re.fullmatch(SESSION_NAME, value):
            raise ValueError(f"{option} NAME: 1-40 characters from letters, digits, '_', '.', '-', starting with a "
                             "letter or digit")
    if a.name is not None:
        if a.session is not None:
            raise option_ways(a, f"--session NAME names the start already; drop {given_from(a, '--name')}",
                              "--name", ["--session"])  # (R11: the ways on, one question)
        if a.name.startswith("mcp-"):
            raise ValueError("--name: names starting with mcp- belong to the MCP server sandboxes")
    if a.start_id is not None and not (re.fullmatch(START_ID, a.start_id) and a.tmux_socket_dir):
        raise ValueError("Invalid --start-id")
    if a.session is not None:
        if not re.fullmatch(SESSION_NAME, a.session):
            raise ValueError("--session NAME: 1-40 characters from letters, digits, '_', '.', '-'")
        # A session is tmux already, so --tmux is redundant there, not an error. A HOME folder of yours (--state-dir:
        # the project file's, the Board's HOME and login) is the session's HOME then (sessions.start_locked): it was
        # refused here, and with it every start of the app, which starts each as a session (user report 2026-11-29).
        # Each refusal names the option and where it came from.
        if a.probe:
            raise option_ways(a, f"{given_from(a, '--probe')} only checks the isolation, without an agent: it starts "
                                 "no session; drop --session NAME (in the app: untick \"as session\"), or drop --probe",
                              "--probe", ["--session"], lacking="--probe starts no session")
        internal = [option for option, value in (("--tmux-socket-dir", a.tmux_socket_dir), ("--pod-name", a.pod_name))
                    if value]
        if internal:
            raise ValueError(f"{given_from(a, *internal)}: sandbox-ai's own option for a session's supervisor, which "
                             "--session NAME sets itself; drop it")
    for name in a.mcp:
        check_mcp_name(name)
    if a.pod_name and not re.fullmatch(r"agent-[A-Za-z0-9_.-]{1,60}", a.pod_name):
        raise ValueError("Invalid pod name")
    for value in getattr(a, "upstream_ca", None) or []:
        RUNTIME.upstream_ca_item(value)
    if getattr(a, "upstream_ca", None) and not proxy_enabled(a):
        raise proxy_ways(a, "--upstream-ca needs the connection proxy (it verifies the server's certificate): not "
                            "with --no-proxy or --offline", "--upstream-ca")
    if getattr(a, "upstream_ca", None) or (getattr(a, "upstream_ca_default_doc", None) or {}).get("upstream_ca"):
        upstream_ca_given(a)  # (the files are read here: a missing or wrong one stops the start, a dry run too)
    for value in a.no_inspect:
        name = value[2:] if value.startswith("*.") else value
        if len(name) > 253 or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", name) or any(
                not re.fullmatch(r"[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?", part) for part in name.split(".")):
            raise ValueError(f"--no-inspect expects a host name or *.DOMAIN: {value!r}")
        bare = name.lower().rstrip(".")
        public = sorted(host for host in load_privacy_module().PUBLIC_GIT_HOSTS
                        if bare == host or bare.endswith("." + host) or host.endswith("." + bare))
        if public and a.privacy_check != "off":
            raise ValueError(f"--no-inspect {value} would let pushes to {', '.join(public)} pass unchecked; the "
                             "privacy check needs to see them (or start with --privacy-check off)")
    if a.token_proxy:
        if not proxy_enabled(a):
            raise proxy_ways(a, "--token-proxy needs the connection proxy (not with --no-proxy or --offline)",
                             "--token-proxy")
        if a.git_credentials:
            raise ValueError("--token-proxy takes --git-token-env, --git-token-file or --git-token-secret, not "
                             "--git-credentials")
        for kind, value in git_token_values(a):
            token_proxy_target(value, kind)
    if a.allow_http:
        if not proxy_enabled(a):
            raise proxy_ways(a, "--allow-http needs the connection proxy (not with --no-proxy or --offline)",
                             "--allow-http")
        http_rules(a)
    if a.llm:
        llm = load_llm_module()
        # The agent must not be able to change where the key goes.
        check_host_source(a, llm.store_path(), "The LLM endpoints file (XDG_CONFIG_HOME)")
        check_host_source(a, llm.ca_dir(), "The LLM endpoints' CAs (XDG_CONFIG_HOME)")
        llm.validate(a, proxy_enabled(a), loopback_reachable(a), within_ceiling)
    elif getattr(a, "llm_param", None):
        raise llm_option_ways(a, "--llm-param sets a parameter of --llm's model; add --llm NAME[:MODEL]",
                              "--llm-param")
    elif getattr(a, "llm_models", None):
        raise llm_option_ways(a, "--llm-models names models of --llm's server; add --llm NAME[:MODEL]", "--llm-models")
    elif getattr(a, "llm_via", None) is not None:
        raise llm_option_ways(a, "--llm-via is the tunnel to --llm's server; add --llm NAME[:MODEL]", "--llm-via")
    elif getattr(a, "llm_tools", None) is not None:
        raise llm_option_ways(a, "--llm-tools chooses Claude Code's tools for --llm's model; add --llm NAME[:MODEL]",
                              "--llm-tools")
    elif getattr(a, "llm_translate", None) is not None:
        raise llm_option_ways(a, "--llm-translate chooses the API translation for --llm's server; add --llm "
                                 "NAME[:MODEL]", "--llm-translate")
    elif getattr(a, "use_case", None):
        raise llm_option_ways(a, "--use-case chooses among the models of a server of yours; add --llm NAME "
                                 "(sandbox-ai llm recommend shows what it would choose)", "--use-case")
    # Inside an agent-visible tree the Firejail blacklist would not hide them.
    for path, option in [(a.log_dir, "--log-dir"), (a.gui_vnc, "--gui-vnc"), (a.tmux_socket_dir, "--tmux-socket-dir"),
                         (a.mcp_socket_dir, "--mcp-socket-dir"), (a.mcp_approvals_dir, "--mcp-approvals-dir")]:
        if path:
            check_private_dir(a, path, option)
    match = re.fullmatch(r"(\d{1,5})x(\d{1,5})x(8|16|24|32)", a.gui_screen)
    if not match or not all(16 <= int(match[i]) <= 16384 for i in (1, 2)):
        raise ValueError("--gui-screen expects WIDTHxHEIGHTxDEPTH, e.g. 1920x1080x24")
    if a.gui_wayland:
        try:
            wayland_socket()
        except ValueError as exc:  # (no Wayland session here: the sandbox's own display offered - dead-end R02)
            raise virtual_display_ways(a, str(exc)) from None
    if not all(a.workspaces):
        raise ValueError("Empty --workspace entry")
    resolved = []
    for value in a.workspaces:
        source = Path(value).expanduser().absolute()
        if any(path.is_symlink() and not path.exists() for path in (source, *source.parents)):
            raise ValueError("Workspace path contains a dangling symlink")
        workspace = source.resolve(strict=False)
        # An agent of an earlier run may have planted a link to get a host directory mounted read-write.
        check_planted(source, "Workspace", exposed_before())
        if (workspace.exists() and not workspace.is_dir()) or any(c in str(workspace) for c in (",", "\n", "\r")):
            raise ValueError("Workspace must be a directory without commas/control characters")
        check_workspace_creatable(workspace)
        resolved.append(workspace)
    for index, first in enumerate(resolved):
        for second in resolved[index + 1:]:
            if first == second or first in second.parents or second in first.parents:
                raise ValueError(f"Workspaces must not overlap: {first} and {second}")
    for workspace in resolved:
        check_workspace_scope(workspace, own_folders(argparse.Namespace(**{**vars(a), "workspaces": resolved})))
    a.workspaces = [str(path) for path in resolved]
    a.workspace = a.workspaces[0]
    workspace = resolved[0]
    names = workspace_names(a)
    if len(set(names.values())) != len(names) or len(names) != len(a.workspace_name):
        raise ValueError("--workspace-name: each NAME and each DIR once")
    for path, name in names.items():
        if path == a.workspaces[0]:
            raise ValueError(f"--workspace-name {name}={printable(path)}: the first workspace is /work")
        if path not in a.workspaces[1:]:
            raise ValueError(f"--workspace-name {name}={printable(path)}: names no --workspace of this start")
    # The other agents' refusals before the MCP servers' checks, which offer what a start lacks (an image's build of
    # minutes): nothing is offered for a start that is refused once it is there.
    check_companions(a)
    add_helpers(a)
    check_mcp_names(a)
    # A small model with many MCP tools did worse in the local-model research: said, the human decides.
    a.mcp_tools_report = mcp_tool_budget(a)
    if a.mcp_tools_report is not None:
        for line in load_mcp_budget_module().warning_lines(a.mcp_tools_report, a.mcp_tools_report["endpoint"]):
            print(line, file=sys.stderr)
    models_note(a)
    key_model_note(a)
    no_model_note(a)
    tabs = companion_tabs_note(a)
    if tabs and not a.dry_run:
        print(f"agent-sandbox: {printable(tabs)}", file=sys.stderr)
    if any(parse_mount(m)[1] == "/work" for m in a.mount):
        raise ValueError("Use --workspace to mount /work")
    bindings = [(workspace, PurePosixPath("/work"))]
    for value in a.mount:
        src, dest, _ = parse_mount(value)
        dest = PurePosixPath(dest)
        # A later parent bind hides earlier child mounts. Inspect the tree
        # visible at this step, rather than the longest historic destination.
        for host, mounted in reversed(bindings):
            if mounted == dest or mounted in dest.parents:
                current = host
                for part in dest.relative_to(mounted).parts:
                    current = current / part
                    if current.is_symlink():
                        raise ValueError(f"Mount destination traverses a symlink: {dest}")
                break
        bindings.append((Path(src), dest))
    check_host_sources(a)
    check_rulesets(a)
    check_device_rules(a)
    load_vpn_module().validate(a)  # --vpn, and no VPN key within the sandbox's reach
    check_nested(a)  # after the VPN's: never behind Tor
    check_services(a)  # after the VPN's too: never behind Tor
    check_mcp_services(a)  # after the services: their names and ports
    check_cairn(a)  # after the services' too (their names and ports); it may bring the browser
    check_artex(a)  # after the services' too: their names and ports
    check_ssh_proxy(a)  # after the services' and ARTEX's: their ports
    check_browser(a)  # after the services': their names and ports
    check_dns_lists(a)  # after the options and the mode are final: a typo or a damaged file never means "no list"
    check_tmp_size(a)
    check_agent_hooks(a)
    check_enable_agents(a)
    if a.agent == "hermes" or "hermes" in companions(a) or getattr(a, "hermes_enable", None):
        load_hermes_module().check(a, hooks_active(a), companions(a))
    if a.agent == "qwen" or "qwen" in companions(a) or getattr(a, "qwen_enable", None):
        load_qwen_module().check(a, hooks_active(a), companions(a))
    if a.agent == "dsh" or "dsh" in companions(a):
        load_dsh_module().check(a, hooks_active(a), companions(a))
    if a.agent == "goose" or "goose" in companions(a) or getattr(a, "goose_enable", None):
        load_goose_module().check(a, hooks_active(a), companions(a))
    if a.agent == "openhands" or "openhands" in companions(a) or getattr(a, "openhands_enable", None):
        load_openhands_module().check(a, hooks_active(a), companions(a))
    if a.agent == "nanobot" or "nanobot" in companions(a) or getattr(a, "nanobot_enable", None):
        load_nanobot_module().check(a, hooks_active(a), companions(a))
    if a.agent == "letta" or "letta" in companions(a) or getattr(a, "letta_enable", None):
        load_letta_module().check(a, hooks_active(a), companions(a))
    if a.agent == "opencode2" or "opencode2" in companions(a) or getattr(a, "opencode2_enable", None):
        load_opencode2_module().check(a, hooks_active(a), companions(a))
    if a.agent == "pi" or "pi" in companions(a) or getattr(a, "pi_enable", None):
        load_pi_module().check(a, hooks_active(a), companions(a))
    if a.agent == "omp" or "omp" in companions(a) or getattr(a, "omp_enable", None):
        load_omp_module().check(a, hooks_active(a), companions(a))
    if a.agent == "vibe" or "vibe" in companions(a) or getattr(a, "vibe_enable", None):
        load_vibe_module().check(a, hooks_active(a), companions(a))
    if a.agent == "zcode" or "zcode" in companions(a) or getattr(a, "zcode_enable", None):
        load_zcode_module().check(a, hooks_active(a), companions(a))
    check_telemetry_unproxied(a)
    for note in [*audit_tool_notes(a), *claude_connector_notes(a)]:
        print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    a.canary_categories = load_canary_module().categories(a)
    a.log_explicit = bool(a.log_dir)
    if a.log_dir is None and proxy_enabled(a):
        # The connection log is always kept; a workspace containing this directory needs --log-dir elsewhere.
        a.log_dir = default_log_dir(workspace)
        check_private_dir(a, a.log_dir, "The default log directory (set --log-dir)")
        check_output_dir(a.log_dir, "The default log directory (set --log-dir)")


# The agents whose telemetry is never switchable (hermes.py, qwen.py, dsh.py, goose.py, openhands.py, nanobot.py, letta.py): their
# telemetry hosts are
# refused by the connection proxy in every run, and never opened. Without the proxy, only networks of your own may be
# opened by address: a public one (--allow 0.0.0.0/0, a CDN's range, --allow-tcp to a public address) holds addresses
# of those hosts, which nothing refuses then (as --egress-all-allow with --no-proxy, which each module refuses).
UNSWITCHABLE_TELEMETRY = {"hermes": "Hermes", "qwen": "Qwen Code", "dsh": "DeepSeek Harness", "goose": "Goose",
                          "openhands": "OpenHands",
                          "nanobot": "nanobot",
                          "letta": "Letta Code",
                          "opencode2": "OpenCode 2",
                          "pi": "Pi",
                          "omp": "oh-my-pi",
                          "vibe": "Mistral Vibe",
                          "zcode": "ZCode"}
OWN_NETWORKS = tuple(ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16", "100.64.0.0/10",
    "fc00::/7", "fe80::/10", "::1/128"))


def own_network(value):
    """VALUE (an address or network) lies wholly in a private, loopback or link-local network: no telemetry host's."""
    try:
        network = ipaddress.ip_network(str(value), strict=False)
    except ValueError:
        return False
    return any(network.version == own.version and network.subnet_of(own) for own in OWN_NETWORKS)


def pinned_telemetry_environment(agent):
    """The opt-out variables of AGENT's telemetry where it is never switchable (UNSWITCHABLE_TELEMETRY: its module's
    TELEMETRY_ENV), {} for another agent. For a start of its image with --binary too: the agent started from a shell
    there reads them as well."""
    if agent not in UNSWITCHABLE_TELEMETRY:
        return {}
    module = load_hermes_module() if agent == "hermes" else agent_module(agent)
    return dict(module.TELEMETRY_ENV)


def check_udp_targets(a):
    """--allow-udp: the pairs (udp_targets), and only where the UDP relay runs - in the connection proxy, which
    records each datagram: not with --no-proxy (or the Bubblewrap backend, which has no proxy) and not behind Tor,
    which carries no UDP at all. ValueError says why."""
    pairs = udp_targets(a)
    if not pairs:
        return pairs
    given = given_from(a, "--allow-udp")
    # (behind a Tor profile: refused where the profile is loaded, vpn.validate_tor - Tor carries no UDP)
    if getattr(a, "backend", "podman") == "bwrap":
        raise ValueError(f"{given}: UDP targets go through the connection proxy's UDP relay, which records them - the "
                         "Bubblewrap backend has no connection proxy; use the Podman backend (--backend podman)")
    if not proxy_enabled(a):
        raise ValueError(f"{given}: UDP targets go through the connection proxy's UDP relay, which records them; "
                         f"drop {given_from(a, '--no-proxy')}")
    return pairs


def check_telemetry_unproxied(a):
    """Refuse a start of an agent whose telemetry is never switchable (UNSWITCHABLE_TELEMETRY) that opens a public
    network by address without the connection proxy (--no-proxy with --allow or --allow-tcp): nothing would refuse
    its telemetry hosts there. ValueError names the option and the fix."""
    names = [UNSWITCHABLE_TELEMETRY[agent] for agent in image_agents(a) if agent in UNSWITCHABLE_TELEMETRY]
    if not names or not getattr(a, "no_proxy", False) or getattr(a, "offline", False):
        return
    name = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    public = [f"--allow {value}" for value in getattr(a, "allow", None) or [] if not own_network(value)]
    public += [f"--allow-tcp {address}:{port}" if ":" not in address else f"--allow-tcp [{address}]:{port}"
               for address, port in tcp_targets(a) if not own_network(address)]
    if public:
        raise ValueError(f"{name}'s telemetry is always off: {', '.join(public)} opens public addresses, and "
                         f"without the connection proxy nothing refuses {name}'s telemetry hosts there; keep the "
                         f"proxy (drop {given_from(a, '--no-proxy')}), or open only networks of your own (private, "
                         "loopback, link-local)")


def check_output_dir(path, option, warn=None):
    """A host directory PATH bound read-write into the sandbox for the launcher's output (--log-dir, --gui-vnc,
    --browser-profile) that is, holds or lies in a folder of the user's sockets, a private location (sandbox-ai's
    own folders for them in XDG_STATE_HOME, where the wizard puts them, excepted) or a kernel file system: you
    decide, so it is given, with a warning (WARN, default: warner) for each."""
    path = Path(path).expanduser().resolve()
    check_socket_location(path, option, warn)
    check_kernel_mounts(path, option, warn=warn)
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state").expanduser().resolve()
    if not any(own in path.parents for own in (state / "sandbox-ai" / "logs", state / "sandbox-ai" / "vnc")):
        check_private_location(path, option, warn)


def default_log_dir(project):
    """Log directory the wizard uses for PROJECT: per project, also for equal directory names."""
    project = Path(project)
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    digest = hashlib.sha256(os.fsencode(str(project))).hexdigest()[:12]
    return state / "sandbox-ai" / "logs" / f"{project.name or 'root'}-{digest}"


# The kernel's own file systems (also read-only they hand out the host: /proc/PID/root, cgroup files, devices).
KERNEL_FILESYSTEMS = frozenset({"proc", "sysfs", "cgroup", "cgroup2", "devtmpfs", "devpts", "mqueue", "debugfs",
                                "tracefs", "securityfs", "bpf", "configfs", "fusectl", "pstore", "efivarfs",
                                "binfmt_misc", "hugetlbfs"})


_GNUPG_SOCKETS = {}


def gnupg_socket_dir():
    """The folder of GnuPG's sockets (gpg-agent's, its SSH agent's: `gpgconf --list-dirs socketdir`), or None (no
    gpgconf, no answer within 5 s). Asked once per HOME and GNUPGHOME."""
    key = (os.environ.get("HOME"), os.environ.get("GNUPGHOME"))
    if key not in _GNUPG_SOCKETS:
        found = None
        if shutil.which("gpgconf"):
            with contextlib.suppress(OSError, subprocess.SubprocessError, ValueError):
                result = subprocess.run(["gpgconf", "--list-dirs", "socketdir"], capture_output=True, text=True,
                                        timeout=5, stdin=subprocess.DEVNULL)
                line = result.stdout.strip().splitlines()[0] if result.returncode == 0 and result.stdout.strip() \
                    else ""
                # gpgconf escapes a few characters (%3a for ':' ...).
                line = urllib.parse.unquote(line)
                found = Path(line) if os.path.isabs(line) else None
        _GNUPG_SOCKETS[key] = found
    return _GNUPG_SOCKETS[key]


def socket_locations():
    """[(path, label)]: the folders that hold the user's sockets (XDG_RUNTIME_DIR, /run/user/UID: the session's bus,
    Podman's and systemd's sockets, GnuPG's agent there or in ~/.gnupg and GNUPGHOME; sandbox-ai's own: the runs'
    control sockets, wherever a run registers (runs_dir: also XDG_STATE_HOME's without XDG_RUNTIME_DIR, and the
    default place), and the shared SSH connections to your hosts, also where hosts.py keeps them without
    XDG_RUNTIME_DIR). A socket can be connected through a read-only mount too, so nothing given to a sandbox may be,
    hold or lie in one."""
    found = []
    if os.environ.get("XDG_RUNTIME_DIR"):
        found.append((Path(os.environ["XDG_RUNTIME_DIR"]), "XDG_RUNTIME_DIR (the user's sockets)"))
    found.append((Path(f"/run/user/{os.getuid()}"), "/run/user/UID (the user's sockets)"))
    # Where runs register their control sockets (net.run_dirs looks there too).
    found.append((runs_dir(), "sandbox-ai's runs (their control sockets)"))
    for state in dict.fromkeys([os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state"),
                                str(Path.home() / ".local/state")]):
        found.append((Path(state) / "sandbox-ai" / "runs", "sandbox-ai's runs (their control sockets)"))
    found.append((Path.home() / ".gnupg", "GnuPG's folder (gpg-agent's sockets, also its SSH agent)"))
    if os.path.isabs(os.environ.get("GNUPGHOME") or ""):
        found.append((Path(os.environ["GNUPGHOME"]), "GNUPGHOME (gpg-agent's sockets)"))
    if gnupg_socket_dir() is not None:
        found.append((gnupg_socket_dir(), "GnuPG's socket folder (gpgconf --list-dirs socketdir)"))
    found.append((Path.home() / "Library" / "Caches" / "sandbox-ai", "sandbox-ai's SSH connections (macOS)"))
    for temporary in {os.environ.get("TMPDIR") or "/tmp", "/tmp"}:
        found.append((Path(temporary) / f"sandbox-ai-{os.getuid()}", "sandbox-ai's SSH connections"))
    # (where they go when another user made sandbox-ai-UID first: hosts.temp_root)
    cache = os.environ.get("XDG_CACHE_HOME") or ""
    found.append((Path(cache if os.path.isabs(cache) else Path.home() / ".cache") / "sandbox-ai" / "run",
                  "sandbox-ai's SSH connections and sockets"))
    result = []
    for path, label in found:
        try:
            result.append((Path(os.path.normpath(path.expanduser().absolute())).resolve(), label))
        except (OSError, RuntimeError):
            continue
    return list(dict.fromkeys(result))


def check_socket_location(path, option, warn=None):
    """A host PATH (resolved) given to a sandbox, read-only or not, that is, holds or lies in a folder of the user's
    sockets (socket_locations): you decide, so it is given, with a warning (WARN, default: warner) - a socket there
    reaches what runs as you, even through a read-only mount. The warning, or None."""
    path = Path(path)
    for folder, label in socket_locations():
        if path == folder or folder in path.parents or path in folder.parents and path != Path("/"):
            text = (f"{option} {path} {'lies in' if folder in path.parents else 'is or holds'} {folder}, {label}: "
                    "the agent can connect to a socket there and reach what runs as you (also on your other hosts: "
                    "commands, keys, the session's bus), even through a read-only mount - "
                    f"{SAFER_READ_ONLY} for its files, not for its sockets")
            warner(warn)(text)
            return text
    return None


def kernel_mounts_below(path, mountinfo=Path("/proc/self/mountinfo")):
    """[(mount point, file system type)] of the kernel's own file systems (KERNEL_FILESYSTEMS) at or below PATH
    (resolved) in this mount namespace: Podman's and Bubblewrap's binds are recursive, so a procfs, sysfs or cgroup
    mounted below a workspace (a chroot, a build root) would reach the agent. An unreadable table: [] (the start
    goes on as before; the live add refuses on its own)."""
    try:
        text = Path(mountinfo).read_text(errors="replace")
    except OSError:
        return []
    prefix = str(path).rstrip("/") + "/"
    found = []
    for line in text.splitlines():
        head, separator, tail = line.partition(" - ")
        fields, kind = head.split(), tail.split()[:1]
        if not separator or len(fields) < 5 or not kind or kind[0] not in KERNEL_FILESYSTEMS:
            continue
        point = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), fields[4])
        if point == str(path) or point.startswith(prefix):
            found.append((point, kind[0]))
    return found


def kernel_mount_holding(path, mountinfo=Path("/proc/self/mountinfo")):
    """(mount point, file system type) of the kernel's own file system (KERNEL_FILESYSTEMS) that PATH (resolved)
    lies in, by the mount table of this namespace, else None: the mount with the longest mount point that is PATH or
    one of its parents (the last such line on equal points: an overmount lies on top). A kernel file system mounted
    on a shorter one of them later in the table may hide that mount: it counts as well (refused rather than
    guessed). A procfs at /mnt/chroot/proc hands out /proc/PID/root also to a workspace /mnt/chroot/proc/1, which
    kernel_mounts_below does not see. An unreadable table: None (as kernel_mounts_below)."""
    try:
        text = Path(mountinfo).read_text(errors="replace")
    except OSError:
        return None
    target = str(path).rstrip("/") or "/"
    matches = []
    for line in text.splitlines():
        head, separator, tail = line.partition(" - ")
        fields, kind = head.split(), tail.split()[:1]
        if not separator or len(fields) < 5 or not kind:
            continue
        point = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), fields[4]).rstrip("/") or "/"
        if point == "/" or target == point or target.startswith(point + "/"):
            matches.append((point, kind[0]))
    if not matches:
        return None
    longest = max(len(point) for point, _ in matches)
    index = max(i for i, (point, _) in enumerate(matches) if len(point) == longest)
    for point, kind in [matches[index]] + matches[index + 1:]:
        if kind in KERNEL_FILESYSTEMS:
            return point, kind
    return None


# The kernel's and the devices' trees: what a sandbox given them gets, said whatever file system is mounted there.
KERNEL_TREES = ((Path("/proc"), "the host's processes (/proc/PID/root reaches every file of theirs, /proc/PID/environ "
                                "their tokens)"),
                (Path("/sys"), "the kernel's and the devices' settings"),
                (DEV, "the host's devices"))
ENGINE_BIND = ("if Podman or Bubblewrap cannot bind it, the start fails with the engine's own message (it cannot be "
               "given then)")


def check_kernel_mounts(path, option, mountinfo=Path("/proc/self/mountinfo"), warn=None):
    """A host PATH (resolved) given to a sandbox that is, lies in or holds the kernel's and the devices' trees
    (KERNEL_TREES), lies in a file system of the kernel's own (kernel_mount_holding) or holds one
    (kernel_mounts_below): you decide, so it is given, with a warning (WARN, default: warner) of what the sandbox
    gets with it - read-only too - and that the engine may not be able to bind it. The warning, or None."""
    say = warner(warn)
    path = Path(path)
    for tree, what in KERNEL_TREES:
        if path == tree or tree in path.parents or path in tree.parents:
            where = "lies in" if tree in path.parents else "is" if path == tree else "holds"
            text = (f"{option} {path} {where} {tree}, the kernel's and the devices' tree: the agent gets {what} with "
                    f"it, even read-only; {SAFER_READ_ONLY} all the same, --device gives a single device; "
                    f"{ENGINE_BIND}")
            say(text)
            return text
    holding = kernel_mount_holding(path, mountinfo)
    if holding:
        text = (f"{option} {path} lies in {holding[0]}, a file system of the kernel's own ({holding[1]}): the agent "
                f"gets the host's processes, devices or control files with it, even read-only; {SAFER_READ_ONLY} all "
                f"the same; {ENGINE_BIND}")
        say(text)
        return text
    found = kernel_mounts_below(path, mountinfo)
    if found:
        shown = ", ".join(f"{point} ({kind})" for point, kind in found[:5]) + (" ..." if len(found) > 5 else "")
        text = (f"{option} {path} holds file systems of the kernel's own: {shown}; the agent gets them with it (the "
                "mounts are recursive): the host's processes, devices or control files, even read-only; "
                f"{SAFER_READ_ONLY} all the same; {ENGINE_BIND}")
        say(text)
        return text
    return None


def check_workspace_scope(workspace, own=(), warn=None, refused=()):
    """A workspace (a folder, or a single file added during the run) that hands the agent the launcher itself or the
    host user's world - the root directory, HOME, the temporary directory, XDG_RUNTIME_DIR, the launcher's tree
    (launcher_trees: anything at, below or above it), the kernel's trees, a folder of sockets, sandbox-ai's own
    folders (OWN: those of the internal start this is; REFUSED: further ones a start recorded), a private location:
    you decide, so it is given, with a warning (WARN, default: warner) for each risk that names it.
    [warning] of what was said."""
    workspace, said = Path(workspace), []

    def say(text):
        said.append(text)
        warner(warn)(text)
    everything = ("the agent can change your shell start files, credentials and sandbox-ai's trust store: "
                  f"everything you can do on this host; {SAFER_READ_ONLY}, though it still reads all of it (keys, "
                  "tokens)")
    risky = {Path("/"): ("the root directory", everything), Path.home().resolve(): ("your HOME directory", everything),
             Path(tempfile.gettempdir()).resolve(): (
                 "the temporary directory", "the agent sees and can change what your other programs keep there "
                 f"(their sockets, lock files, downloads, other users' files); {SAFER_READ_ONLY}")}
    if os.environ.get("XDG_RUNTIME_DIR"):
        risky.setdefault(Path(os.environ["XDG_RUNTIME_DIR"]).resolve(), (
            "XDG_RUNTIME_DIR", "the agent can connect to the sockets of your session there (its bus, Podman's, "
                               "gpg-agent's, your SSH connections) and run what they run as you, even through a "
                               f"read-only mount; {SAFER_READ_ONLY} for its files, not for its sockets"))
    for path, (label, risk) in risky.items():
        if workspace == path or workspace in path.parents:
            say(f"Workspace {workspace} {'is' if workspace == path else 'contains'} {label}: {risk}")
    check_given_path(workspace, "Workspace", True, own, say, refused)
    return said


def host_sources(a):
    """[(host path, label)]: every host path the launcher reads, mounts or writes back to that must lie outside the
    trees the agent can write (exposed_trees). Recorded in run.json, so that a workspace added during the run
    (sandbox-ai workspace add) is held to them as well."""
    found = []
    if a.copy_auth or auth_mode(a) == "auto":
        # CODEX_HOME, CLAUDE_CONFIG_DIR or XDG_* inside a workspace would let the agent plant a
        # symlink there that we would follow; Claude's file is also the write-back target.
        for source in auth_source_candidates(a.agent):
            found.append((source, "Credential file (from CODEX_HOME, CLAUDE_CONFIG_DIR or XDG_DATA_HOME)"))
    if a.agent == "opencode":
        found.append((opencode_catalog(), "OpenCode model catalog (from XDG_CACHE_HOME)"))
    for path, option in [(a.local_config, "--local-config"), (a.auth_file, "--auth-file"),
                         (a.import_codex_auth, "--import-codex-auth")]:
        if path:
            found.append((path, option))
    for value in a.git_token_file:
        # A token file the agent could replace would hand it any host file as a "token".
        found.append((git_token_credential(value, "file")["file"], "--git-token-file"))
    if a.git_credentials:
        found.append((a.git_credentials, "--git-credentials"))
    # The CA files of --upstream-ca (and your defaults' upstream_ca): read at every start, and what the proxy then trusts for
    # the host named - a file the agent could write would let it choose the CA its host's certificate is checked against.
    found += [(path, "--upstream-ca") for path in upstream_ca_paths(a)]
    # The control socket and the approvals live there; the agent must not reach them through a mount.
    found.append((runs_dir(), "The run directory (XDG_RUNTIME_DIR, else XDG_STATE_HOME)"))
    if privacy_rules_dir(a):
        # The agent must neither read the rules (they name what is private) nor change them.
        found.append(privacy_rules_choice(a))
    # Rules the agent could rewrite would be no rules (and it should not learn them either).
    found.append((user_rules_file(), "Your rules (XDG_CONFIG_HOME)"))
    # The preset this start comes from (--preset): an agent must not write what it is started with.
    preset = _presets_module.LOADED if _presets_module is not None else None
    if preset and preset.get("_origin") != "built-in":
        found.append((preset["_path"], f"The preset {preset.get('id')} ({preset['_origin']})"))
    for path in a.rules:
        found.append((path, "--rules"))
    # What the agent is told (--instructions FILE: the command line's, the project file's, a preset's, your defaults'): a
    # file it could rewrite is a system prompt it could choose for its next start. (A library prompt is no file.)
    told = getattr(a, "instructions_doc", None)
    if told and told.get("id") is None and told.get("source"):
        found.append((told["source"], "--instructions"))
    for value in a.copy:
        if ":" in value:
            found.append((value.rsplit(":", 1)[0], "--copy"))
    if kits_apply(a):
        kits = load_kits_module()
        for label, path in kits.sources(a):
            found.append((path, f"Kit ({label})"))
        for value in dict.fromkeys(a.kit_dir):  # the folder given, also beside its AGENT/ (held both ways)
            found.append((Path(os.path.normpath(Path(value).expanduser().absolute())), "--kit-dir"))
        # Approvals the agent could write would be no approvals.
        found.append((kits.trust_file(), "Approved kit hooks (XDG_CONFIG_HOME)"))
        if not a.no_default_kit:
            found.append((kits.default_home(a.agent), "Default kit"))
        if not a.no_memory:
            found.append((kits.memory_store(a.workspaces[0], a.agent, memory_scope(a)), "Project memory"))
        if a.agent == "claude" and not a.no_plugins:
            found.append((kits.plugin_store("claude"), "Plugin store"))
    return found


def host_stores(a, own=None):
    """[(path, label)] of the stores no agent-writable tree may lie in either, whatever this start's agent and
    options (every sandbox reads them, or the next start of another agent does): the default kits of every agent,
    the kits directory, the project memory and the plugin store. The plugin installer's own start (own_folders: its
    HOME is the plugin store) is the store's only writer."""
    kits = load_kits_module()
    own = own_folders(a) if own is None else own
    stores = [(kits.default_home(agent), f"the default kit of {agent}") for agent in kits.AGENTS]
    stores += [(kits.kits_dir(), "the kits directory"), (kits.state_root() / "memory", "the project memory")]
    for agent in kits.AGENTS:
        store = kits.plugin_store(agent)
        with contextlib.suppress(OSError, RuntimeError):
            if store.expanduser().resolve() in own:
                continue
        stores.append((store, "the plugin store"))
    return stores


def check_stores(trees, stores, warn=None):
    """A workspace, rw mount or --state-dir you chose (TREES) inside a store or kit (STORES: [(path, label)]): given,
    with a warning (WARN, default: warner) - the agent can change what every sandbox gets from it (or what its own
    next run reads back). [warning] of what was said."""
    said = []
    if not trees:
        return said
    # (each store is made absolute and resolved once, not once for every tree: resolve walks the path with lstat)
    named = []
    for path, label in stores:
        path = Path(os.path.normpath(Path(path).expanduser().absolute()))
        named.append((path, label, path.resolve()))
    for tree in trees:
        for path, label, resolved in named:
            if tree == path or path in tree.parents or tree == resolved or resolved in tree.parents:
                text = (f"{tree} lies inside {label} ({path}): the agent can change what every sandbox gets from it "
                        f"(and what its own next run reads back); {SAFER_READ_ONLY}, or choose another directory")
                said.append(text)
                warner(warn)(text)
    return said


def check_held_both_ways(trees, path, label, warn=None):
    """An agent-writable tree of TREES that lies inside the host path PATH the launcher reads (LABEL: what it is;
    --privacy-rules, a kit's folder): given, with a warning (WARN, default: warner) - the agent can change what the
    launcher reads there (check_host_source says the other way round, PATH inside a tree). The warning, or None."""
    literal = Path(os.path.normpath(Path(path).expanduser().absolute()))
    for held in dict.fromkeys([literal, literal.resolve()]):
        for tree in trees:
            if held in Path(tree).parents:
                text = (f"{tree} lies inside {path} ({label}), which the launcher reads: the agent can change what "
                        f"it reads there; {SAFER_READ_ONLY}, or choose a directory beside it")
                warner(warn)(text)
                return text
    return None


def check_copy_source(value, own=(), warn=None):
    """A --copy SRC:DEST whose source is read into the sandbox HOME: as a mount of it, a file of the kernel's own file
    systems (/proc/self/environ: the launcher's own environment, the host's tokens with it), of sandbox-ai's own
    folders (its secret store, logins and approvals: else a secret reaches the agent only as a placeholder the proxy
    fills in) or of a private location (keys, credentials, settings that run as you) is copied with a warning (WARN,
    default: warner). A login copied in on purpose (copies_credential: --copy of a login file, the manual auth mode)
    is the auth choice's, not warned about again. The first warning, or None."""
    if ":" not in value or copies_credential(value):
        return None
    try:
        path = Path(value.rsplit(":", 1)[0]).expanduser().resolve()
    except (OSError, RuntimeError):
        return None  # (copy_private says what is wrong with it)
    return check_kernel_mounts(path, "--copy", warn=warn) or check_private_location(path, "--copy", warn, own)


def private_source(option, source):
    """Why the host path SOURCE that OPTION (--copy, --mount) of a preset passed on names is not for that preset to
    give a sandbox: it is, holds or lies in a private location (keys, logins, credentials, settings that run as you:
    check_private_location's warning), sandbox-ai's own folders or a file system of the kernel's own. None
    otherwise (also when it cannot be resolved: the start says what is wrong with it)."""
    try:
        path = Path(source).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    quiet = lambda _text: None  # noqa: E731 - (what would be said is the preset's refusal)
    return check_kernel_mounts(path, option, warn=quiet) or check_private_location(path, option, warn=quiet)


def check_host_sources(a):
    """Every host path the launcher reads, mounts or writes back to lies outside agent-writable trees."""
    for path, label in host_sources(a):
        check_host_source(a, path, label)
        if label != "--copy":  # a copy goes into the sandbox only; what the launcher reads for itself is held both ways
            check_held_both_ways(exposed_trees(a), path, label)
    own = own_folders(a)  # (once for this function: host_stores, and the mounts below, read it)
    check_stores(exposed_trees(a), host_stores(a, own))
    check_rules_readable(a)
    workspaces = [Path(w).expanduser().resolve() for w in a.workspaces]
    state = [a.state_dir.expanduser().resolve()] if a.state_dir else []
    mounts = [(value, *parse_mount(value)) for value in a.mount]
    for value, src, _, _ in mounts:
        # Visible through a workspace or another rw mount, it could become a symlink anywhere.
        others = [Path(o_src) for o_value, o_src, _, mode in mounts if mode == "rw" and o_value != value]
        check_host_source(a, src, "--mount", workspaces + state + others)
    if a.state_dir:
        check_host_source(a, a.state_dir, "--state-dir",
                          workspaces + [Path(src) for _, src, _, _ in mounts])
    # The agent could replace a directory on the way to a workspace with a symlink, so that the
    # next run mounts any host directory read-write.
    rw = [Path(src) for _, src, _, mode in mounts if mode == "rw"]
    for workspace in a.workspaces:
        check_host_source(a, workspace, "--workspace", state + rw)
    # The same for every other host path: a symlink planted in an earlier run, or a private location.
    before = exposed_before()
    check_host_source(a, exposed_registry(), "The registry of exposed directories (XDG_STATE_HOME)")
    for value, src, _, mode in mounts:
        check_planted(value.rsplit(":", 2)[0], "--mount", before)
        # Read-only too: a socket can be connected through it, a kernel file system read, sandbox-ai's own folders
        # read (its logins, the approvals) and a private location's keys.
        check_given_path(Path(src).resolve(), "--mount", mode == "rw", own)
    for value in a.copy:
        check_copy_source(value, own)
    if a.state_dir:
        check_planted(a.state_dir, "--state-dir", before)
        check_given_path(a.state_dir.expanduser().resolve(), "--state-dir", True, own)
        # What the start refuses of it, said before anything is made (a dry run passed a folder of mode 0755 - mkdir's
        # - and the start refused it once its session was made, with no way on: review 0.2.92 launcher r1).
        home = a.state_dir.expanduser().absolute()
        if home.is_symlink():
            raise ValueError("--state-dir must not be a symlink")
        if home.exists() and not home.is_dir():
            raise ValueError(f"--state-dir {printable(str(home))} is not a folder")
        if home.is_dir() and home.stat().st_uid != os.getuid():
            raise ValueError(f"--state-dir {printable(str(home))} must be owned by you and have mode 0700 (it "
                             "belongs to another user): give a folder of yours")
        if home.is_dir() and stat.S_IMODE(home.stat().st_mode) != 0o700:
            missing = (f"--state-dir {printable(str(home))} must be owned by you and have mode 0700 (it has "
                       f"{stat.S_IMODE(home.stat().st_mode):o}): the agent's HOME is yours alone")
            raise FIXES.Missing(missing, [FIXES.fix("folder", str(home), missing, "make it private (chmod 700)",
                                                    [["chmod", "700", "--", str(home)]], duration="seconds")])
    for path, option in [(a.log_dir, "--log-dir"), (a.gui_vnc, "--gui-vnc")]:
        if path:
            check_planted(path, option, before)
            check_output_dir(path, option)
            if Path(path).expanduser().exists() and not Path(path).expanduser().is_dir():  # (the start: Errno 17)
                raise ValueError(f"{option} {printable(str(Path(path).expanduser()))} is not a folder")
    if a.kit_dir:
        writable = [tree for tree, _ in sandbox_writable(a)]  # also the running sandboxes' and kept sessions'
        for value in a.kit_dir:
            check_planted(value, "--kit-dir", writable)
    # An MCP image server mounts its folders again for every connection: the agent must not be able to swap
    # one of them for a link, through a workspace or rw mount that holds it.
    # (Each connection checks that the folder is still the one it was: one swapped for a link is refused then.)
    for host in image_mount_hosts(getattr(a, "project_document", None)):
        for tree in exposed_trees(a):
            if tree in host.parents:
                warner()(f"{tree} contains {host}, a folder an MCP image server mounts (see "
                         f"{Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')}/sandbox-ai/mcp.json): "
                         "the agent can change what the server keeps there, or replace the folder with a link (the "
                         f"server's next connection is refused then); {SAFER_READ_ONLY}, or use a workspace beside it")
    # The same for the folders this start gives its MCP servers (--mcp-mount).
    if getattr(a, "mcp_mount", None):
        for host in load_mcp_module().start_mount_hosts(a):
            for tree in exposed_trees(a):
                if tree in host.parents:
                    warner()(f"--mcp-mount: {host} lies in {tree}, which the agent can write: it can change what the "
                             "MCP server keeps there behind its back, or replace the folder with a link (the "
                             f"server's next connection is refused then); {SAFER_READ_ONLY}, or keep the server's "
                             "folder outside the workspace (e.g. ~/brains/PROJECT)")


def say_workspaces_exist(existing, environ=None):
    """The workspaces EXISTING already at this start, said once: one line for one, one summary line for several - and
    nothing at a resume (RESUMED_START set by sessions.launch: a kept session's folders exist; that is expected)."""
    if not existing or (environ if environ is not None else os.environ).get(RESUMED_START):
        return
    if len(existing) == 1:
        print(f"agent-sandbox: warning: workspace exists already; using it: {existing[0]}", file=sys.stderr)
    else:
        print(f"agent-sandbox: warning: {len(existing)} workspaces exist already; using them", file=sys.stderr)


RESUMED_START = "SANDBOX_AI_RESUMED_START"  # set by sessions.launch for the restart of a kept session


def prepare_workspace(path, warn=True, say=True):
    """Create the workspace PATH (with the folders above it), said; an existing one is used, with a warning unless
    WARN is false (a folder sandbox-ai made for this very start, such as the plugin installer's work folder; None: not
    said here, the caller says it: say_workspaces_exist); True when it existed; SAY:
    that it was made is said on stderr. What
    keeps it from being made is said in words (a ValueError), never as a bare errno."""
    workspace = Path(path)
    try:
        workspace.mkdir(parents=True)
    except FileExistsError:
        if not workspace.is_dir():
            raise ValueError(f"Workspace path exists but is not a directory: {workspace}") from None
        if warn is True:
            print(f"agent-sandbox: warning: workspace exists already; using it: {workspace}", file=sys.stderr)
        return True  # (existed: the caller may say them together, say_workspaces_exist)
    except PermissionError as exc:
        raise ValueError(f"Workspace {printable(str(workspace))} cannot be created: "
                         f"{printable(str(exc.filename or workspace))} is not writable for you") from None
    except NotADirectoryError:
        blocking = next((part for part in workspace.parents if part.exists() and not part.is_dir()), workspace.parent)
        raise ValueError(f"Workspace {printable(str(workspace))} cannot be created: {printable(str(blocking))} is a "
                         "file, not a folder") from None
    except OSError as exc:
        raise ValueError(f"Workspace {printable(str(workspace))} cannot be created: "
                         f"{printable(exc.strerror or str(exc))}") from None
    if say:
        print(f"agent-sandbox: created the workspace {printable(str(workspace))} (it was not there)", file=sys.stderr)


def check_new_workspace(value, own=(), warn=None):
    """The folder VALUE named as a workspace that may not be there yet, checked as a start checks a workspace
    (validate): resolved, or a ValueError with the reason - a dangling link or one an agent planted in its path, a
    file in its way, a folder that cannot be made here. A risk you chose (the root, HOME, the temporary directory,
    XDG_RUNTIME_DIR, the kernel's trees, sandbox-ai's own tree or folders) is said with WARN (default: warner), never
    refused. Nothing is made (create_workspace makes it)."""
    source = Path(value).expanduser().absolute()
    if any(c in str(source) for c in (",", "\n", "\r")):
        raise ValueError("Workspace must be a directory without commas/control characters")
    if any(path.is_symlink() and not path.exists() for path in (source, *source.parents)):
        raise ValueError(f"Workspace path contains a dangling symlink: {printable(str(source))}")
    workspace = source.resolve(strict=False)
    check_planted(source, "Workspace", exposed_before())
    if workspace.exists() and not workspace.is_dir():
        raise ValueError(f"Workspace {printable(str(workspace))} is a file, not a folder")
    check_workspace_creatable(workspace)
    check_workspace_scope(workspace, own, warn)
    return workspace


def create_workspace(value, warn=None):
    """Make the folder VALUE (with the folders above it) that a start names as its workspace or project folder - the
    app's Create now, and its Start and Apply after a yes: checked first as a start checks it (check_new_workspace),
    so it is refused with the reason where a start would refuse it, and a risk a start would say is said with WARN
    (the app shows it). Returns the folder (one that is there is used as it is)."""
    workspace = check_new_workspace(value, warn=warn)
    prepare_workspace(workspace, warn=False, say=False)  # (the app says what it made)
    return workspace


_name_lookup_module = None


def load_name_lookup_module():
    """name_lookup.py: the lookup of allowed host names, each answered by itself (also the lookup container's text)."""
    global _name_lookup_module
    if _name_lookup_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_name_lookup", HERE / "name_lookup.py")
        with LOADING:
            if _name_lookup_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _name_lookup_module = loaded
    return _name_lookup_module


class Unresolved(ValueError):
    """Allowed names of a lookup that did not resolve: FOUND {name: [addresses]} of those that did, FAILED {name:
    {"error": name_lookup's code, "text": its words}}, WHERE they were looked up ("on this host", "in Podman's
    network", "through the VPN"). The start decides by the kind of each name (unresolved_names): it is no failure of
    the whole lookup."""

    def __init__(self, found, failed, where):
        self.found, self.failed, self.where = dict(found), dict(failed), where
        super().__init__(unresolved_text(self.failed, len(self.found) + len(self.failed), where))


def unresolved_text(failed, total, where):
    """FAILED's names in words: "Cannot resolve allowed host NAME in Podman's network: no answer from the resolver"
    for one, "N of TOTAL allowed names do not resolve ...: a (...), b (...)" for more."""
    items = sorted(failed.items())
    if len(items) == 1:
        name, value = items[0]
        return f"Cannot resolve allowed host {printable(name)} {where}: {printable(value.get('text') or '?')}"
    return (f"{len(items)} of {total} allowed names do not resolve {where}: "
            + ", ".join(f"{printable(name)} ({printable(value.get('text') or '?')})" for name, value in items[:8])
            + (f" and {len(items) - 8} more" if len(items) > 8 else ""))


def checked_answer(answer, names, where):
    """name_lookup's ANSWER for NAMES checked: each name there, each address one; {name: [addresses]} when every
    name resolved, else Unresolved. A ValueError for an answer that is not one (a lookup of an older shape, a list
    for a name: [] means no address)."""
    if not isinstance(answer, dict) or not set(names) <= set(answer):
        raise ValueError(f"the lookup {where} returned an incomplete host list")
    found, failed = {}, {}
    for name in names:
        value = answer[name]
        if isinstance(value, list) and value:
            found[name] = sorted({str(ipaddress.ip_address(addr)) for addr in value})
        elif isinstance(value, list):
            failed[name] = load_name_lookup_module().failure("no_address")
        elif isinstance(value, dict) and isinstance(value.get("error"), str):
            code = value["error"] if value["error"] in load_name_lookup_module().WORDS else "failed"
            failed[name] = {"error": code, "text": str(value.get("text") or load_name_lookup_module().WORDS[code])[:300]}
        else:
            raise ValueError(f"the lookup {where} returned no addresses for {name}")
    if failed:
        raise Unresolved(found, failed, where)
    return found


def resolve_hosts(hosts):
    """{name: [addresses]} of HOSTS as this host's resolver gives them (Bubblewrap: the sandbox's network is this
    host's), each name answered by itself (name_lookup.look_up: tried again when the resolver did not answer, in
    parallel, bounded); Unresolved when one does not resolve."""
    if not hosts:
        return {}
    names = list(dict.fromkeys(hosts))
    return checked_answer(load_name_lookup_module().look_up(names), names, "on this host")


def hosts_file(hosts, own=()):
    """The sandbox's /etc/hosts: localhost, the sandbox's own host names OWN (the pod's, Bubblewrap's agent-sandbox)
    on the loopback addresses - git, sudo, hostname -f look their own name up; without it the lookup went to the DNS
    stub and was refused and logged as a name outside the allowed hosts - then the pinned HOSTS."""
    names = " ".join(["localhost", *dict.fromkeys(n for n in own if n and n != "localhost")])
    return f"127.0.0.1 {names}\n::1 {names}\n" + "".join(
        f"{addr} {name}\n" for name, addresses in hosts.items() for addr in addresses)


def own_host_names(a):
    """The host names the sandbox of A may call itself: its pod's (Podman gives a pod's containers the pod's name
    as host name), agent-sandbox (Bubblewrap's) and the names of its services."""
    names = ["agent-sandbox"]
    if getattr(a, "run_id", None) or getattr(a, "vpn_pod", None) or getattr(a, "pod_name", None):
        names.append(pod_name(a))
    # The services beside it (--service) share its network namespace: each one's name is the loopback too
    # (adb connect android-emulator:5555, psql -h db), as localhost:PORT is.
    names += [str(service.get("name")) for service in getattr(a, "services", None) or []]
    return [name for name in names if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}", name or "")]


def podman_command(a, *args):
    return ["podman", *(["--remote", "--url", a.podman_url] if a.podman_url else []), *args]


PODMAN_HINTS = (
    # (a pattern in Podman's message, lower case; what helps), the first that matches. The message is read without
    # Podman's WARN lines (without a user session four of them come first, whatever the error).
    (r"image not known|no such image|image not found", "the image is not built on this host: sandbox-ai build {agent}"),
    # (before the runtime directory's: "mkdir /run/user/UID/...: no space left on device" - it is there, but full)
    (r"no space left on device|disk quota exceeded",
     "a file system Podman writes is full - its image store (podman info --format '{{{{.Store.GraphRoot}}}}'), its run "
     "directory (RunRoot, under XDG_RUNTIME_DIR: mostly a small tmpfs) or /tmp - or out of inodes: df -h and df -i "
     "show which; free space there (sandbox-ai gc removes what sandbox-ai left over), then start again"),
    (r"insufficient uids|insufficient gids",
     "the image uses higher IDs than /etc/subuid and /etc/subgid delegate (65536 cover every image); "
     "sandbox-ai doctor says how to get more"),
    (r"write to [ug]id_map failed",
     "the delegated IDs cannot be mapped: in an unprivileged container (LXC, Proxmox pct) they must lie within its "
     "own IDs, on a host newuidmap needs its setuid bit or file capabilities; sandbox-ai doctor says which"),
    (r"cannot re-exec process to join the existing user namespace|pause process",
     "a Podman process of an earlier session is in the way: podman system migrate"),
    (r"/dev/net/tun",
     "pasta needs /dev/net/tun, which this system lacks: in an LXC or Proxmox container its host passes it in "
     "(lxc.cgroup2.devices.allow: c 10:200 rwm and lxc.mount.entry: /dev/net/tun dev/net/tun none bind,create=file "
     "in /etc/pve/lxc/ID.conf, restart it); on a host: sudo modprobe tun"),
    (r"could not find pasta|pasta.{0,40}(not found|no such file)|executable file not found",
     "the network needs pasta: install the package passt (Podman 4.4 or newer)"),
    (r"\bpasta\b|\bpasst\b", "pasta could not set up the network (its message above says why); sandbox-ai doctor "
                             "checks pasta and /dev/net/tun"),
    (r"newuidmap|newgidmap|subuid|subgid|cannot set up namespace|user namespace",
     "rootless Podman needs subordinate IDs: sandbox-ai doctor says which and how"),
    (r"xdg_runtime_dir|runtime directory|/run/user",
     "Podman has no runtime directory: log in by ssh or on the desktop (not with su or sudo), or run: loginctl "
     "enable-linger"),
    (r"cgroup", "Podman cannot use cgroups here: loginctl enable-linger (a systemd user session), or "
                "cgroup_manager = \"cgroupfs\" in ~/.config/containers/containers.conf"),
)
PODMAN_WARNING = RUNTIME.LazyRegex(r"^(WARN\[\d+\]|time=\"[^\"]*\" level=warning)")


TRACEBACK_FILE = RUNTIME.LazyRegex(r'^\s+File "[^"]*", line \d+')


def without_traceback(lines):
    """LINES without a Python traceback's frames ("Traceback (most recent call last):", each '  File "...", line N'
    with its code line): what a human reads keeps the exception's own last line ("socket.gaierror: [Errno -3] ...")
    and everything else as it was. The whole traceback belongs in launcher.log, never in a message."""
    kept, skip = [], False
    for line in lines:
        if line.strip() == "Traceback (most recent call last):" or line.lstrip().startswith(
                "During handling of the above exception") or line.lstrip().startswith(
                "The above exception was the direct cause"):
            skip = False
            continue
        if TRACEBACK_FILE.match(line):
            skip = True  # its code line follows, deeper indented
            continue
        if skip and line.startswith("    "):
            skip = False
            continue
        skip = False
        if line.strip() and set(line.strip()) <= set("^~ "):
            continue  # Python 3.11's markers under a code line
        kept.append(line)
    return kept


IMAGE_MISSING = PODMAN_HINTS[0][0]


def podman_hint(a, message):
    """What helps with Podman's MESSAGE (PODMAN_HINTS, formatted: as typed), else None. A missing image names the
    build of the image Podman named, else of the start's own (A.image: the team's, a variant's, an --image) - never
    the lead agent's build for another image."""
    found = next(((pattern, hint) for pattern, hint in PODMAN_HINTS if re.search(pattern, message.lower())), None)
    if found is None:
        return None
    if found[0] == IMAGE_MISSING:
        named = re.search(r"(?:^|\s)(?!Error:)(\S+): image not known", message)  # (Podman's own "Error:" is no image)
        image = named.group(1) if named else getattr(a, "image", None) or f"localhost/{a.agent}-sandbox:latest"
        return f"{IMAGE_HINT}{image_fix(a, a.agent, image)}"
    return found[1].format(agent=getattr(a, "agent", ""))


def podman_fixes(a, message):
    """The fixes (fixes.py) for the cause Podman's MESSAGE names where a command lifts it (PODMAN_HINTS' own, as the
    doctor's fixes are built): pasta's package and `modprobe tun` (root's: shown), Podman's migrate and the user
    session's linger (run when chosen), the doctor for what only it can say. [] for any other failure. The start,
    the app and the web offer them instead of a hint to read (dead-end audit sweep, S31)."""
    hint = podman_hint(a, message) or DOCTOR_HINT
    lacking = "Podman failed before the sandbox started" if hint == DOCTOR_HINT else \
        hint.split(": ")[0].split(" (")[0] or "Podman failed"
    if hint.startswith(IMAGE_HINT):  # (an image Podman named that is not there: built or pulled, as a start's own)
        named = re.search(r"(?:^|\s)(?!Error:)(\S+): image not known", message)
        image = named.group(1) if named else getattr(a, "image", None) or f"localhost/{a.agent}-sandbox:latest"
        return [image_fix_item(a, a.agent, image)]
    if "install the package passt" in hint:
        return [FIXES.tool_fix(["pasta"], missing="pasta, which Podman's network needs, is not installed")]
    if "sudo modprobe tun" in hint:
        return [FIXES.fix("host", "tun", "pasta needs /dev/net/tun, which this system lacks", "load the tun module",
                          [["sudo", "modprobe", "tun"]],
                          manual=FIXES.ROOT_WHY)]
    if "podman system migrate" in hint:
        return [FIXES.fix("host", "podman-migrate", lacking, "let Podman take it over",
                          [podman_command(a, "system", "migrate")], duration="seconds")]
    if "loginctl enable-linger" in hint:
        return [FIXES.fix("host", "linger", lacking, "keep your user session (systemd) when you log out",
                          [["loginctl", "enable-linger"]], duration="seconds")]
    if "no space left" in message.lower() or "disk quota exceeded" in message.lower():
        # (a full disk: what can be freed listed with its sizes and freed where chosen - not a line to read)
        return [FIXES.fix("host", "disk-full", "a file system Podman writes is full",
                          "see what can be freed here, and free it", [["sandbox-ai", "gc", "--check"]],
                          terminal=True)]
    if "sandbox-ai doctor" in hint:
        return [doctor_fix(lacking)]
    return []


DOCTOR_HINT = "check the host with: sandbox-ai doctor"  # (what helps when Podman's message names no cause it knows)
IMAGE_HINT = "the image is not built on this host: "  # (podman_hint's words for an image Podman does not have)


def doctor_fix(lacking):
    """The fix for what only the doctor can name (LACKING, in words: Podman did not answer as it should, no DNS where
    the start looked): `sandbox-ai doctor` on this terminal - it says what this host lacks and offers each fix."""
    return FIXES.fix("host", "doctor", lacking, "let the doctor say what this host lacks, and fix it",
                     [["sandbox-ai", "doctor"]], terminal=True)


def doctor_refusal(text, lacking):
    """A ValueError of TEXT whose fix is the doctor's (doctor_fix, LACKING): offered by the start, not a line to copy."""
    return FIXES.Missing(text, [doctor_fix(lacking)])


def podman_refusal(a, exc):
    """The ValueError of a start whose first Podman command failed (EXC): podman_failure's words, with podman_fixes
    for the cause it names."""
    error = ValueError(podman_failure(a, exc))
    with contextlib.suppress(Exception):
        lines = [line for line in without_traceback((exc.stderr or exc.stdout or "").strip().splitlines())
                 if line.strip() and not PODMAN_WARNING.match(line.strip())]
        fixes = podman_fixes(a, printable("\n".join(lines[-6:])))
        if fixes:
            error.fixes = fixes
    return error


def podman_failure(a, exc):
    """What the human reads when the first Podman command of a start failed: who failed (125: Podman itself;
    126, 127: a program, pasta or the image's python3, could not be run or found; else the lookup inside the
    image), the end of the message without Podman's warnings (printable), and what helps when it names a known
    cause."""
    lines = [line for line in without_traceback((exc.stderr or exc.stdout or "").strip().splitlines())
             if line.strip() and not PODMAN_WARNING.match(line.strip())]
    message = printable("\n".join(lines[-6:]))
    hint = podman_hint(a, message) or DOCTOR_HINT
    # 126 and 127: a program Podman needs did not start (pasta for the network, or the image's python3): missing,
    # or failing at once (pasta without /dev/net/tun gives 127 too).
    who = {125: "Podman failed", 126: "Podman could not start a program it needs (pasta, or the image's python3)",
           127: "Podman could not start a program it needs (pasta, or the image's python3)"}.get(
        exc.returncode, "the host lookup in the image failed")
    return f"{who} (exit status {exc.returncode}) before the sandbox started" + (f": {message}" if message else "") \
        + f"\n  -> {hint}"


POD_LOOKUP_TIMEOUT = 45  # seconds the lookup container may take in all (name_lookup's own budget: 12 s)
LOOKUP_PREFIX = "sandbox-ai-lookup-"  # the host lookup's container: LOOKUP_PREFIX PID-RANDOM
LOOKUP_REMOVE_SECONDS = 20


def remove_lookup(a, name, tries=3, pause=0.4):
    """Remove the host lookup's container NAME that did not end on its own (resolve_pod_hosts), with Ctrl+C held
    meanwhile; a remote engine may make it a moment after its client went, so "no such container" is asked again
    (TRIES times, PAUSE seconds apart). True when it is gone; never raises."""
    with signals_deferred():
        for attempt in range(tries):
            try:
                done = subprocess.run(podman_command(a, "rm", "--force", name), stdin=subprocess.DEVNULL,
                                      capture_output=True, text=True, timeout=LOOKUP_REMOVE_SECONDS, check=False)
            except (OSError, subprocess.SubprocessError):
                return False
            if done.returncode == 0 and (done.stdout or "").strip():
                return True
            if "no such container" not in f"{done.stdout}{done.stderr}".lower() and done.returncode != 0:
                return False
            time.sleep(pause if attempt + 1 < tries else 0)
    return False


def resolve_pod_hosts(a, hosts, image=None):
    """{name: [addresses]} of HOSTS in the selected engine's network (it can differ from the launcher's namespace: a
    remote Podman, podman machine): one container of the image runs name_lookup.py, each name answered by itself
    (never a traceback); Unresolved when one does not resolve. No credentials or workspace enter it. IMAGE: another
    image than the start's (lookup_image). a.lookup_run: in subprocess.run's place (lookup_ahead's keeps its client)."""
    if not hosts:
        return {}
    names = list(dict.fromkeys(hosts))
    script = (HERE / "name_lookup.py").read_text()
    # Named: a lookup that does not end on its own (Ctrl+C, its time up) leaves a container behind with a remote
    # client (macOS: "Created" in podman machine), which --rm does not take; it is removed by that name then.
    name = f"{LOOKUP_PREFIX}{os.getpid()}-{os.urandom(4).hex()}"
    cmd = podman_command(a, "run", "--rm", "--name", name, "--pull=never", "--read-only", "--cap-drop=ALL",
                         "--security-opt=no-new-privileges", "--network",
                         a.network or POD_NETWORK,
                         # glibc's resolver: 1 s per nameserver, twice - a dead resolver known in seconds
                         f"--env=RES_OPTIONS={load_name_lookup_module().RES_OPTIONS}",
                         f"--entrypoint={RUNTIME.SUPERVISOR_PYTHON[0]}", image or a.image, *RUNTIME.SUPERVISOR_PYTHON[1:], "-c",
                         script, json.dumps(names))
    try:
        result = (getattr(a, "lookup_run", None) or subprocess.run)(cmd, check=True, text=True, capture_output=True,
                                                                   timeout=POD_LOOKUP_TIMEOUT)
    except subprocess.TimeoutExpired:
        remove_lookup(a, name)
        raise doctor_refusal(f"Podman did not resolve the allowed hosts within {POD_LOOKUP_TIMEOUT} s (the image's "
                             f"first start, or no DNS on the host?); {DOCTOR_HINT}",
                             "Podman did not resolve the allowed hosts in time") from None
    except subprocess.CalledProcessError as exc:
        if exc.returncode < 0 or exc.returncode in (128 + signal.SIGINT, 128 + signal.SIGTERM):
            remove_lookup(a, name)  # (its client was ended by a signal: Ctrl+C reached it in a lookup ahead)
        # Podman's own message says why (exit status 125: Podman failed, not the program in the container).
        raise podman_refusal(a, exc) from None
    except BaseException:  # Ctrl+C (KeyboardInterrupt), its client gone: the container is removed, then on
        remove_lookup(a, name)
        raise
    try:
        answer = json.loads(result.stdout)
    except (ValueError, TypeError, RecursionError):
        raise doctor_refusal(f"the lookup in Podman's network gave no answer one can read; {DOCTOR_HINT}",
                             "the lookup in Podman's network gave no answer") from None
    return checked_answer(answer, names, "in Podman's network")


def looked_up_together(resolve, *groups, ahead=False):
    """RESOLVE for a start whose names come in GROUPS looked up apart (the allowed hosts, the names approved always,
    the --llm server's): all of them asked at once first - one Podman container instead of one per group - and each
    later lookup of names among them answered from that - a name that did not resolve as Unresolved again, without a
    second container. When the lookup itself fails (Podman, the image), each group is asked as before. AHEAD (looked up while
    something else runs): asked even for one group alone."""
    together = list(dict.fromkeys(name for group in groups for name in group))
    if sum(1 for group in groups if group) < (1 if ahead else 2):
        return resolve  # one lookup at most anyway
    failed, where = {}, None
    try:
        answer = resolve(together)
    except Unresolved as exc:  # each name answered by itself: those that resolved are kept, the others said
        answer, failed, where = exc.found, exc.failed, exc.where
    except (ValueError, OSError, subprocess.SubprocessError):
        return resolve

    def lookup(names):
        names = list(names)
        if all(name in answer or name in failed for name in names):
            if any(name in failed for name in names):
                raise Unresolved({name: list(answer[name]) for name in names if name in answer},
                                 {name: failed[name] for name in names if name in failed}, where)
            return {name: list(answer[name]) for name in names}
        return resolve(names)
    return lookup


def looked_up_ahead(ahead, resolve):
    """The lookup that AHEAD (in_background of looked_up_together, or None) gives once it is done; RESOLVE when there
    is none or it gave nothing (each group then asked as before)."""
    if ahead is None:
        return resolve
    try:
        return ahead()
    except Exception:  # noqa: BLE001 - the names are asked as before, with what that says when it fails
        return resolve


def required_hosts(a):
    """The allowed names the start A cannot work without: its agents' provider hosts (the model API and the login
    hosts of its auth; not with --no-provider-defaults or a local config), the hosts of its --api-key values and the
    --llm server's name. A name among them that does not resolve refuses the start (unresolved_names); every other
    allowed name may resolve later."""
    if a.offline:
        return []
    names = [] if a.no_provider_defaults or a.local_config else [host for agent in provider_agents(a)
                                                                  for host in PROVIDERS[agent]]
    with contextlib.suppress(ValueError, OSError):
        names += [host for host, _, _ in api_key_values(a, check=False)]
    if getattr(a, "llm", None):
        with contextlib.suppress(ValueError, OSError, KeyError, TypeError):
            names += load_llm_module().pinned_names(a)
    return list(dict.fromkeys(names))


def resolved_later(a):
    """Whether an allowed name that does not resolve at the start can be looked up when the agent first asks for it:
    the sandbox's DNS stub holds that lookup and the launcher answers it on the host (approvals.watch, as below a
    host wildcard), or the agent's own DNS (--dns, --egress-all-allow) finds it and its address proves the name
    (address by name). Not with --ask off: nothing on the host answers then."""
    return asking(a) or bool(a.egress_all_allow)


def host_resolves(names, look_up=None):
    """{name: [addresses]} of those of NAMES (three at most) this host's own resolver gives - the launcher's
    namespace, a quick second look when not one name resolved in Podman's network."""
    look_up = look_up or load_name_lookup_module().look_up
    try:
        return load_name_lookup_module().resolved(look_up(list(names)[:3], budget=4.0, name_time=3.0, tries=1))
    except Exception:  # noqa: BLE001 - a second look only: its absence is said as "could not be asked"
        return None


def no_dns_text(exc, backend="podman", here=None, vpn=None):
    """What a start says when not one of its allowed names resolved and the resolver answered none (EXC: Unresolved):
    no DNS where it looked them up, said as that - with whether this host resolves them (HERE: host_resolves'
    answer, None: not asked) and what that means - instead of N single failures."""
    total = len(exc.failed) + len(exc.found)
    head = (f"No DNS {exc.where}: not one of the {total} allowed name{'s' if total != 1 else ''} resolves there "
            "(no answer from the resolver)")
    if backend != "podman" or exc.where == "on this host":
        return (f"{head}. This host has no working DNS now - often a short outage of the network: try again in a "
                "minute; else is its network up, and does /etc/resolv.conf name a resolver that answers? Start again "
                "once it does; sandbox-ai doctor checks it")
    if exc.where == "through the VPN":
        return (f"{head}: the VPN's resolvers do not answer through its tunnel. Check the tunnel (sandbox-ai vpn check "
                f"{printable(vpn) if vpn else 'PROFILE'}) and start again")
    if here:
        name, addresses = sorted(here.items())[0]
        return (f"{head}. This host resolves them ({printable(name)}: {', '.join(addresses[:2])}), Podman's network "
                "does not: pasta forwards the sandbox's DNS to the resolvers of this host's /etc/resolv.conf - a stub "
                "on 127.0.0.53 (systemd-resolved) that pasta cannot reach, or a VPN that took over the resolver, are "
                "the usual causes. sandbox-ai doctor checks Podman's DNS; start again once it answers")
    return (f"{head}. " + ("This host does not resolve them either" if here is not None else
                           "This host's own resolver could not be asked")
            + " - often a short outage of the network: try again in a minute; else is the network up, and does "
            "/etc/resolv.conf name a resolver that answers? Start again once it does; sandbox-ai doctor checks it")


HELPS = {"no_answer": "a resolver that did not answer (asked again a few times) - often a short outage: try again in "
                      "a minute",
         "no_name": "a name that does not exist for this resolver - a DNS filter (a blocklist, a captive portal, a "
                    "company resolver) or a name that changed",
         "no_address": "a name without an address - a DNS filter, or no IPv4/IPv6 address of the kind asked",
         "failed": "the lookup failed (its words above)"}


def required_refusal(a, exc, required):
    """The one block a start says when names it cannot work without (REQUIRED, of EXC: Unresolved) do not resolve:
    which, the error in words, whether the other names resolved, and what helps."""
    total = len(exc.failed) + len(exc.found)
    lines = [f"The start is refused: {len(required)} name{'s' if len(required) != 1 else ''} it cannot work without "
             f"{'do' if len(required) != 1 else 'does'} not resolve {exc.where}:"]
    lines += [f"  {printable(name)}: {printable(exc.failed[name].get('text') or '?')}" for name in required]
    others = len(exc.found)
    if others:
        lines.append(f"  {others} other allowed name{'s' if others != 1 else ''} of {total} resolved there: DNS works, "
                     "these names' own lookups failed")
    elif len(exc.failed) > len(required):
        lines.append(f"  none of the {total} allowed names resolved there")
    codes = list(dict.fromkeys(exc.failed[name].get("error") for name in required))
    lines.append("  -> " + "; ".join(HELPS.get(code, HELPS["failed"]) for code in codes)
                 + "; sandbox-ai doctor checks the host's DNS")
    return "\n".join(lines)


DRY_RUN_LOOKUP = "SANDBOX_AI_DRY_RUN_LOOKUP"  # =1: a dry run also looks up the names the start cannot work without


def check_required_lookup(a, resolve=None):
    """The names the start A cannot work without (required_hosts), looked up as its start would look them up (Podman's
    network, this host) - nothing else is started: a ValueError with the start's own refusal (required_refusal,
    no_dns_text) when one does not resolve. For a restart's check before the running session is stopped
    (DRY_RUN_LOOKUP). Not with --vpn (its names resolve through a tunnel that is not up yet) or --offline; a lookup
    that cannot be made at all (no podman here) is left to the start itself."""
    names = required_hosts(a)
    if not names or a.offline or getattr(a, "vpn", None):
        return
    if resolve is None and a.backend == "podman":
        image = lookup_image(a)
        if image is None:
            return  # no image of the run is built yet: the start builds it, then looks the names up itself
        resolve = lambda wanted: resolve_pod_hosts(a, wanted, image=image)  # noqa: E731
    resolve = resolve or resolve_hosts
    try:
        resolve(names)
    except Unresolved as exc:
        unresolved_names(a, exc, say=lambda line: None)
    except (OSError, subprocess.SubprocessError):
        return


def lookup_image(a):
    """The image a dry run looks the names up in: the start's own (a.image) when Podman has it, else the lead agent's
    own image (a team image of --with is built by the start itself, first: `agents add S AGENT --restart` was refused
    with "image not known" before), else None - nothing of the run is built, the start looks them up after its build.
    The network is the same whichever image asks."""
    own = f"localhost/{a.agent}-sandbox:latest"
    for image in dict.fromkeys(name for name in (a.image, own) if name):
        asked = image_exists_run(a, image, "an image to look the names up in")
        if "error" in asked:
            return a.image  # Podman cannot say: asked with the start's image, Podman says what is wrong
        if asked["result"].returncode == 0:
            return image
    return None


def unresolved_names(a, exc, say=None, look_up=None):
    """What the start A does with the allowed names that did not resolve (EXC: Unresolved): a name it cannot work
    without (required_hosts) refuses it, in one block (required_refusal; no DNS at all: no_dns_text); every other
    name is released but not pinned yet - looked up when the agent first asks for it (resolved_later: a.pending_hosts,
    config.json and run.json), said once; a name that does not exist (NXDOMAIN) is said as that and never looked up
    again in this run. Returns the names that resolved. a.unresolved_hosts: {name: {"error", "text"}} for run.json and
    the reach (net show, the app: "not resolved yet")."""
    nl = load_name_lookup_module()
    say = say or (lambda line: print(f"agent-sandbox: {line}", file=sys.stderr))
    failed, total = exc.failed, len(exc.failed) + len(exc.found)
    required = [name for name in required_hosts(a) if name in failed]
    down = nl.no_dns(failed, total)
    if down and (required or not resolved_later(a)):
        here = host_resolves(sorted(failed), look_up) if a.backend == "podman" and exc.where != "on this host" else None
        LOG.warning("launcher", f"the start is refused: no DNS {exc.where} ({total} names)")
        raise FIXES.Missing(no_dns_text(exc, a.backend, here, getattr(a, "vpn", None)), dns_fixes(a, exc))
    if required:
        LOG.warning("launcher", f"the start is refused: required names do not resolve {exc.where}: "
                                + ", ".join(f"{name} ({failed[name].get('error')})" for name in required))
        raise FIXES.Missing(required_refusal(a, exc, required), dns_fixes(a, exc))
    a.unresolved_hosts = {**(getattr(a, "unresolved_hosts", None) or {}), **failed}
    gone = sorted(name for name, value in failed.items() if value.get("error") == "no_name")
    later = sorted(name for name in failed if name not in gone)
    for name in gone:
        say(f"{printable(name)} does not exist (the resolver says so {exc.where}): a typo, or a host that is gone? "
            "It is not opened in this run")
    if later:
        shown = ", ".join(printable(name) for name in later[:6]) + (f" and {len(later) - 6} more" if len(later) > 6
                                                                    else "")
        if down:
            say(f"no DNS {exc.where} now: not one of the {total} allowed names resolves there")
        if resolved_later(a):
            a.pending_hosts = sorted({*(getattr(a, "pending_hosts", None) or []), *later})
            say(f"{len(later)} of {total} allowed names do not resolve now ({shown}: "
                f"{printable(failed[later[0]].get('text') or '?')}): they are looked up again when the agent asks for "
                "them")
        else:
            say(f"{len(later)} of {total} allowed names do not resolve now ({shown}: "
                f"{printable(failed[later[0]].get('text') or '?')}): with --ask off nothing looks them up later - "
                "sandbox-ai net allow RUN --allow-host NAME opens one once it resolves")
    LOG.info("launcher", f"allowed names not resolved {exc.where}: "
                         + ", ".join(f"{name} ({value.get('error')})" for name, value in sorted(failed.items())))
    return dict(exc.found)


def dns_fixes(a, exc):
    """The fix of a start refused for names that do not resolve (EXC: Unresolved): through a VPN its tunnel checked
    (`sandbox-ai vpn check PROFILE`), else the doctor, which checks this host's and Podman's DNS - each run on this
    terminal, then the start is tried again (the outage may be over by then)."""
    vpn = getattr(a, "vpn", None)
    if exc.where == "through the VPN" and isinstance(vpn, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", vpn):
        return [FIXES.fix("vpn", vpn, f"the VPN {vpn}'s resolvers do not answer through its tunnel",
                          "check the tunnel, then start again", [["sandbox-ai", "vpn", "check", vpn]], terminal=True,
                          duration="seconds", ident=f"vpn-check:{vpn}")]
    return [doctor_fix(f"names do not resolve {exc.where}")]


def refused_loopback(pairs):
    """[(uid, port)] of firewall_rules' LOOPBACK_REFUSED, validated: ValueError for anything but two whole numbers (a
    uid, a TCP port) - nothing else goes into a rule."""
    checked = []
    for pair in pairs or ():
        uid, port = pair
        if not all(isinstance(n, int) and not isinstance(n, bool) for n in (uid, port)) or \
                not (0 <= uid < 2 ** 32 and 1 <= port <= 65535):
            raise ValueError(f"not a user and a port of the loopback: {pair!r}")
        checked.append((uid, port))
    return checked


def only_loopback(pairs):
    """[(uid, (port, ...))] of firewall_rules' LOOPBACK_ONLY, validated: ValueError for anything but a uid and whole TCP
    or UDP port numbers (sorted, each once) - nothing else goes into a rule."""
    checked = []
    for pair in pairs or ():
        uid, ports = pair
        if not isinstance(uid, int) or isinstance(uid, bool) or not 0 <= uid < 2 ** 32 or \
                not isinstance(ports, (tuple, list)) or not ports or \
                not all(isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 65535 for n in ports):
            raise ValueError(f"not a user and the ports of the loopback it may reach: {pair!r}")
        checked.append((uid, tuple(sorted(set(ports)))))
    return checked


def loopback_only_rules(pairs):
    """The output chain's rules of LOOPBACK_ONLY (only_loopback): on the loopback, the user reaches only its ports - TCP
    and DNS (UDP 53) to them, what the proxy's NAT redirected (a host port: the proxy judges it) - and any other new
    connection there gets a reset (TCP) or is refused; its replies (established) and the agent's packets are untouched."""
    rules = []
    for uid, ports in only_loopback(pairs):
        listed = ", ".join(map(str, ports))
        rules += [f'meta skuid {uid} oifname "lo" ct status dnat accept',
                  f'meta skuid {uid} oifname "lo" tcp dport {{ {listed} }} accept',
                  *([f'meta skuid {uid} oifname "lo" udp dport 53 accept'] if 53 in ports else []),
                  f'meta skuid {uid} oifname "lo" ct state new meta l4proto tcp reject with tcp reset',
                  f'meta skuid {uid} oifname "lo" ct state new reject']
    return rules


def firewall_rules(networks, addresses, log=False, dns=(), allow_all=False, tcp=(), proxy=None, vpn_mark=None,
                   vpn_rules=(), machine_host=None, check_mark=None, lend_mark=None, gate=None, loopback_refused=(),
                   named=(), loopback_only=(), udp=(), hidden=(), quic_direct=False, inbound=False, raw_direct=False):
    """The sandbox's nftables table. PROXY ({"port", "loopback"}) redirects every TCP connection of the agent
    to the connection proxy, except the proxy's own (PROXY_UID) and those to loopback ports other than
    LOOPBACK (the host's forwarded ports). UDP ([(address, port)]: --allow-udp; with PROXY only) redirects the
    datagrams to each pair to the UDP relay's loopback port of that pair (the NAT chain "udp_relay",
    runtime.udp_relay_map), whose own datagrams alone reach the pair (the "udp" sets). LOOPBACK_REFUSED ([(uid, port)], refused_loopback): ports of the loopback
    one user may not reach (ARTEX's: artex.loopback_refused). LOOPBACK_ONLY ([(uid, ports)], only_loopback): a user
    that reaches only those ports of the loopback (ARTEX's: artex.loopback_allowed). NAMED ([(address, port)]:
    llm_named) never waits for dial first (GATE "dial_first": off behind Tor, syn_gate). The chain "runtime" holds
    what `sandbox-ai net` allows later.
    VPN_MARK (an nft match, see vpn.py) lets the VPN's own packets pass, unredirected: only a process with
    CAP_NET_ADMIN can mark one, and the VPN's kill switch limits where they go. VPN_RULES (vpn.py: Tor's
    loopback ports) open the output chain, before loopback is accepted. MACHINE_HOST (macOS): the Mac's address in
    podman machine, reached only by the supervisor's relays of host ports (runtime.HOST_RELAY_MARK). CHECK_MARK (with
    a VPN: vpn_runtime.CHECK_MARK): the VPN container's own checks and lookups during the run pass this table, neither
    redirected to the proxy nor held by the allow-list, so that they measure the tunnel; the VPN's kill switch still
    holds them (only a process with CAP_NET_ADMIN can mark a packet, and the agent has none). The chain "mode" is
    empty until `sandbox-ai mode` gives the run a stricter security mode: then it drops what that mode takes away of
    the rules below - before an established flow is accepted, so that an open one ends too (runtime.mode_rules; what
    it must let pass of this table's other parts is firewall_passes). The chain "cut" is the
    run's own kill switch (sandbox-ai net cut, runtime.cut_rules): empty until the human cuts the run's network, then
    it drops what the cut forbids before any other rule of the output chain (only the VPN container's checks come
    first). LEND_MARK (a start that lends its tunnel to its own MCP servers: vpn_runtime.LEND_MARK): the connections
    the VPN container makes for those servers pass this table too, unredirected and whatever the allow-list says -
    they are the servers', whose own sandboxes judged them - but only AFTER the cut chain: the kill switch holds them
    as it holds the agent's own packets (an emergency stop that left the servers' way out open would be none).
    QUIC_DIRECT (the security mode open): HTTP/3 is not redirected to the proxy's QUIC gateway, which reaches pinned
    names only - it goes out as any UDP (runtime.QUIC_DIRECT, the end of the chain "udp_relay"). RAW_DIRECT (a start in
    the mode open, NET_RAW kept): a raw socket's TCP is not redirected to the proxy (runtime.RAW_DIRECT: a SYN scan
    with --send-ip gets the targets' own answers).
    HIDDEN (host_hidden: IPv4 addresses of this host itself - podman machine's Mac and gateway, a gateway to the host):
    the chain "hidden" refuses them to everything but a pair named (the TCP, UDP and nameserver sets of the start and of
    the run): neither --egress-all-allow (ALLOW_ALL) nor a range (0.0.0.0/0) reaches them, the proxy's own dial neither.

    GATE ({"ask": bool}; with PROXY only): the SYN gate (runtime.gate_matches). The redirect to the proxy is accepted
    only for a connection whose original destination the run allows (the chain "proxied": the start's own allowances,
    the chain "gate" with what is allowed during the run, "refused" with what the human denied); any other first
    packet is dropped (ASK: the client sends it again, a question is asked - runtime.SynWatch) or, without questions,
    answered with a reset: a destination that is not allowed never completes a handshake with the proxy - but with
    GATE "peek" ({part: bool}, the chain "peek": runtime.peek_lines) one on HTTPS or HTTP (runtime.PEEK_PORTS) of a
    part it says on, whose first bytes name its server: the proxy reads that name before it asks (a released name or
    one below an allowed domain passes by it; any other is asked about with its name, once), after the chain
    "refused" (what the human denied is reset at its SYN). GATE "artex_uid": ARTEX's user (its part)."""
    for rule in vpn_rules:
        if not re.fullmatch(r"[a-z0-9 .:/,=-]{1,200}", rule):
            raise ValueError(f"not a firewall rule of a VPN: {rule!r}")
    # Dial first (GATE "dial_first", default on): the chain "probe" and its sets; NAMED ([(address, port)],
    # runtime.dial_first_named: --llm's server) is in its open sets for good - passed at once, never dialed.
    probe = bool(proxy and gate and gate.get("dial_first", True))
    lines = ["table inet agent_sandbox {", *RUNTIME.set_declarations(),
             *(RUNTIME.PROBE_DECLARATIONS if probe else ())]
    if log:
        # Dropped destinations are collected here and polled by the bootstrap;
        # kernel log targets are disabled outside the initial network namespace.
        lines += [f" set denied{v} {{ type ipv{v}_addr . inet_proto . inet_service; flags dynamic; size 65536; }}"
                  for v in (4, 6)]
    lines += [
             " chain input { type filter hook input priority 0; policy drop;",
             '  iifname "lo" accept', "  ct state established,related accept",
             "  ip6 hoplimit 255 icmpv6 type { nd-router-advert, nd-neighbor-solicit, nd-neighbor-advert } accept",
             # INBOUND (a start in the mode open: Pentest Mode's restart): what comes in unasked is taken too - a
             # reverse shell's callback, a listener's clients, a discovery's replies (the user 2026-12-30)
             *(["  accept"] if inbound else []), " }",
             " chain forward { type filter hook forward priority 0; policy drop; }",
             " chain runtime {", " }",
             # The kill switch (sandbox-ai net cut; runtime.cut_rules fills it during the run): before everything else.
             " chain cut {", " }",
             # The security mode changed during the run (sandbox-ai mode; runtime.mode_rules fills it): what a
             # stricter mode takes away of this table's own rules.
             " chain mode {", " }"]
    if proxy and gate:
        # The SYN gate: what the redirect to the proxy may carry (before the output chain, which jumps to it).
        ports = sorted({int(port) for port in proxy.get("loopback", [])})
        # (dial first: what an address range or an address and port let through waits in the chain "probe" for the
        # proxy's own dial of it - runtime.PROBE_CHAIN, SynProbe - and gets the destination's own answer)
        peek = gate.get("peek") if isinstance(gate.get("peek"), dict) else None
        lines += [" chain gate {", " }", " chain refused {", " }", *(RUNTIME.PROBE_CHAIN if probe else ()),
                  # (the name before the question: whose HTTPS and HTTP the proxy may read first - runtime.peek_lines,
                  # changed by `sandbox-ai net peek`)
                  *([" chain peek {", *[f"  {line}" for line in RUNTIME.peek_lines(peek, gate.get("artex_uid"))], " }"]
                    if peek is not None else []),
                  " chain proxied {",
                  *[f"  {line}" for line in RUNTIME.gate_lines([("start", True)], allow_all, ports, probe=probe)],
                  "  jump gate", "  jump refused",  # (what the human denied: reset before anything is read)
                  *(["  jump peek"] if peek is not None else []),
                  # Nobody decided (asked about: the SYN comes again) or nobody is asked (a reset: a closed port).
                  *(["  drop"] if gate.get("ask") else
                    # Nobody is asked and the proxy never sees the connection: the destination the agent MEANT (ct
                    # original; the packet's own is the proxy's loopback port by now) goes into the denied sets, as
                    # the output chain's end puts what it drops - the supervisor logs it (egress-denied.jsonl).
                    [*(f"  {rule}" for rule in RUNTIME.gate_record_rules() if log), f"  {RUNTIME.GATE_RESET}"]),
                  " }"]
    lines += hidden_chain(hidden, log)
    lines += [
             " chain output { type filter hook output priority 0; policy drop;",
             *([f"  meta mark {int(check_mark):#x} accept"] if check_mark else []),
             "  jump cut",
             # The start's tunnel, lent to its own MCP servers: after the cut, never before it.
             *([f"  meta mark {int(lend_mark):#x} accept"] if lend_mark else []),
             *[f"  {rule}" for rule in vpn_rules],
             # The proxy's HTTP/3 gateway (its own user: runtime_18_quic.py) reaches nothing at all, not even loopback
             # (before every accept but the tunnel's mark, which a process without CAP_NET_ADMIN cannot set).
             *([f"  meta skuid {RUNTIME.QUIC_UID} drop"] if proxy else []),
             # Only the UDP relay answers from its loopback ports (runtime.udp_relay_guard: review L1).
             *([f"  {RUNTIME.udp_relay_guard(PROXY_UID)}"] if proxy else []),
             # Ports of the pod's loopback refused to one user (ARTEX's: --browser's control, artex.loopback_refused).
             *[f'  meta skuid {uid} oifname "lo" tcp dport {port} reject with tcp reset'
               for uid, port in refused_loopback(loopback_refused)],
             # A user that reaches only its own ports there (ARTEX's: review r5-6, artex.loopback_allowed).
             *[f"  {rule}" for rule in loopback_only_rules(loopback_only)],
             '  oifname "lo" accept', "  jump mode",
             # What an open flow keeps: a TCP connection (the proxy's own, which it ends itself when a destination is
             # taken back; without the proxy the agent's own, whose conntrack entry a revoke deletes - runtime.
             # end_tcp_flows -, and one allowed "once") and the ICMP errors the kernel answers with. Never a UDP, ICMP
             # echo, SCTP ... flow: each of its packets meets the allowances again, so a revoke ends it at once
             # (it rode on `ct state established,related accept`, for every protocol: review 2026-12-10).
             "  ct state established meta l4proto tcp accept",
             f"  ct state related {RUNTIME.ICMP_ERRORS} accept"]
    # (the matches the mode chain lets pass too: firewall_passes)
    lines += [f"  {rule} jump proxied" if gate and proxy and rule.startswith("ct status dnat") and " tcp dport " in rule
              else f"  {rule} accept" for rule in firewall_passes(proxy, vpn_mark, machine_host)]
    if hidden:  # (this host itself: only a pair the human named, see hidden_chain)
        lines.append(f"  ip daddr {{ {', '.join(str(ipaddress.IPv4Address(h)) for h in hidden)} }} jump hidden")
    lines += ["  jump runtime"]
    # (one rule for each of the start's allow-lists, which are in sets: its size does not depend on the list's)
    lines += [f"  {rule}" for rule in RUNTIME.set_rules("start", "accept")]
    if allow_all:
        lines.append("  accept")
    elif log:
        lines += ["  meta nfproto ipv4 meta l4proto { tcp, udp } add @denied4 { ip daddr . meta l4proto . th dport }",
                  "  meta nfproto ipv6 meta l4proto { tcp, udp } add @denied6 { ip6 daddr . meta l4proto . th dport }"]
    if not allow_all:
        # QUIC (HTTP/3) the run does not allow: an ICMP port unreachable at once, so that the program uses HTTPS over
        # TCP (runtime_18_quic.py, stage 1); dropped in silence it waited for its handshake to time out.
        lines.append(f"  {RUNTIME.QUIC_REJECT}")
    if not proxy and not allow_all:
        # The agent's TCP goes out directly: a flow whose conntrack entry a revoke deleted (runtime.end_tcp_flows) is
        # no SYN that nothing accepts - a reset ends it at once, as the proxy ends the connections it carries.
        lines.append(f"  {RUNTIME.FLOW_RESET}")
    lines.append(" }")
    if proxy:
        ports = sorted({int(port) for port in proxy.get("loopback", [])})
        # The relay chain first: the proxy chain jumps to it (a chain must exist before a rule names it).
        # The UDP relay's chain too (runtime.udp_relay_lines: a redirect per --allow-udp pair; sandbox-ai net allow
        # --allow-udp replaces it while the run goes on).
        lines += [" chain relay {", " }", f" chain {RUNTIME.UDP_RELAY_CHAIN} {{",
                  *[f"  {line}" for line in RUNTIME.udp_relay_lines(RUNTIME.udp_relay_map(udp), quic_direct)], " }",
                  " chain proxy { type nat hook output priority -100; policy accept;",
                  f"  meta skuid {PROXY_UID} return", *([f"  {vpn_mark} return"] if vpn_mark else []),
                  *([f"  meta mark {int(check_mark):#x} return"] if check_mark else []),
                  *([f"  meta mark {int(lend_mark):#x} return"] if lend_mark else []),
                  *([f"  meta mark {RUNTIME.HOST_RELAY_MARK:#x} return"] if machine_host else []),
                  # Host ports relayed during the run (sandbox-ai net allow --allow-host-port) go through the proxy too.
                  "  jump relay", f"  jump {RUNTIME.UDP_RELAY_CHAIN}",
                  f"  ip daddr 127.0.0.0/8 tcp dport != {{ {', '.join(map(str, ports))} }} return" if ports
                  else "  ip daddr 127.0.0.0/8 return",
                  # The same for IPv6: pasta forwards [::1]:PORT too, and a push there must meet the proxy as well.
                  f"  ip6 daddr ::1 tcp dport != {{ {', '.join(map(str, ports))} }} return" if ports
                  else "  ip6 daddr ::1 return",
                  # QUIC to the proxy's gateway where it runs (runtime_18_quic.py, stage 2; PROXY "quic": its port)
                  *([f"  udp dport 443 redirect to :{int(proxy['quic'])}"] if proxy.get("quic") else []),
                  # RAW_DIRECT (a start in the mode open, which keeps NET_RAW): a raw socket's SYN goes out as it came
                  *([f"  {RUNTIME.RAW_DIRECT}"] if raw_direct else []),
                  f"  meta l4proto tcp redirect to :{int(proxy['port'])}", " }"]
    # The allow-lists' addresses: in calls to nft of their own where they do not fit one (runtime.firewall_text).
    elements = RUNTIME.allow_elements("start", nets=networks, https=addresses, tcp=tcp, dns=dns,
                                      udp=RUNTIME.udp_pairs(udp) if proxy else ())
    return RUNTIME.firewall_text("\n".join(lines + ["}", ""]), elements) + \
        (RUNTIME.probe_named(RUNTIME.dial_first_named([{"addresses": [a], "port": p} for a, p in named]))
         if probe else "")


# The sets whose pairs and nameservers reach this host's hidden addresses (hidden_chain): what the human named.
HIDDEN_NAMED_SETS = ("start_tcp4", "start_udp4", "start_dns4", "run_tcp4", "run_udp4", "run_stub4")


def hidden_chain(hidden, log=False):
    """The chain "hidden" of firewall_rules (none without HIDDEN): what the start and the run name by address and port
    (HIDDEN_NAMED_SETS) returns; anything else to this host itself is refused at once - a reset for TCP, so that the
    proxy's dial and a client see a closed port - and recorded with LOG (egress-denied.jsonl)."""
    if not hidden:
        return []
    named = [rule for rule in [*RUNTIME.set_rules("start", "return"), *RUNTIME.set_rules("run", "return")]
             if any(f"@{name} " in rule for name in HIDDEN_NAMED_SETS)]
    return [" chain hidden {", *(f"  {rule}" for rule in named),
            *(["  meta nfproto ipv4 meta l4proto { tcp, udp } add @denied4 { ip daddr . meta l4proto . th dport }"]
              if log else []),
            "  meta l4proto tcp reject with tcp reset", "  reject", " }"]


def llm_named(a):
    """[(address, port)] of --llm's server that dial first never holds (runtime.dial_first_named): its addresses on its
    port; [] without --llm (or one the start cannot select: validate says why)."""
    if not getattr(a, "llm", None):
        return []
    try:
        found, _ = load_llm_module().selection(a)
    except ValueError:
        return []
    parsed = found["parsed"]
    addresses = list(getattr(a, "llm_addresses", []) or ([parsed["address"]] if parsed["address"] else []))
    return RUNTIME.dial_first_named([{"addresses": addresses, "port": parsed["port"]}])


def syn_gate(a, log_name):
    """firewall_rules' GATE for the start A ({"ask": whether questions are asked}), or None: no SYN gate - without the
    connection proxy (LOG_NAME: the proxy's log; none, no proxy), and where a connection must reach the proxy before
    anything is known about its destination: a wildcard (--allow-host *.DOMAIN, --allow-domain) with real DNS
    (--dns, --nameserver): the agent's programs resolve the names below it themselves, and the proxy opens each
    address as its connection proves the name (runtime.NameRelease: its certificate, this host's lookup;
    wildcard_with_dns), which needs the handshake. There a destination nobody released still completes a handshake
    with the proxy (said at the start)."""
    if not log_name:
        return None
    if address_by_name(a) != "ask" and host_wildcards(a) and nameservers(a):
        return None
    # Dial first (runtime.PROBE_CHAIN) - not behind Tor: the proxy's dial goes on to tor's TransPort as all its
    # connections do, which completes every handshake itself (each port "open", each first SYN held for nothing).
    # Peek (runtime.PEEK_PORTS): HTTPS and HTTP reach the proxy, which reads their name before it asks - unless
    # address_by_name is ask (then a name proves nothing, and every address is asked about as before).
    # Not for ARTEX (its own user): peeking answers every HTTPS and HTTP port "open", which its scans read as such - it
    # is asked "address only" as before, unless `sandbox-ai net peek --part artex on` (runtime.PEEK_DEFAULT).
    artex = load_artex_module().proxy_config(a) if getattr(a, "artex_container", None) else None
    peek = {part: on for part, on in RUNTIME.PEEK_DEFAULT.items() if part == "agent" or artex}
    return {"ask": asking(a), "dial_first": not tor_run(a),
            **({"peek": peek, **({"artex_uid": artex["uid"]} if artex else {})} if address_by_name(a) != "ask" else {})}


def firewall_passes(proxy=None, vpn_mark=None, machine_host=None):
    """The matches the output chain of firewall_rules accepts between its established flows and the run's own
    allowances - neighbour discovery, the connections redirected to the proxy (PROXY: {"port"}), a VPN's own packets
    (VPN_MARK), the supervisor's relays to the Mac (MACHINE_HOST) -, each without its verdict: the firewall accepts
    them, and the mode chain lets them pass (config.json's "mode_base": runtime.mode_rules)."""
    passes = ["ip6 hoplimit 255 icmpv6 type { nd-router-solicit, nd-neighbor-solicit, nd-neighbor-advert }"]
    if proxy:
        # Redirected to the proxy: after the NAT hook the packet goes to the proxy's port on loopback, but
        # this hook still sees the original output interface, so "oifname lo" does not match it.
        port = int(proxy["port"])
        passes += [f"ct status dnat ip daddr 127.0.0.1 tcp dport {port}",
                   f"ct status dnat ip6 daddr ::1 tcp dport {port}",
                   # (the datagrams redirected to the UDP relay: by its loopback ports, runtime.udp_relay_passes)
                   *RUNTIME.udp_relay_passes()]
        if proxy.get("quic"):  # (the proxy's gateway judges each QUIC connection itself: no SYN gate)
            passes += [f"udp dport {int(proxy['quic'])} ct status dnat ip daddr 127.0.0.1",
                       f"udp dport {int(proxy['quic'])} ct status dnat ip6 daddr ::1"]
    if vpn_mark:
        passes.append(str(vpn_mark))
    if machine_host:
        passes.append(f"meta mark {RUNTIME.HOST_RELAY_MARK:#x} ip daddr {ipaddress.IPv4Address(machine_host)} "
                      "meta l4proto tcp")
    return passes


def start_mode_base(a, hosts, proxied):
    """config.json's "mode_base": what this start's firewall allows of its own (as firewall_rules is given it), which
    `sandbox-ai mode` can narrow while it runs (runtime.RuntimeNetwork.set_base) - with the connection proxy only
    (PROXIED): it is what ends the open connections and holds the mode's rules. None otherwise: such a run's mode
    is changed by a restart."""
    if not proxied or a.probe or a.mcp_socket_dir:
        return None
    passes = firewall_passes({"port": PROXY_PORT}, getattr(a, "vpn_mark", None),
                             machine_host() if on_machine(a) else None)
    if any(not RUNTIME.MODE_PASS.fullmatch(rule) for rule in passes):
        return None  # (a VPN's match the mode chain cannot repeat: no change while it runs)
    return {"all": bool(a.egress_all_allow), "nets": [str(ipaddress.ip_network(n, strict=False)) for n in a.allow],
            "https": sorted({str(ipaddress.ip_network(n, strict=False))
                             for n in [addr for values in hosts.values() for addr in values] + host_networks(hosts)}),
            "tcp": [[addr, port] for addr, port in tcp_targets(a)], "dns": list(nameservers(a)),
            "loopback": host_ports(a), "passes": passes, "log": bool(a.log_dir),
            "udp": [[addr, port] for addr, port in udp_targets(a)]}


def copy_private(source, home, relative, content=None):
    """Copy SOURCE (or write CONTENT bytes instead) to a new private file in the sandbox HOME."""
    source = Path(source).expanduser().resolve(strict=True)
    relative = PurePosixPath(relative)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ValueError("Copy destination must be a relative path inside sandbox home")
    target = home.joinpath(*relative.parts)
    for parent in [target, *target.parents]:
        if parent == home:
            break
        if parent.is_symlink():
            raise ValueError("Copy destination contains a symlink")
    if target.exists():
        raise ValueError(f"Refusing to overwrite existing sandbox file: {relative}; omit --copy-auth/--copy when reusing state")
    if not source.is_file():
        raise ValueError("Copy source must be a regular file")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    parent = target.parent
    while parent != home:
        parent.chmod(0o700)
        parent = parent.parent
    if content is not None:
        with target.open("xb") as dst:
            os.chmod(target, 0o600)
            dst.write(content)
        return
    with source.open("rb") as src, target.open("xb") as dst:
        os.chmod(target, 0o600)
        shutil.copyfileobj(src, dst)


# The only parts of the host's ~/.claude.json a sandbox gets: the account and
# first-run state. MCP servers (often with API keys), project paths and their
# history stay on the host.
CLAUDE_STATE_KEYS = ("oauthAccount", "userID", "hasCompletedOnboarding", "lastOnboardingVersion", "theme")


def claude_state_subset(source):
    """CLAUDE_STATE_KEYS of the host's ~/.claude.json as JSON bytes, or None if unreadable."""
    try:
        document = json.loads(read_config_bytes(Path(source).resolve(), CLAUDE_STATE_LIMIT))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(document, dict):
        return None
    return json.dumps({key: document[key] for key in CLAUDE_STATE_KEYS if key in document}, indent=2).encode()


def copy_auth_file(source, home, dest):
    """Copy one discovered credential file; ~/.claude.json only as its account subset, Claude's
    .credentials.json only as its login (it also holds OAuth tokens of the host's MCP servers)."""
    if dest == AUTH_TARGETS["claude"]:
        oauth = claude_oauth(source)
        if oauth is None:
            print(f"agent-sandbox: {source} holds no usable Claude login; not copied", file=sys.stderr)
            return None
        login = {**oauth_fields(oauth, OAUTH_INFO_FIELDS), **oauth_fields(oauth, OAUTH_TOKEN_FIELDS)}
        return copy_private(source, home, dest, json.dumps({"claudeAiOauth": login}).encode())
    if dest != ".claude.json":
        return copy_private(source, home, dest)
    content = claude_state_subset(source)
    if content is None:
        print(f"agent-sandbox: cannot read {source}; Claude starts without its account state", file=sys.stderr)
        return None
    return copy_private(source, home, dest, content)


# Named logins (sandbox-ai login AGENT --name NAME, a start's --login NAME): more than one login of an agent, each in
# a store of its own (auth/named/AGENT/NAME); the unnamed one is "default" and stays where it always was (auth/AGENT).
LOGIN_NAME = r"[a-z0-9][a-z0-9_.-]{0,31}"
DEFAULT_LOGIN = "default"
CHOSEN_LOGINS = {}  # agent (or store) -> the named login this process uses for it (use_login)
LOGIN_STORES = {"claude": ("claude", "claude-setup-token")}  # what a login name of AGENT names (claude_token.STORE)


def login_name(value):
    """A login name (--login, --name): "default" (the unnamed login) or 1-32 of a-z, 0-9, '_', '.', '-'."""
    text = str(value).strip()
    if text == DEFAULT_LOGIN or re.fullmatch(LOGIN_NAME, text) and ".." not in text:
        return text
    raise argparse.ArgumentTypeError(f"{value!r} is no login name: 1-32 of a-z, 0-9, '_', '.', '-' (default: the "
                                     "unnamed login)")


def use_login(name, agents):
    """The named login NAME (None or "default": the unnamed one) for AGENTS in this process: auth_store(), and with
    it every login read, kept, given and refreshed back, is that login's."""
    for agent in agents:
        for store in LOGIN_STORES.get(agent, (agent,)):
            if name in (None, "", DEFAULT_LOGIN):
                CHOSEN_LOGINS.pop(store, None)
            else:
                CHOSEN_LOGINS[store] = login_name(name)


def login_setting_problem(value):
    """Why VALUE is no "login" of the defaults or a project file (a login name for every agent, or {AGENT: NAME}),
    or None."""
    names = value.items() if isinstance(value, dict) else [(None, value)]
    for agent, name in names:
        if agent is not None and agent not in AUTH_TARGETS:
            return f"login names an agent with no login: {agent!r}"
        try:
            login_name(name) if isinstance(name, str) else login_name("..")
        except argparse.ArgumentTypeError:
            return 'login is a login name (or {"AGENT": "NAME"}): 1-32 of a-z, 0-9, \'_\', \'.\', \'-\''
    return None


def default_login(defaults, agent):
    """The defaults' "login" for AGENT: a name for every agent, or {AGENT: NAME}; None when it names none."""
    value = (defaults or {}).get("login")
    value = value.get(agent) if isinstance(value, dict) else value
    return value if isinstance(value, str) and value else None


def apply_login(a, defaults=None, document=None):
    """The start A's named login: --login NAME (also the project file's "login"), else the defaults' (DEFAULTS); the
    lead agent's logins are that login's from here on (use_login). a.login: the name, None for the default. Each agent
    --with takes the login the project file (DOCUMENT) or the defaults name for its agent ({AGENT: NAME}; a plain name
    is the lead's, as --login) - auth review R3: a companion always had the unnamed one."""
    name = getattr(a, "login", None) or default_login(defaults, a.agent)
    a.login = login_name(name) if name and name != DEFAULT_LOGIN else None
    use_login(a.login, [a.agent])
    for agent in companions(a):
        named = next((value.get(agent) for value in ((document or {}).get("login"), (defaults or {}).get("login"))
                      if isinstance(value, dict) and isinstance(value.get(agent), str)), None)
        use_login(login_name(named) if named and named != DEFAULT_LOGIN else None, [agent])
    return a.login


def chosen_login(agent):
    """The named login this process uses for AGENT, or None (the default)."""
    return CHOSEN_LOGINS.get(agent)


def named_logins(agent):
    """The names of AGENT's named logins kept (folders below auth/named/AGENT; no links), sorted."""
    folder = auth_store() / "named" / agent
    try:
        return sorted(path.name for path in folder.iterdir() if path.is_dir() and not path.is_symlink()
                      and re.fullmatch(LOGIN_NAME, path.name) and path.name != DEFAULT_LOGIN)
    except OSError:
        return []


def auth_store(agent=None, name=None):
    """sandbox-ai's own logins for sandboxes (sandbox-ai login AGENT): one small HOME per agent,
    kept apart from the host's login so that host and sandboxes never share a rotating refresh token. NAME (else the
    one use_login chose): a named login's own HOME (auth/named/AGENT/NAME)."""
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai" / "auth"
    if not agent:
        return base
    name = CHOSEN_LOGINS.get(agent) if name is None else name
    return base / agent if name in (None, "", DEFAULT_LOGIN) else base / "named" / agent / login_name(name)


def store_login(agent, name=None):
    """True if the login store holds a login for AGENT (NAME: that named login's, else use_login's); sandboxes then use
    it instead of the host's."""
    path = auth_store(agent, name) / AUTH_TARGETS[agent]
    if agent == "claude":
        return claude_oauth(path, follow=False) is not None
    return stored_document(agent, path) is not None


def stored_document(agent, path):
    """The Codex or OpenCode login at PATH if it has the agent's structure, else None; no symlinks."""
    try:
        document = json.loads(read_config_bytes(path))
    except (OSError, ValueError, RecursionError):
        return None
    return document if login_document_ok(agent, document) else None


def login_document_ok(agent, document):
    """Codex: ChatGPT tokens with an account id, or an API key. OpenCode: provider entries with a type."""
    if not isinstance(document, dict) or not document:
        return False
    if agent == "hermes":
        return load_hermes_module().login_document_ok(document)
    if agent in ("dsh", "qwen", "goose", "openhands", "nanobot", "letta", "opencode2", "pi"):
        return agent_module(agent).login_document_ok(document)
    if agent == "codex":
        tokens = document.get("tokens")
        return (isinstance(tokens, dict) and all(isinstance(tokens.get(key), str) and tokens[key]
                                                 for key in ("access_token", "refresh_token", "account_id"))
                or isinstance(document.get("OPENAI_API_KEY"), str) and bool(document["OPENAI_API_KEY"]))
    return all(isinstance(entry, dict) and isinstance(entry.get("type"), str) for entry in document.values())


def merge_refreshed(agent, stored, sandbox, say=None):
    """STORED with only the refreshed tokens of the same account taken from SANDBOX, or None.

    The sandbox's file is the agent's to write: it must not add providers, change API keys or switch the
    stored login to another account, since every later sandbox of this agent would use it. A refreshed Codex login
    must also carry OpenAI's signature (session_login.codex_refresh_problem); when it does not, SAY (if given) gets
    the one line why, and the stored login stays. A Codex refresh token that is not the stored one is redeemed once on
    the host (session_login.redeemed_tokens): what is taken back is the issuer's answer (the fresh tokens, of the
    stored account and user), not the agent's own tokens - sandbox_with_tokens gives those back to the sandbox."""
    if not isinstance(sandbox, dict):
        return None
    merged = json.loads(json.dumps(stored))
    if agent == "codex":
        old, new = stored.get("tokens"), sandbox.get("tokens")
        if not (isinstance(old, dict) and isinstance(new, dict) and old.get("account_id") == new.get("account_id")):
            return None
        if {key: new.get(key) for key in ("id_token", "access_token", "refresh_token")} != \
                {key: old.get(key) for key in ("id_token", "access_token", "refresh_token")}:
            problem = load_session_login_module().codex_refresh_problem(old, new)
            if problem:
                if say:
                    say(problem)
                return None
            if new.get("refresh_token") != old.get("refresh_token"):
                fresh, problem = load_session_login_module().redeemed_tokens(old, new)
                if fresh is None:
                    if say:
                        say(problem)
                    return None
                new = fresh
        for key in ("id_token", "access_token", "refresh_token"):
            if isinstance(new.get(key), str) and new[key]:
                merged["tokens"][key] = new[key]
        if isinstance(sandbox.get("last_refresh"), str):
            merged["last_refresh"] = sandbox["last_refresh"]
    elif agent == "qwen":
        # Qwen OAuth: the refreshed tokens of the same login (its resource URL unchanged), nothing else.
        if not (isinstance(sandbox.get("refresh_token"), str) and sandbox["refresh_token"]
                and sandbox.get("resource_url") == stored.get("resource_url")):
            return None
        for key in ("access_token", "refresh_token"):
            if isinstance(sandbox.get(key), str) and sandbox[key]:
                merged[key] = sandbox[key]
        if isinstance(sandbox.get("expiry_date"), int) and not isinstance(sandbox["expiry_date"], bool):
            merged["expiry_date"] = sandbox["expiry_date"]
    elif agent in ("hermes", "dsh", "goose", "openhands", "nanobot", "letta", "opencode2", "omp", "vibe", "zcode"):
        return None
    else:
        for provider, old in stored.items():
            new = sandbox.get(provider)
            if not (isinstance(old, dict) and old.get("type") == "oauth" and isinstance(new, dict)
                    and new.get("type") == "oauth" and new.get("accountId") == old.get("accountId")):
                continue
            for key in ("access", "refresh"):
                if isinstance(new.get(key), str) and new[key]:
                    merged[provider][key] = new[key]
            if timestamp_ms(new.get("expires")):
                merged[provider]["expires"] = new["expires"]
    return merged if merged != stored else None


def sandbox_with_tokens(agent, merged, sandbox):
    """The sandbox's login document SANDBOX with the tokens (and last_refresh) of MERGED, as bytes, when the host
    redeemed the sandbox's refresh token (merge_refreshed): that used it up, so the sandbox's login needs the fresh
    ones to keep working. None when MERGED holds what the sandbox has (nothing to give back), or for another agent."""
    if agent != "codex" or not isinstance(sandbox, dict) or not isinstance(sandbox.get("tokens"), dict) \
            or not isinstance(merged.get("tokens"), dict) or merged["tokens"] == sandbox["tokens"]:
        return None
    given = json.loads(json.dumps(sandbox))
    given["tokens"] = json.loads(json.dumps(merged["tokens"]))
    if isinstance(merged.get("last_refresh"), str):
        given["last_refresh"] = merged["last_refresh"]
    return json.dumps(given, indent=2).encode()


def store_sources(agent):
    store = auth_store(agent)
    return [(store / AUTH_TARGETS[agent], AUTH_TARGETS[agent])] + (
        [(store / ".claude.json", ".claude.json")] if agent == "claude" else [])


def auth_source_candidates(agent):
    """Every path auth_sources() may pick, computed without touching the file system."""
    home = Path.home()
    store = [source for source, _ in store_sources(agent)]
    if agent == "codex":
        return store + [Path(os.environ.get("CODEX_HOME") or (home / ".codex")) / "auth.json"]
    if agent == "claude":
        config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or (home / ".claude"))
        return store + [config / ".credentials.json", config / ".claude.json", home / ".claude.json"]
    return store + [Path(os.environ.get("XDG_DATA_HOME") or (home / ".local/share")) / "opencode/auth.json"]


TEAM_IMAGE = "localhost/team-sandbox:latest"  # Claude Code, Codex and OpenCode in one image (--with)
# The other agents --with: layers on it, one image per set of them (team_image.py: localhost/team-A-B-sandbox).
CAIRN_IMAGE = "localhost/sandbox-ai-cairn:latest"  # --cairn's own container, cairn.py's IMAGE (sandbox-ai build cairn)
ARTEX_IMAGE = "localhost/sandbox-ai-artex:latest"  # --artex's own container, artex.py's IMAGE (sandbox-ai build artex)
BROWSER_IMAGE = "localhost/sandbox-ai-browser:latest"  # --browser's own container (sandbox-ai build browser)
TORBROWSER_IMAGE = "localhost/sandbox-ai-torbrowser:latest"  # --browser torbrowser's (sandbox-ai build torbrowser)
# The VPN's and Tor's containers (vpn.VPN_IMAGE, vpn.TOR_IMAGE): sandbox-ai's own images, built as the agent's are.
OWN_VPN_IMAGES = {"localhost/sandbox-ai-tor:latest": "sandbox-ai build tor",
                  "localhost/sandbox-ai-vpn:latest": "sandbox-ai build vpn"}


def companion_choices():
    """The agents --with takes: every agent of the team image."""
    return [agent for agent in sorted(AUTH_TARGETS) if agent not in NOT_IN_TEAM]


def companion_list(value):
    """--with's VALUE as a list of agents: AGENT or AGENT,AGENT... (blanks around a name and an empty last item are
    allowed; `--with hermes,qwen` = `--with hermes --with qwen`); argparse.ArgumentTypeError names a wrong one and
    the choices."""
    names = [name.strip() for name in str(value).split(",")]
    if names and names[-1] == "" and len(names) > 1:
        names.pop()
    choices = companion_choices()
    wrong = [name for name in names if name not in choices]
    if wrong:
        raise argparse.ArgumentTypeError(
            f"invalid agent {wrong[0]!r} (choose from {', '.join(choices)}; several as AGENT,AGENT or --with repeated)")
    return names


def companions(a):
    """The agents --with, without the lead itself, each once."""
    return [agent for agent in dict.fromkeys(getattr(a, "companions", None) or []) if agent != a.agent]


_team_image_module = None


def load_team_image_module():
    """team_image.py: the team image's names and its layers; loaded once."""
    global _team_image_module
    if _team_image_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_team_image", HERE / "team_image.py")
        with LOADING:
            if _team_image_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _team_image_module = loaded
    return _team_image_module


def team_image_for(agents):
    """The team image that holds AGENTS: TEAM_IMAGE, or it with the others as layers (localhost/team-A-B-sandbox).
    ValueError for an agent no team image has."""
    return load_team_image_module().image(agents)


def team_image_agents(image):
    """The agents the team image IMAGE holds (its base's, then its layers), or None for another image."""
    return load_team_image_module().agents_of(image) if image else None


def pick_team_image(wanted, present):
    """The team image a start with --with takes: WANTED (team_image_for the run's agents) when PRESENT (the image
    names Podman has) has it, else the smallest one there that holds every agent of WANTED (the fewest agents, then
    by name), else WANTED (which the start builds or names). Any other image: WANTED as it is."""
    needed = team_image_agents(wanted)
    if needed is None or wanted in present:
        return wanted
    holding = [(len(agents), name) for name, agents in ((name, team_image_agents(name)) for name in present)
               if agents is not None and set(needed) <= set(agents)]
    return min(holding)[1] if holding else wanted


def image_agents(a):
    """The agents whose command the sandbox has: the start's agent and its --with, and with Podman every agent of its
    team image (Cairn's: Claude Code, Codex and OpenCode) - each can be typed in its shell. With Bubblewrap the
    host's own."""
    agents = team(a)
    if getattr(a, "backend", "podman") != "bwrap":
        image = getattr(a, "image", None)
        held = list(TEAM_BASE_AGENTS) if image == CAIRN_IMAGE else team_image_agents(image)
        agents = [*agents, *(held or [])]
    return list(dict.fromkeys(agents))


def team(a):
    """Every agent of the run: the lead, then the agents --with."""
    return [a.agent, *companions(a)]


def provider_agents(a):
    """The agents whose provider's hosts the run opens: the lead and the agents --with - in a run with --llm the lead
    alone (the agents --with use the run's LLM server: other_agent_llm)."""
    return [a.agent] if getattr(a, "llm", None) else team(a)


def check_companions(a):
    """--with AGENT: other agents in this sandbox, for an agent's own start."""
    if a.agent in (a.companions or []):
        raise ValueError(f"--with {a.agent}: that is the agent of this start")
    if a.companions and (a.mcp_socket_dir or a.probe):
        raise ValueError("--with is for an agent's start, not for MCP servers or probes")
    if companions(a) and a.offline:
        # (the ways on as fixes of the plan, one question: without --offline, or without --with - R11)
        raise option_ways(a, f"--with {companions(a)[0]}: this run is --offline - no network at all, so no model for "
                             "another agent (neither an LLM server nor a provider). Start without --offline (with "
                             "--llm NAME the agents --with use that server)", "--offline", ["--with"])
    check_llm_for(a)
    if companions(a) and getattr(a, "llm", None):
        a.other_agents_llm = getattr(a, "other_agents_llm", None) or {}
        for agent in companions(a):
            a.other_agents_llm[agent] = other_agent_llm(a, agent, "companion")
        companion_llm_environment(a)  # (two agents that would need one variable set two ways: refused here)
    if {"opencode", "opencode2"} <= set(team(a)):
        raise ValueError("--with: OpenCode 2 and OpenCode (1) read the same folders of the HOME (~/.config/opencode, "
                         "~/.local/share/opencode) and the same variables (OPENCODE_CONFIG_CONTENT): one of them per "
                         "sandbox; give the other a sandbox of its own (--helper, or a team member)")
    for agent in companions(a):
        if agent in NO_LOGIN_AGENTS and not getattr(a, "api_key", None) and not getattr(a, "dry_run", False):
            title = UNSWITCHABLE_TELEMETRY.get(agent, agent)
            print(f"agent-sandbox: note: --with {agent}: {title} has no login; it reaches a model with this start's "
                  "--api-key HOST=NAME[=SECRET] (it gets this start's keys), or with what you set up for it in the "
                  "sandbox's HOME", file=sys.stderr)


def models_note(a):
    """In a run with --llm and several agents: where each agent's model runs, said at the start (its helpers'
    too: after add_helpers)."""
    models = agents_models(a) if getattr(a, "llm", None) else []
    if len(models) > 1 and not getattr(a, "dry_run", False) and not getattr(a, "helper_of", None):
        print(printable("agent-sandbox: where each agent's model runs: " + "; ".join(
            f"{item['agent']} ({item['kind']}) {item['where']}" for item in models)), file=sys.stderr)


def companion_view(a, agent, strict=True):
    """The start A as AGENT's own configuration sees it when AGENT is one of its --with (or, STRICT=False, another
    agent of its image): the run's MCP servers, limits, network, telemetry level, --dangerously-skip-permissions and
    AGENT's own --AGENT-enable; not the lead's arguments, model, effort or thinking, which are its agent's. A shallow
    copy: what its features open (network_options) is the run's."""
    if strict and agent not in companions(a):
        raise ValueError(f"{agent} is no agent --with of this start")
    view = copy.copy(a)
    view.agent, view.companions, view.agent_args, view.companion_of = agent, [], [], a.agent
    view.model = view.effort = view.show_thinking = None
    # The kits' and plugins' hooks are the lead's (staged for its agent): a companion gets the rule hooks alone, as
    # Claude Code, Codex and OpenCode --with do (hook_files).
    view.kit_hooks, view.plugin_hooks = [], []
    return view


def companion_llm_view(a, agent):
    """companion_view of AGENT --with in a run with --llm, on the model chosen for it (other_agents_llm): the run's
    server, its own model."""
    view = companion_view(a, agent)
    choice = (getattr(a, "other_agents_llm", None) or {}).get(agent)
    if choice and choice.get("on") == "server":
        view.llm = choice["llm"]
        view.__dict__.pop("_llm", None)
        for key in ("_llm_server_models", "_llm_server_vision"):
            view.__dict__.pop(key, None)
    return view


def companion_llm_environment(a):
    """The variables the agents --with get for the run's LLM server (llm.agent_environment of each, as its own
    start sets them), merged with the lead's; ValueError where two agents would need one variable set two ways
    (both could not reach their model then), with what helps."""
    if not getattr(a, "llm", None) or not companions(a):
        return {}
    llm = load_llm_module()
    found = {name: (a.agent, value) for name, value in llm.agent_environment(a, windows=False).items()}
    merged = {}
    for agent in companions(a):
        for name, value in llm.agent_environment(companion_llm_view(a, agent), windows=False).items():
            other = found.get(name)
            if other is not None and other[1] != value:
                raise ValueError(f"--with {agent}: {AGENT_TITLES.get(agent, agent)} and {other[0]} would both need "
                                 f"{name} for the LLM server, set to another value each, in one sandbox. What works: "
                                 f"the same model for both (drop --llm-for {agent}), or {agent} as a helper in a "
                                 f"sandbox of its own: --helper {agent}")
            found[name] = (agent, value)
            merged[name] = value
    return merged


def agent_view(a, agent):
    """A itself for its own agent, companion_view for one --with."""
    return a if agent == a.agent else companion_view(a, agent)


VARIABLE_AGENTS = ("vibe", "zcode")  # no managed directory (variable_companions): variables, files in the HOME


def managed_companions(a):
    """The agents --with that get a read-only configuration of their own, as in their own image (Hermes', DSH's
    patch, Qwen Code's system settings, Goose's, OpenHands', nanobot's, Letta Code's start, OpenCode 2's layer, Pi's
    extension), when the sandbox runs its agent."""
    if not runs_agent(a) or a.probe or getattr(a, "mcp_socket_dir", None):
        return []
    return [agent for agent in companions(a)
            if agent == "hermes" or agent_module(agent) is not None and agent_module(agent).MANAGED_DIR]


def companion_files(a):
    """{path in the session directory: content} of the managed configuration of each agent --with (managed_companions):
    each as its own start writes it for this run (hermes_files, agent_files). Qwen Code's system settings hold the
    run's MCP servers too (its own start passes them as --mcp-config, which the lead does not type)."""
    files = {}
    for agent in managed_companions(a):
        view = companion_llm_view(a, agent) if getattr(a, "llm", None) else companion_view(a, agent)
        found = hermes_files(view) if agent == "hermes" else agent_files(view)
        if agent == "qwen" and a.mcp:
            qwen = load_qwen_module()
            path = f"{qwen.SESSION_DIR}/settings.json"
            settings = json.loads(found[path])
            settings["mcpServers"] = json.loads(qwen.mcp_args(a.mcp, mcp_bridge_args,
                                                              mcp_tool_timeouts(a))[1])["mcpServers"]
            found[path] = json.dumps(settings, indent=2) + "\n"
        files.update(found)
    return files


def companion_managed_mounts(a, session):
    """[(directory in SESSION, target)]: the managed configuration of each agent --with (companion_files), mounted
    read-only where its own image has it (/etc/hermes, /etc/qwen-code ...)."""
    found = []
    for agent in managed_companions(a):
        module = load_hermes_module() if agent == "hermes" else agent_module(agent)
        found.append((Path(session) / module.SESSION_DIR, module.MANAGED_DIR))
    return found


def companion_prelude(a):
    """Shell lines the sandbox runs before its agent for the agents --with that need a step first: Hermes' shared
    metrics question answered (as before each start of Hermes: hermes.start_command), Letta Code's start script
    laying the run's MCP servers into its agents (it then becomes /bin/true; Letta Code keeps its servers per agent).
    [] when the sandbox does not run its agent."""
    lines = []
    if not managed_companions(a):
        return lines
    if "hermes" in companions(a):
        hermes = load_hermes_module()
        lines.append(f"{hermes.shell_quote(hermes.HERMES_PYTHON)} -I "
                     f"{hermes.shell_quote(hermes.MANAGED_DIR + '/' + hermes.TELEMETRY_ANSWER)}")
    if "letta" in companions(a) and (a.mcp or hooks_active(a)):
        # Without rule hooks a failure is said by the script and the lead starts all the same; with them, the
        # sandbox does not start without them (as Letta Code's own start refuses to).
        lines.append(f"python3 -I {load_letta_module().START} /bin/true" + (" || exit 1" if hooks_active(a)
                                                                            else " || true"))
    return lines


def with_companion_prelude(a, command):
    """COMMAND (the sandbox's agent) after companion_prelude's lines, through /bin/sh (exec: the session's program is
    still the agent); COMMAND itself without any."""
    lines = companion_prelude(a)
    if not lines:
        return command
    return ["/bin/sh", "-c", "\n".join([*lines, 'exec "$0" "$@"']), *command]


# Codex in a sandbox that has no login, with nothing else configured for it: Codex's device sign-in runs first, in
# the agent's own terminal (its page and one-time code: the desktop app opens the page in the human's browser and
# shows the code; on a terminal it is opened by hand). Before, Codex showed its own sign-in menu, whose first choice
# (a browser login with a callback to the sandbox's 127.0.0.1:1455) cannot finish from a browser outside the sandbox.
# Decided here for what the start's options say, and in the sandbox for what is there when it runs: a login in its
# HOME (the login store's or the host's copied in, a kept HOME's own), a key in its environment, a model provider of
# its own in its config.toml (a kit's: Codex needs no OpenAI login then), a terminal.
DEVICE_LOGIN_PRELUDE = """if [ -t 0 ] && [ -t 1 ] && [ ! -s "$HOME/.codex/auth.json" ] && \
[ -z "${{OPENAI_API_KEY:-}}${{CODEX_API_KEY:-}}" ] && \
! grep -Eqs '^[[:space:]]*model_provider[[:space:]]*=' "$HOME/.codex/config.toml"; then
  echo "agent-sandbox: Codex has no login in this sandbox: its device sign-in starts now - open the link it shows \
and enter the one-time code (Ctrl-C leaves it out: Codex then asks itself)" >&2
  trap : INT
  if "$0" {options} login --device-auth && [ -s "$HOME/.codex/auth.json" ]; then
    echo "agent-sandbox: signed in; this login stays in this sandbox's HOME - for every Codex sandbox, log in \
once on the host: sandbox-ai login codex" >&2
  else
    echo "agent-sandbox: no login was made; Codex starts without one" >&2
  fi
  trap - INT
fi"""


def device_login_prelude(a):
    """Shell lines the sandbox runs before Codex (its $0) when Codex is the start's own, interactive agent and
    nothing else is configured for its login - no --no-auth, --auth-file, --copy-auth, --auth-from-session,
    --import-codex-auth, --llm, --api-key or --local-config, no model provider of its own (-c model_provider=...),
    the provider's hosts reachable (not --offline or --no-provider-defaults): Codex's device sign-in, if the
    sandbox then has no login (DEVICE_LOGIN_PRELUDE), with
    Codex's telemetry off as for the agent itself. [] otherwise: for every other agent, a task, a probe, a helper."""
    if a.agent != "codex" or a.binary is not None or a.probe or getattr(a, "helper_of", None) or \
            getattr(a, "mcp_socket_dir", None):
        return []
    if auth_mode(a) != "auto" or getattr(a, "api_key", None) or a.local_config or a.offline or \
            a.no_provider_defaults or not interactive_args(a.agent, a.agent_args):
        return []
    if any("model_provider" in str(arg) for arg in a.agent_args):
        return []  # (-c model_provider=...: another provider, chosen for this run)
    return [DEVICE_LOGIN_PRELUDE.format(options=shlex.join(codex_telemetry_args(telemetry_level(a))))]


def with_start_prelude(a, command):
    """COMMAND (the sandbox's agent) after what runs before it at a start - Codex's device sign-in where it has no
    login (device_login_prelude), then companion_prelude's lines - through /bin/sh (exec: the session's program is
    still the agent); COMMAND itself without any. An agent started again in its window (agent_restart_script) gets
    with_companion_prelude's only."""
    lines = [*device_login_prelude(a), *companion_prelude(a)]
    if not lines:
        return command
    return ["/bin/sh", "-c", "\n".join([*lines, 'exec "$0" "$@"']), *command]


def companion_auth(a, agent=None):
    """How the agents --with (or AGENT among them) get their logins: "none" with --no-auth or --llm (the lead's
    choice holds for them); "manual" for AGENT when a --copy writes its login file (that one is kept, never
    replaced by the host's); else "auto": the login store's or the host's default files, when there are any."""
    if a.no_auth or getattr(a, "llm", None):
        return "none"
    targets = {AUTH_TARGETS[agent], *([".claude.json"] if agent == "claude" else [])} if agent else set()
    if any(":" in value and str(PurePosixPath(value.rsplit(":", 1)[1])) in targets for value in a.copy):
        return "manual"
    return "auto"


def companion_logins(a, home):
    """Copy each --with agent's login into HOME (auth_sources, like the lead's automatic mode); a login already in a
    reused HOME is kept. Returns [(source, target)]."""
    copied = []
    if companion_auth(a) == "none":
        return copied
    for agent in companions(a):
        if companion_auth(a, agent) != "auto" or agent in NO_LOGIN_AGENTS:
            continue  # (one without a login of its own: nothing of the host's, e.g. Goose's secrets.yaml)
        for source, dest in auth_sources(agent):
            target = home / dest
            if target.is_symlink():
                raise ValueError(f"Auth destination is a symlink: {dest}")
            if source.is_file() and not target.exists():
                copy_auth_file(source, home, dest)
                copied.append((source, dest))
    return copied


# Agents --with that a running sandbox can take while it runs (sandbox-ai agents add, agents_live.py): their whole
# configuration of a start with --with is environment variables and files in the sandbox HOME, nothing mounted
# read-only (the others' managed configuration is: /etc/hermes, /etc/qwen-code ... - only a new start mounts it), so
# what the start would give them can be given in the running sandbox, by the same functions as at a start.
LIVE_COMPANIONS = ("claude", "codex", "opencode")


def live_companion_refusal(a, agent, record):
    """Why AGENT cannot be added to the running sandbox of RECORD (run.json) as a companion while it runs - A: its
    start's arguments with --with AGENT, checked as a start checks them (mcp.start_arguments) - or None. Only a new
    start gives it then (sandbox-ai resume START --restart --with AGENT): a refusal names what is lacking."""
    title = AGENT_TITLES.get(agent, agent)
    if agent not in LIVE_COMPANIONS:
        managed = (load_hermes_module() if agent == "hermes" else agent_module(agent))
        where = getattr(managed, "MANAGED_DIR", None) if managed is not None else None
        return (f"{title} --with gets a read-only configuration of its own"
                + (f" ({where})" if where else "") + ", which only a start mounts")
    if record.get("backend") != "podman":
        return f"{title} is added while a sandbox runs only with Podman (with Bubblewrap the host's own program is mounted at the start)"
    held = record.get("image_agents")
    if not isinstance(held, list):
        return "the run was started by an older sandbox-ai, which does not say which agents its image holds"
    if agent not in held:
        return f"the sandbox's image holds {', '.join(held) or 'no agent'}, not {title} (a team image has it)"
    if record.get("rule_hooks") or hooks_active(a):
        return (f"rules hold for the agent's own tools in this run: {title}'s rule hooks are read-only "
                "configuration (/etc/claude-code, /etc/codex, the session's OpenCode plugin), which only a start mounts")
    return None


def claude_root_bypass(a):
    """Whether Claude Code in A's sandbox may take its bypass mode as root (IS_SANDBOX=1): its sandbox is one, so for
    every start - with -D, by its own settings or typed in the sandbox's shell (user 2026-12-03: "wir wollen natuerlich
    dangerous feature auch wenn es mit root läuft"); not where -D is refused itself: the mode paranoid and the
    administrator's policy (forbid --dangerously-skip-permissions). Without it Claude ended at once as root when its
    settings asked for the mode, and the terminal showed the sandbox's shell."""
    if getattr(a, "mode", None) == "paranoid":
        return False
    try:
        forbidden = load_policy().get("forbid") or []
    except (OSError, ValueError):
        return False
    return "--dangerously-skip-permissions" not in forbidden


def live_companion_environment(a, agent):
    """The variables a start with --with AGENT (A: its arguments) gives AGENT of its own (agent_environment): its
    telemetry opt-outs at the run's level (telemetry_environment), its variable for --dangerously-skip-permissions,
    OpenCode's configuration layer (its telemetry switches; rule hooks never: live_companion_refusal) and who else
    is in the sandbox. Everything else of the run's environment the sandbox has already."""
    env = dict(TELEMETRY_ENV[agent]["off"])
    if telemetry_level(a) == "strict":
        env.update(TELEMETRY_ENV[agent]["strict"])
    if a.dangerously_skip_permissions:
        env.update(DANGER_ENV[agent])
    if agent == "claude" and claude_root_bypass(a):
        env["IS_SANDBOX"] = "1"
    if agent == "opencode":
        env["OPENCODE_CONFIG_CONTENT"] = json.dumps(OPENCODE_TELEMETRY_CONFIG)
    if getattr(a, "llm", None):  # on the run's LLM server, as a start with --with AGENT sets it (other_agent_llm)
        env.update(load_llm_module().agent_environment(companion_llm_view(a, agent), windows=False))
    env["SANDBOX_AI_COMPANIONS"] = " ".join(companions(a))
    return env


def live_companion_arguments(a, agent):
    """The options AGENT's own command gets as a companion added while the run A goes on, in a run with --llm: what
    its own start would give it for the run's server (llm.agent_arguments: Codex's --profile ...); [] otherwise."""
    if not getattr(a, "llm", None):
        return []
    with contextlib.suppress(ValueError):
        return [str(word) for word in load_llm_module().agent_arguments(companion_llm_view(a, agent))]
    return []


def prepare_live_companion_home(a, agent, home):
    """What a start with --with AGENT (A) prepares for AGENT in the sandbox HOME, done now for a sandbox that runs:
    its defaults (Claude Code's settings, state and trusted workspaces; Codex's trusted workspaces, sandbox mode and
    telemetry keys; OpenCode's model catalog) - the start's own functions, which follow no link the agent put there.
    Its login is NOT copied in: a login refreshed in a sandbox goes back to the login store or this host only for the
    agents its start knew (the write-back the launcher does at the run's end: claude_writeback, store_writeback),
    and a refresh token used up in the sandbox would leave the source's copy invalid. "kept" (a login of its own in
    the HOME), "missing" (it asks in its terminal; a restart with --with AGENT copies it, with its write-back) or
    "none" (--no-auth, --llm, an agent without a login)."""
    home = Path(home)
    if agent == "claude":
        claude_default_settings(home, skip_danger_prompt=a.dangerously_skip_permissions)
        claude_default_state(home, claude_api_keys(a), token=bool(getattr(a, "auth_setup_token", False)))
        claude_trusted_workspaces(a, home)
    if agent == "codex":
        codex_trusted_workspaces(a, home)
        codex_companion_defaults(home)
        codex_telemetry_defaults(home, telemetry_level(a))
        codex_bell_defaults(home)
    if agent == "opencode":
        catalog = opencode_catalog()
        if catalog.is_file() and not (home / ".cache/opencode/models.json").exists():
            copy_private(catalog, home, ".cache/opencode/models.json")
    if getattr(a, "llm", None):  # its configuration of the run's LLM server, as a start with --with AGENT writes it
        load_llm_module().prepare_home(companion_llm_view(a, agent), home, replace_private, update_json_defaults,
                                       CLAUDE_STATE_LIMIT)
    if companion_auth(a, agent) != "auto" or agent in NO_LOGIN_AGENTS:
        return "none"
    return "kept" if any((home / dest).is_file() and not (home / dest).is_symlink()
                         for _, dest in auth_sources(agent)) else "missing"


def live_companion_prelude(a, agent):
    """Shell lines the companion's script runs before AGENT: Codex's device sign-in where it has no login (as the
    lead's start runs it: DEVICE_LOGIN_PRELUDE, its telemetry off; Codex's own sign-in menu would offer a browser
    callback into the sandbox that cannot finish). [] for the others (Claude Code and OpenCode sign in in their own
    terminal)."""
    if agent != "codex" or companion_auth(a, agent) != "auto":
        return []
    return [DEVICE_LOGIN_PRELUDE.format(options=shlex.join(codex_telemetry_args(telemetry_level(a)))).replace(
        '"$0"', "codex")]


# --- the agents --with in terminals of their own ------------------------------------------------------------------------
#
# The user 2026-11-29: "mehrere unterschiedliche agents z.b. codex, claude + qwen 27b in einer session/projekt ... alle
# separat im terminal bedienen ... gleichzeitig zugriff auf alle daten". Every agent --with runs interactively in a
# tmux session of its own in the sandbox (COMPANION_TAB_SESSION, the name an agent added while it runs has too:
# agents_live.TMUX_SESSION), started by the guard with the lead's: inside the same confinement, on the same /work and
# workspaces, behind the same network rules, approvals and MCP servers, in the same HOME (each agent its own
# configuration folders in it, its login as --with copies it in). A session of its own, not a window of the lead's:
# every tmux client of one session shows the same window, so a terminal on the companion would switch the lead's to it
# as well. `sandbox-ai attach NAME --agent AGENT` is its terminal (the app: a tab of its own). The lead still calls it
# in its one-shot mode. A start in this terminal (tmux not detached: no session to attach to) gets a window per
# companion in its tmux session instead (Ctrl-b n). --no-companion-tabs: none, as before 0.2.53.
COMPANION_TAB_SESSION = "agent-{agent}"


def companion_tabs_on(a):
    """The agents --with of the start A get a terminal of their own: tmux runs (a session's, or one in this terminal),
    the sandbox runs its agent (no --binary, no probe, no MCP server or helper), and no --no-companion-tabs."""
    return bool(not getattr(a, "no_companion_tabs", False) and (getattr(a, "tmux_socket_dir", None) or
                                                                 getattr(a, "tmux", None))
                and runs_agent(a) and not a.probe and not getattr(a, "mcp_socket_dir", None)
                and not getattr(a, "helper_of", None))


def companion_tab_agents(a):
    """The agents --with that get a terminal of their own in the run A (companion_tabs_on), in their order."""
    return companions(a) if companion_tabs_on(a) else []


def companion_tab_view(a, agent):
    """The start A as AGENT's own interactive start in its terminal sees it: companion_view (on the model chosen for
    it in a run with --llm: companion_llm_view), its own program (not the lead's --binary)."""
    view = companion_llm_view(a, agent) if getattr(a, "llm", None) else companion_view(a, agent)
    view.binary = None
    return view


def companion_tab_command(a, agent, binary=None):
    """The command of AGENT's terminal in the run A: its interactive program as its own start would run it
    (agent_command of companion_tab_view: its telemetry switches, the run's MCP servers on its command line where it
    takes them there, --dangerously-skip-permissions' flags, on a run's --llm its model's options - Codex's --profile,
    Letta Code's and Pi's --model), after Codex's device sign-in where it has no login (live_companion_prelude).
    BINARY: where the program is (Bubblewrap: the host's, resolved); its name on PATH otherwise."""
    command = agent_command(companion_tab_view(a, agent), binary or agent)
    lines = live_companion_prelude(a, agent)
    if lines:
        command = ["/bin/sh", "-c", "\n".join([*lines, 'exec "$0" "$@"']), *command]
    return command


def companion_tabs(a, binaries=None):
    """[[agent, command]] of the agents --with with a terminal of their own (companion_tab_agents), for the guard
    (runtime.tmux_command: its "companion_tabs"). BINARIES: {agent: path} of the host's programs (Bubblewrap)."""
    return [[agent, companion_tab_command(a, agent, (binaries or {}).get(agent))] for agent in companion_tab_agents(a)]


def companion_tabs_note(a):
    """The line a start with agents --with in terminals of their own says: how to reach each."""
    agents = companion_tab_agents(a)
    if not agents:
        return None
    if getattr(a, "tmux_socket_dir", None):
        name = printable(getattr(a, "start_name", None) or "NAME")
        return ("the agents --with each have a terminal of their own: " + "; ".join(
            f"sandbox-ai attach {name} --agent {agent}" for agent in agents)
            + " (the app: a tab of its own; --no-companion-tabs: none)")
    return ("the agents --with each have a window of their own in this tmux session (Ctrl-b n: "
            + ", ".join(agents) + ")")


def telemetry_level(a):
    """off or strict: --telemetry, else "telemetry" in your defaults file, else off; never below the security mode's
    floor (strict for paranoid; modes.py refuses an option below it). Never on: that level is gone (an old one is
    ignored where it is read: TelemetryOption, load_user_defaults), and anything else counts as off."""
    chosen = getattr(a, "telemetry", None) or getattr(a, "telemetry_default", None) or "off"
    chosen = chosen if chosen in TELEMETRY_LEVELS else "off"
    floor = MODES.MODES.get(getattr(a, "mode", None) or "medium", {}).get("telemetry")
    return floor if floor in TELEMETRY_LEVELS and TELEMETRY_LEVELS.index(floor) > TELEMETRY_LEVELS.index(chosen) \
        else chosen


def telemetry_environment(a):
    """The variables that keep the run's agents (the lead and the agents --with) from reporting to their makers:
    set last (agent_environment), so nothing passed undoes them."""
    level, env = telemetry_level(a), {}
    if not runs_agent(a):
        return env
    for agent in team(a):
        env.update(TELEMETRY_ENV[agent]["off"])
        if level == "strict":
            env.update(TELEMETRY_ENV[agent]["strict"])
    return env


def telemetry_plan(a):
    """The dry run's "telemetry": the level, where it came from and what it sets."""
    level = telemetry_level(a)
    origin = ("--telemetry" if getattr(a, "telemetry", None) else
              str(defaults_file()) if getattr(a, "telemetry_default", None) else "default")
    if level != (getattr(a, "telemetry", None) or getattr(a, "telemetry_default", None) or "off"):
        origin = f"--mode {a.mode}"
    agents = team(a) if runs_agent(a) else []
    return {"level": level, "origin": origin, "environment": sorted(telemetry_environment(a)),
            "opencode_config": OPENCODE_TELEMETRY_CONFIG if "opencode" in agents else None,
            "codex_config": [".".join(filter(None, (table, key))) for table, key, _, _ in codex_telemetry_keys(level)]
            if "codex" in agents else [],
            # Also from the sandbox's shell: each command guarded, each managed configuration pinned (read-only).
            "guarded": {agent: {"command": f"{TELEMETRY_GUARD.COMMAND_DIR}/{agent}",
                                **({"managed": "/".join(TELEMETRY_MANAGED[agent])} if agent in TELEMETRY_MANAGED
                                   else {}),
                                # (an alias another agent of the image has as its own command stays that agent's:
                                # the team image's `opencode` is OpenCode 1's)
                                **({"also": [f"{TELEMETRY_GUARD.COMMAND_DIR}/{alias}"
                                             for alias in TELEMETRY_GUARD.ALIASES[agent]
                                             if alias not in image_agents(a)]}
                                   if agent in TELEMETRY_GUARD.ALIASES else {}),
                                **({"python": f"{TELEMETRY_GUARD.SITE_PACKAGES[agent]}/{TELEMETRY_GUARD.PTH}"}
                                   if TELEMETRY_GUARD.KINDS[agent] == "python" else {})}
                        for agent in telemetry_guarded(a)}}


def unswitchable_telemetry_rules(a):
    """The proxy's rules for the telemetry of A's agent, one whose telemetry is never switchable (its module's): at
    every level."""
    if a.agent == "hermes":
        return load_hermes_module().telemetry_rules()  # Hermes': at every level, never switchable
    if a.agent in ("dsh", "qwen", "openhands"):
        return agent_module(a.agent).telemetry_rules()  # theirs too: at every level, never switchable
    # Goose's (and its model catalog's download unless enabled), nanobot's (and its update check unless enabled),
    # Letta Code's (its hosts and its paths on api.letta.com), OpenCode 2's (remote pairing's, its update check's
    # path), Pi's (its report and bug paths, gists unless share).
    return agent_module(a.agent).telemetry_rules(a)


def telemetry_rules(a):
    """The ruleset "telemetry" (every run with the proxy: telemetry is always off): the agents' telemetry to the hosts
    they need anyway is refused even if an agent ignores its switches. Not for hosts passed unopened
    (--no-inspect), whose paths the proxy cannot see. Hermes' telemetry hosts at every level: never switchable
    (hermes.telemetry_rules; hermes.check_telemetry refuses a start that would open or hide them)."""
    if not proxy_enabled(a) or a.offline:
        return None
    # The switchable ones for the agents the run starts and the others of its team image (Claude Code, Codex and
    # OpenCode are in every one: each can be typed in its shell); those never switchable (below) for every start of
    # their image, --binary too: a program started there (a shell, the agent from it) is that agent all the same.
    rules = [{"id": f"telemetry-{agent}-{number}", "host": host, "path": path, "decision": "deny",
              "reason": f"--telemetry {telemetry_level(a)}: {agent}'s telemetry"}
             for agent in image_agents(a) for number, (host, path) in enumerate(TELEMETRY_PATHS.get(agent, []), 1)
             if not any(host_matches_any(host, value) for value in a.no_inspect)] \
        if runs_agent(a) else []
    # Every agent of the sandbox whose telemetry is never switchable: the start's and those --with as their own starts
    # have them; the others of its team image (they can be typed in its shell) their telemetry's and what is never
    # opened - not what a feature of theirs would open (Pi's gists, Goose's model catalog), which the run's agents
    # may need.
    for agent in image_agents(a):
        if agent in UNSWITCHABLE_TELEMETRY:
            found = unswitchable_telemetry_rules(agent_view(a, agent) if agent in team(a)
                                                 else companion_view(a, agent, strict=False))
            rules += found if agent in team(a) else [rule for rule in found if rule["id"].startswith(
                f"telemetry-{agent}-") or rule["id"].startswith(f"{agent}-never-")]
    return {"version": 1, "description": "the agents' telemetry (--telemetry)", "http": rules} if rules else None


def codex_telemetry_keys(level):
    return CODEX_TELEMETRY["off"] + (CODEX_TELEMETRY["strict"] if level == "strict" else [])


def codex_telemetry_args(level):
    """Codex's -c overrides of its telemetry keys: they win over every config.toml (the lead's command line)."""
    return [value for table, key, _, literal in codex_telemetry_keys(level)
            for value in ("-c", f"{'.'.join(filter(None, (table, key)))}={literal}")]


CODEX_TELEMETRY_TABLES = ("analytics", "feedback", "otel")


def check_codex_telemetry_args(a):
    """Codex's own -c/--config arguments may not set its telemetry keys (they would win over the launcher's):
    ValueError naming the argument."""
    if a.agent != "codex":
        return
    args = list(a.agent_args)
    options = args[:args.index("--")] if "--" in args else args
    names = {".".join(filter(None, (table, key))) for table, key, _, _ in codex_telemetry_keys(telemetry_level(a))}
    for index, value in enumerate(options):
        if value in ("-c", "--config"):
            override = options[index + 1] if index + 1 < len(options) else ""
        elif value.startswith("--config="):
            override = value[len("--config="):]
        elif value.startswith("-c") and len(value) > 2:
            override = value[2:].lstrip("=")
        else:
            continue
        key = re.sub(r"\s+", "", override.partition("=")[0]).replace('"', "")
        if key in names or key.split(".", 1)[0] in CODEX_TELEMETRY_TABLES:
            raise ValueError(f"Codex's telemetry is always off: drop {printable(value)} "
                             f"{printable(override) if value in ('-c', '--config') else ''}".rstrip()
                             + " from its arguments (sandbox-ai sets its analytics, feedback, otel and update keys)")


TOML_TABLE_HEADER = r"^[ \t]*\[[ \t]*{name}[ \t]*\][ \t]*(?:#[^\n]*)?$"


_quic_module = None


def load_quic_module():
    """quic_extras.py (the HTTP/3 gateway's parts on the host), loaded once."""
    global _quic_module
    if _quic_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_quic_extras", HERE / "quic_extras.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _quic_module = loaded
    return _quic_module


def quic_folder(a):
    """The folder of the HTTP/3 gateway's parts for the start A (mounted read-only at /sandbox/quic: stage 2), or None:
    stage 1 alone (runtime_18_quic.py) - Bubblewrap, a remote Podman, a run behind Tor (no UDP), a probe, parts not
    fetched (said in one line, once for each sandbox/quic.lock: `sandbox-ai doctor --fix` fetches them)."""
    if "quic_folder_found" in vars(a):
        return a.quic_folder_found
    found = None
    if getattr(a, "backend", None) == "podman" and not getattr(a, "podman_url", None) and not tor_run(a) \
            and not getattr(a, "probe", False):
        q = load_quic_module()
        found = q.present()
        if found is None:
            with contextlib.suppress(OSError, ValueError):
                q.note_missing(lambda text: print(f"agent-sandbox: note: {text}", file=sys.stderr))
    a.quic_folder_found = found
    return found
