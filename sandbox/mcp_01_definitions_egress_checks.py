# Part 1 of 6 of sandbox/mcp.py: not a module. mcp.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of mcp.py.
def launcher():
    global _launcher
    if _launcher is None and _launcher_source is not None:
        _launcher = _launcher_source()
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_mcp", HERE / "agent_sandbox.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _launcher is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _launcher = loaded
    return _launcher


def shown_text(text):
    """launcher().printable, without loading the launcher for it (a test keeps both the same): TEXT safe for a
    terminal, control, bidi and other non-printable characters escaped."""
    return "".join(c if c in "\n\t" or c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256
                   else f"\\u{ord(c):04x}" for c in str(text))


# What a listing reads for every server - the catalog's pins and recommended limits as last read here, your defaults'
# egress settings, the folder of the servers' states - read once while it runs (server_list: 80 servers read the 30 KB
# catalog file 270 times and listed the state folder 400 times; performance 0.2.92). Outside one, read when asked.
_LISTING = threading.local()


@contextlib.contextmanager
def listing_reads():
    """While this runs (on this thread), read_once reads each thing once."""
    outer = getattr(_LISTING, "memo", None)
    if outer is None:
        _LISTING.memo = {}
    try:
        yield
    finally:
        if outer is None:
            _LISTING.memo = None


def read_once(key, read):
    """READ() - once per KEY while a listing runs (listing_reads), else each time. What READ raises is not kept."""
    memo = getattr(_LISTING, "memo", None)
    if memo is None:
        return read()
    if key not in memo:
        memo[key] = read()
    return memo[key]


def json_read_once(path):
    """json.loads of the file PATH (read_once)."""
    return read_once(("json", str(path)), lambda: json.loads(Path(path).read_text()))


def forbidden():
    # Server sandboxes never get credentials, sessions, tmux or nested MCP.
    return launcher().CONFIG_FORBIDDEN + ("--mcp", "--mcp-limits", "--mcp-mount", "--mcp-env", "--mcp-service",
                                          "--mcp-socket-dir",
                                          "--tmux",
                                          "--copy-auth", "--auth-file", "--auth-from-session",
                                          "--import-codex-auth", "--copy", "--probe", "--binary", "--state-dir",
                                          "--gui-wayland", "--git-token-env", "--git-token-file",
                                          "--git-credentials", "--git-token-secret", "--git-identity",
                                          "--kit", "--kit-dir", "--skip-kit", "--helper",
                                          "--backend", "--podman-url",  # always the agent's own
                                          "--dangerously-skip-permissions")


def validated(servers, source):
    if not isinstance(servers, dict):
        raise ValueError(f"{source}: MCP servers must be an object of NAME: definition")
    result = {}
    for name, definition in servers.items():
        # (MCP_NAME_PATTERN: the launcher's MCP_NAME, a test keeps both the same - a listing loads no launcher for it)
        if not re.fullmatch(MCP_NAME_PATTERN, name):
            raise ValueError(f"{source}: invalid MCP server name {name!r}")
        if isinstance(definition, dict) and image_kind(definition):
            if "service_link" in definition:  # (a start's own, for its run: never a definition's)
                raise ValueError(f"{source}: {name}: service_link is set by a start (--mcp-service), not a definition")
            if "session" in definition:  # (a start's own: with_start_session)
                raise ValueError(f"{source}: {name}: session is set by a start, not a definition")
            result[name] = validated_image(definition, f"{source}: {name}")
            continue
        if not isinstance(definition, dict) or set(definition) - KEYS:
            raise ValueError(f"{source}: {name}: allowed keys are {sorted(KEYS)}")
        command, options = definition.get("command"), definition.get("options", [])
        if not isinstance(command, list) or not command or not all(isinstance(v, str) for v in command):
            raise ValueError(f"{source}: {name}: command must be a non-empty list of strings")
        if not isinstance(options, list) or not all(isinstance(v, str) for v in options):
            raise ValueError(f"{source}: {name}: options must be a list of strings")
        options = launcher().canonical_options(options)  # -S/dir is --state-dir /dir
        for value in options:
            if any(value == flag or value.startswith(flag + "=") for flag in forbidden()):
                raise ValueError(f"{source}: {name}: option {value} is not allowed for an MCP server")
        if definition.get("agent", "codex") not in launcher().AUTH_TARGETS:
            raise ValueError(f"{source}: {name}: agent must be codex, claude or opencode")
        if not isinstance(definition.get("workspace", ""), str):
            raise ValueError(f"{source}: {name}: workspace must be a path")
        # A relative path would resolve against each agent's own directory, while the running
        # server is shared by definition: another project's files could reach this agent.
        relative = launcher().relative_paths(options)
        workspace = definition.get("workspace")
        if workspace and not os.path.isabs(os.path.expanduser(workspace)):
            relative.append(f"workspace {workspace}")
        if relative:
            raise ValueError(f"{source}: {name}: use absolute paths (or ~/...), not: {', '.join(relative)}")
        if "tool_timeout" in definition:
            checked_tool_timeout(definition["tool_timeout"], f"{source}: {name}")
        result[name] = {**definition, "options": options} if "options" in definition else definition
    return result


def validated_image(definition, where):
    """A container definition with every value checked (it becomes a podman command line)."""
    if set(definition) - IMAGE_KEYS:
        raise ValueError(f"{where}: allowed keys of an image server are {sorted(IMAGE_KEYS)}")
    if "remote" in definition:  # (hosted on the internet, reached by the relay: no image, nothing of a container)
        return remote_module().checked(definition, where)
    if not image_kind(definition):
        raise ValueError(f"{where}: an image server needs its image (Podman) or its rootfs (Bubblewrap)")
    image = definition.get("image")
    if "image" in definition and (not isinstance(image, str) or not IMAGE_REF.fullmatch(image)):
        raise ValueError(f"{where}: image must be REGISTRY/PATH@sha256:<64 hex>, pinned by digest")
    if "rootfs" in definition:
        rootfs_module().validated(definition["rootfs"], where)
        if definition.get("vpn"):
            raise ValueError(f"{where}: a VPN is for the Podman form of a server (drop rootfs or vpn)")
    if definition.get("network") in NETWORK_ALIASES:  # written in the new words: stored as before
        definition = {**definition, "network": network_value(definition["network"])}
    check_egress(definition, where)
    mounts = definition.get("mounts", [])
    if not isinstance(mounts, list) or len(mounts) > 8:
        raise ValueError(f"{where}: mounts must be a list of at most 8 folders")
    targets = set()
    for mount in mounts:
        if not isinstance(mount, dict) or set(mount) - {"target", "host", "mode"}:
            raise ValueError(f"{where}: a mount is {{target, host, mode}}")
        target, host, mode = mount.get("target"), mount.get("host"), mount.get("mode", "ro")
        if not isinstance(target, str) or not MOUNT_TARGET.fullmatch(target) or ".." in target.split("/") \
                or target in targets:
            raise ValueError(f"{where}: mount target {target!r} is not a distinct absolute path")
        if not isinstance(host, str) or (host not in FOLDER_MARKERS and not os.path.isabs(os.path.expanduser(host))) or \
                any(c in host for c in (",", "\n", "\r", "\0", ":")):
            raise ValueError(f"{where}: mount host {host!r} must be an absolute path without , or :")
        if host in SESSION_MARKERS and (target != WORKSPACE_TARGET or mode != "rw"):
            raise ValueError(f"{where}: {host} (a folder of the session) is for /work, and writable")
        if mode not in ("ro", "rw"):
            raise ValueError(f"{where}: mount mode must be ro or rw")
        targets.add(target)
    check_variables(definition, where)
    checked_memory(definition.get("memory", "512m"), where)
    if "cpus" in definition:
        checked_cpus(definition["cpus"], where)
    if "tmp" in definition:
        checked_tmp(definition["tmp"], where)
    check_tmp_fits({"memory": str(definition.get("memory", "512m")).lower(),
                    "tmp": str(definition.get("tmp", IMAGE_DEFAULTS["tmp"])).lower()}, where)
    pids = definition.get("pids", 128)
    if isinstance(pids, bool) or not isinstance(pids, int):  # a number in the file, not text
        raise ValueError(f"{where}: pids must be 16-4096")
    checked_pids(pids, where)
    for key in ("description", "source", "catalog"):
        if key in definition and not isinstance(definition[key], str):
            raise ValueError(f"{where}: {key} must be text")
    if "tool_timeout" in definition:
        checked_tool_timeout(definition["tool_timeout"], where)
    if "built" in definition:
        checked_built(definition, where)
    if "pid1" in definition:
        checked_pid1(definition["pid1"], where)
    if "scope" in definition and (definition["scope"] != "session" or definition.get("network") != "full"):
        raise ValueError(f"{where}: scope is session, for a server of the network egress-all (--network session)")
    if "tls_check" in definition and (not isinstance(definition["tls_check"], bool) or
                                      definition.get("network") != "full"):
        raise ValueError(f"{where}: tls_check is true or false, for a server of the network egress-all (--tls-check)")
    if "tmp_exec" in definition and definition["tmp_exec"] is not True:
        raise ValueError(f"{where}: tmp_exec must be true (its /tmp may run programs) or left out")
    if "vpn" in definition:
        if not isinstance(definition["vpn"], str) or not re.fullmatch(launcher().VPN_PROFILE_NAME, definition["vpn"]):
            raise ValueError(f"{where}: vpn must name a VPN profile (sandbox-ai vpn list)")
        if definition.get("network", "none") == "none":
            raise ValueError(f"{where}: a VPN needs network egress-all (without network nothing would use it)")
    if "endpoint" in definition:
        try:
            burp_module().http_module().checked_url(definition["endpoint"], lan=endpoints_module().is_lan(definition))
        except ValueError as exc:
            raise ValueError(f"{where}: {exc}") from None
        if definition.get("network", "none") != "none" or definition.get("mounts") or variables_of(definition) or \
                any(key in definition for key in ("hosts", "allow_private", "allow_tcp", "allow_hosts", "vpn", "pid1",
                                                  "tmp_exec")):
            raise ValueError(f"{where}: a server reached at its endpoint runs no container: network none, no folders, "
                             "variables, hosts or VPN")
    if "burp" in definition:
        burp_module().checked_record(definition["burp"], definition, where)
    if "endpoint_entry" in definition:
        endpoints_module().checked_record(definition["endpoint_entry"], definition, where)
    if "endpoint_token" in definition:
        if "endpoint" not in definition:
            raise ValueError(f"{where}: endpoint_token is for a server reached at its endpoint")
        endpoints_module().checked_token_name(definition["endpoint_token"], where)
    if "own_rules" in definition:
        checked_own_rules(definition["own_rules"], where)
    if "service_link" in definition:
        checked_service_link(definition["service_link"], where)
    if "session" in definition:
        held = definition["session"]
        if not isinstance(held, dict) or set(held) - {"key", "kind"} or \
                held.get("kind") not in ("start", "run") or not isinstance(held.get("key"), str):
            raise ValueError(f"{where}: session is {{key, kind}} of the start that uses the server")
    if "ssh_key" in definition:
        held = definition["ssh_key"]
        if not isinstance(held, dict) or set(held) - {"name", "mode"} or not isinstance(held.get("name"), str) or \
                not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,26}", held["name"]) or held.get("mode") not in ("mcp", "agent"):
            raise ValueError(f"{where}: ssh_key is {{name, mode}} (sandbox-ai ssh-keys)")
    return definition


def checked_own_rules(rules, name):
    """A catalog entry's (or a definition's) own RULES for server NAME checked: a ruleset of MCP rules and untrusted
    sources that name only this server (endpoints.checked_rules); ValueError otherwise."""
    return endpoints_module().checked_rules(rules, name)


def checked_built(definition, where):
    """DEFINITION's "built" (an image built here: mcp add --build) checked: its commit, repository, path and the source
    archive's hash, and never signed ("signed_by" null): nothing built here is presented as signed."""
    built = definition["built"]
    if not isinstance(built, dict) or set(built) - set(BUILT_KEYS) or \
            not all(isinstance(built.get(key), str) and built[key].isprintable() and len(built[key]) <= 1024
                    for key in BUILT_KEYS) or not re.fullmatch(r"[0-9a-f]{40}", built["commit"]) or \
            not re.fullmatch(r"[0-9a-f]{64}", built["archive_sha256"]):
        raise ValueError(f"{where}: built is {{commit (40 hex), repository, path, archive_sha256 (64 hex), at}}")
    if definition.get("signed_by") is not None:
        raise ValueError(f"{where}: an image built here is never signed (signed_by must be null)")
    if "image" not in definition or "rootfs" in definition:
        raise ValueError(f"{where}: a server built here is its image, for Podman")


_egress = None


_hostinit = None


def hostinit_module():
    """hostinit.py: whether Podman's --init works on this host (its init binary catatonit), and what a container gets
    instead, loaded once."""
    global _hostinit
    if _hostinit is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_hostinit", HERE / "hostinit.py")
        with LOADING:
            if _hostinit is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _hostinit = loaded
    return _hostinit


def image_init(name, definition, found=None):
    """Whether the container of the image server NAME (DEFINITION) is started with Podman's --init (hostinit.
    wants_init): not with "pid1": "server" (the server is PID 1 and reaps its children itself); else where this host
    has Podman's init binary (catatonit as PID 1 holds the MCP pipes and reaps what the server starts) - on a Mac it
    is podman machine's, taken as there; without it only an image whose ENTRYPOINT is an init runs without --init,
    and any other is refused (ValueError: what is missing, the package command) - never a silently weaker start."""
    return hostinit_module().wants_init(f"MCP server {name}", image=definition.get("image"),
                                        own_pid1=server_is_pid1(definition), local=sys.platform != "darwin",
                                        found=found)


def egress_module():
    """mcp_egress.py: each connection's egress guard, and vpn_runtime.py's rules through it."""
    global _egress
    if _egress is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_egress", HERE / "mcp_egress.py")
        with LOADING:
            if _egress is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _egress = loaded
    return _egress


_machine = None


def machine_module():
    """mcp_machine.py: on macOS an image server's bridge in podman machine's VM, its Linux host."""
    global _machine
    if _machine is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_machine", HERE / "mcp_machine.py")
        with LOADING:
            if _machine is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _machine = loaded
    return _machine


# A definition's hosts and released targets checked as vpn_runtime.py checks them (egress_host, egress_endpoint,
# egress_network - the same code, a test keeps them the same): reading the definitions (every `mcp list`, which the app
# asks every few seconds, `mcp show`) loads no vpn_runtime.py and its ssl and http.client for it (performance 0.2.92).
DEFINITION_HOST = LazyRegex(r"(?=.{1,253}:)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                            r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+:[0-9]{1,5}")
DEFINITION_ENDPOINT = LazyRegex(r"\[([0-9A-Fa-f:.]+)\]:([0-9]{1,5})|([0-9.]+):([0-9]{1,5})")
DEFINITION_MAPPED = "::ffff:0:0/96"


def definition_host(value):
    """vpn_runtime.egress_host: (name, port) of a host "NAME:PORT"; ValueError otherwise."""
    text = str(value)
    if not DEFINITION_HOST.fullmatch(text):
        raise ValueError(f"{text[:80]!r} is not a host of the form NAME:PORT (api.example.com:443)")
    name, _, port = text.rpartition(":")
    if not 0 < int(port) < 65536:
        raise ValueError(f"{text}: the port must lie between 1 and 65535")
    return name.lower(), int(port)


def definition_endpoint(value):
    """vpn_runtime.egress_endpoint: (address, port) of "ADDRESS:PORT", "[IPV6]:PORT" or a pair; ValueError otherwise."""
    if isinstance(value, (list, tuple)) and len(value) == 2:
        address, port = value
    else:
        text = str(value)
        match = DEFINITION_ENDPOINT.fullmatch(text)
        if not match:
            raise ValueError(f"{text[:80]!r}: give ADDRESS:PORT ([ADDRESS]:PORT for IPv6), e.g. 192.168.1.20:8080")
        address, port = (match[1], match[2]) if match[1] else (match[3], match[4])
    ip = ipaddress.ip_address(str(address))
    if isinstance(port, bool) or not 0 < int(port) < 65536:
        raise ValueError(f"{value}: the port must lie between 1 and 65535")
    return str(ip), int(port)


def definition_network(value):
    """vpn_runtime.egress_network: the network VALUE names, an IPv4-mapped one as its IPv4 network."""
    net = ipaddress.ip_network(str(value), strict=False)
    if net.version == 6 and net.subnet_of(ipaddress.ip_network(DEFINITION_MAPPED)):
        net = ipaddress.ip_network((int(net.network_address) & 0xFFFFFFFF, net.prefixlen - 96))
    return net


def checked_hosts(hosts, where):
    """HOSTS (a catalog entry's ["NAME:PORT"]) as an allowlist server keeps them; ValueError otherwise."""
    if not isinstance(hosts, list) or not hosts or len(hosts) > HOSTS_LIMIT:
        raise ValueError(f"{where}: an allowlist server needs its hosts (NAME:PORT, its catalog entry's; at most "
                         f"{HOSTS_LIMIT})")
    for host in hosts:
        if not isinstance(host, str):
            raise ValueError(f"{where}: hosts: each is NAME:PORT")
        try:
            definition_host(host)
        except ValueError as exc:
            raise ValueError(f"{where}: hosts: {exc}") from None
    return list(hosts)


def checked_allowed(key, values, where):
    """VALUES of allow_private (networks of yours, not all addresses), allow_tcp (ADDRESS:PORT) or allow_hosts
    (NAME:PORT, a targets server's) as a definition keeps them (their text, as given); ValueError otherwise."""
    if not isinstance(values, list) or len(values) > EGRESS_LIST_LIMIT or \
            not all(isinstance(value, str) for value in values):
        raise ValueError(f"{where}: {key} must be a list of at most {EGRESS_LIST_LIMIT} values")
    for value in values:
        try:
            if key == "allow_tcp":  # (a metadata service too, in any notation: said with a warning - metadata_said)
                definition_endpoint(value)
            elif key == "allow_hosts":
                definition_host(value)
            elif definition_network(value).prefixlen == 0:  # (::ffff:0:0/96 is every IPv4 address)
                raise ValueError(f"{value} is every address: give --network lan instead")
        except ValueError as exc:
            raise ValueError(f"{where}: {key}: {exc}") from None
    return list(values)


def check_egress(definition, where):
    """The network of an image server DEFINITION (NETWORKS) with its hosts and the parts of your network it may
    reach, checked; ValueError otherwise."""
    network = definition.get("network", "none")
    if network not in NETWORKS:
        raise ValueError(f"{where}: network must be {NETWORK_CHOICES_TEXT}")
    if network == "allowlist":
        checked_hosts(definition.get("hosts"), where)
    elif "hosts" in definition:
        raise ValueError(f"{where}: hosts: only an allowlist server has hosts of its own")
    if "allow_hosts" in definition:
        if network != "targets":
            raise ValueError(f"{where}: allow_hosts: only a targets server keeps names you released (--network "
                             "targets); give the others --allow-tcp IP:PORT")
        checked_allowed("allow_hosts", definition["allow_hosts"], where)
    for key in ("allow_private", "allow_tcp"):
        if key in definition:
            if network == "none":
                raise ValueError(f"{where}: {key}: a server without network reaches nothing")
            checked_allowed(key, definition[key], where)


class ListAppend(argparse._AppendAction):
    """--allow-private and --allow-tcp of mcp add|set: one or more in a value, separated by commas or spaces (as the
    launcher's allow-type options take them); a value without any is refused. Each is checked where it is kept."""

    def __call__(self, parser, namespace, values, option_string=None):
        items = list(dict.fromkeys(item for item in re.split(r"[\s,]+", str(values)) if item))
        if not items:
            raise argparse.ArgumentError(self, "no value (one or more, separated by commas or spaces)")
        setattr(namespace, self.dest, [*(getattr(namespace, self.dest, None) or []), *items])


def image_kind(definition):
    """Whether DEFINITION is served by the relay beside the agent, not by a command in a launcher's sandbox: an image
    server (Podman), a rootfs one (Bubblewrap) or a remote one (hosted on the internet: mcp_remote.py)."""
    return isinstance(definition, dict) and ("image" in definition or "rootfs" in definition or "remote" in definition)


def is_remote(definition):
    """Whether DEFINITION is a remote MCP server hosted on the internet (mcp_remote.py)."""
    return isinstance(definition, dict) and isinstance(definition.get("remote"), dict)


_remote = None


def remote_module():
    """mcp_remote.py (remote MCP servers: their definitions, logins, the relay's command), loaded once."""
    global _remote
    if _remote is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_remote", HERE / "mcp_remote.py")
        with LOADING:
            if _remote is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _remote = loaded
    return _remote


def endpoint_network_text(definition):
    """The network of a server reached at its endpoint (Burp's host mode, an endpoint entry's machine of yours): none
    of its own - no container of it runs here; the relay reaches exactly that address and port."""
    if is_remote(definition):
        return remote_module().network_text(definition)
    where = re.sub(r"^[a-z]+://", "", str(definition.get("endpoint") or "")).split("/", 1)[0]
    return f"none of its own (the relay reaches exactly {where}, that address and port)"


def endpoint_refusal(name, definition, what):
    """Why WHAT (--network, --allow-*, mcp allow) is refused for server NAME reached at its endpoint."""
    return (f"MCP server {name} is reached at its endpoint ({definition.get('endpoint')}): it runs no container here, "
            f"so it has no network of its own - {what} {'do' if ' and ' in what else 'does'} not apply; the relay "
            "reaches exactly that address and port")


def network_label(definition):
    """An image server's network for people, in the agents' words: "egress-all (the internet, not your LAN)",
    "allowlist (only A:443, ...)", "lan (the internet and your LAN)", "offline", and the parts of your network opened
    to it; one reached at its endpoint: endpoint_network_text."""
    if isinstance(definition, dict) and definition.get("endpoint"):
        return endpoint_network_text(definition)
    network = network_value(definition.get("network", "none"))
    label = NETWORK_LABELS.get(network, str(network))
    if network == "full":
        label = egress_label(definition)
    if network == "allowlist":
        label += f" (only {', '.join(definition.get('hosts') or [])})"
    opened = [*definition.get("allow_hosts", []), *definition.get("allow_private", []),
              *definition.get("allow_tcp", [])]
    if network == "targets":
        return "targets (" + (", ".join(opened) if opened else "nothing released yet") + ")"
    return label + (f" + {', '.join(opened)}" if opened and network != "none" else "")


def egress_settings():
    """Your defaults' mcp_egress_default and mcp_tls_check as mcp_egress.settings reads them now."""
    def read():
        try:
            return egress_module().settings()
        except Exception:  # noqa: BLE001 - not read: sandbox-ai's own defaults
            return {"egress": "session", "tls_check": False}
    return read_once("egress-settings", read)


def egress_goes_to_internet(definition):
    """Whether the egress-all server DEFINITION reaches the whole internet now: it follows your default (mcp_egress_default
    internet) and did not choose its session (--network session)."""
    return network_value(definition.get("network", "none")) == "full" and definition.get("scope") != "session" and \
        egress_settings()["egress"] == "internet"


def tls_check_on(definition):
    """Whether the TLS name check applies to the egress-all server DEFINITION now: its own --tls-check, else your default
    mcp_tls_check - for a server that is the session's, and not behind a VPN (no relay runs there:
    mcp_egress.egress_config)."""
    if network_value(definition.get("network", "none")) != "full" or egress_goes_to_internet(definition) or \
            definition.get("vpn"):
        return False
    wanted = definition.get("tls_check")
    return bool(egress_settings()["tls_check"] if wanted is None else wanted)


def egress_label(definition):
    """The label of an egress-all server's network: what it reaches now - its session's (asking for the rest), or, where
    your default says internet and it did not choose its session, the whole internet - and the TLS name check."""
    if definition.get("scope") == "session":
        label = NETWORK_LABELS["session"]
    elif egress_goes_to_internet(definition):
        label = "egress-all (the whole internet, not your LAN: your default mcp_egress_default)"
    else:
        label = NETWORK_LABELS["full"]
    return label + (" + TLS name check" if tls_check_on(definition) else "")


def egress_note(name, definition, entry=None):
    """What `mcp list`, `mcp add` and doctor say of the network of the image server NAME (DEFINITION; ENTRY: its
    catalog entry, where known), or None: one that reaches your network (lan, allow_private, allow_tcp), and a full
    server whose catalog entry needs only its hosts (switch to them)."""
    network = definition.get("network", "none")
    opened = [*definition.get("allow_private", []), *definition.get("allow_tcp", [])]
    if network == "targets":
        if not opened and not definition.get("allow_hosts"):
            return (f"MCP server {name} reaches nothing yet (--network targets): release its target - sandbox-ai mcp "
                    f"set {name} --allow-tcp IP:PORT (or --allow-host NAME:PORT, --allow-private CIDR); while it "
                    f"runs: sandbox-ai mcp allow {name} --allow-tcp IP:PORT")
        return None
    if network == "lan":
        return (f"MCP server {name} reaches your local network and this host (--network lan); only the clouds' metadata "
                f"service is refused. Back to the internet alone: sandbox-ai mcp set {name} --network egress-all")
    if network == "internet":
        return (f"MCP server {name} reaches the whole public internet (--network internet), whatever its session's "
                f"allow-list says; back to the session's own: sandbox-ai mcp set {name} --network session")
    if egress_goes_to_internet(definition):
        return (f"MCP server {name} reaches the whole public internet (egress-all follows your default "
                "mcp_egress_default internet), whatever its session's allow-list says; keep it to its session: "
                f"sandbox-ai mcp set {name} --network session")
    if network != "none" and opened:
        return (f"MCP server {name} reaches {', '.join(opened)} of your network (--allow-private/--allow-tcp); the "
                "rest of it stays closed")
    if network in ("full", "allowlist") and not opened and str((definition.get("env_values") or {}).get(
            "ALLOW_PRIVATE_TARGETS", "")).strip().lower() not in ("", "0", "false", "no"):
        # (the way to reach your own network before 0.1.98: such a server reaches none of it now)
        return (f"MCP server {name} has ALLOW_PRIVATE_TARGETS=1 for targets in your local network, but its network is "
                "the internet, not your local network (since 0.1.98), so it reaches none of them: open the part it "
                f"needs with sandbox-ai mcp set {name} --allow-private 192.168.1.0/24 (or --allow-tcp IP:PORT; all of "
                "your network: --network lan)")
    if network == "full" and isinstance(entry, dict) and entry.get("network") == "allowlist" and entry.get("hosts"):
        return (f"MCP server {name} reaches the whole internet, while its catalog entry needs only "
                f"{', '.join(map(str, entry['hosts']))}: sandbox-ai mcp set {name} --network allowlist keeps it to them")
    if network == "full" and (own_target_entry(entry) or definition.get("source") in OWN_TARGET_SERVERS or
                              target_specs(definition, entry) is not None):
        targets = given_targets(definition, target_specs(definition, entry) or [])[0]
        words = release_args(targets, definition)
        return (f"MCP server {name} reaches the whole internet, while it needs only its own target: "
                + (f"sandbox-ai mcp set {name} --network targets {' '.join(words)} keeps it to "
                   f"{', '.join([*[t['value'] for t in targets], *opened])}" if words else
                   f"sandbox-ai mcp set {name} --network targets --allow-host NAME:PORT (or --allow-tcp IP:PORT) "
                   "keeps it to what you release"))
    return None


def nothing_released_notes(servers, names):
    """What a start says of its targets servers (SERVERS as the start runs them, NAMES its own) that have nothing
    released and no link: they reach nothing - the command that releases what they were given (given_targets), or
    the placeholder."""
    notes = []
    for name in names:
        definition = servers.get(name)
        if not isinstance(definition, dict) or network_value(definition.get("network")) != "targets" or \
                released_values(definition) or definition.get("service_link"):
            continue
        targets = given_targets(definition, target_specs(definition) or [])[0]
        words = " ".join(release_args(targets)) or "--allow-tcp IP:PORT"
        given = (f" (the address{'es' if len(targets) > 1 else ''} you gave it as "
                 f"{' and '.join(dict.fromkeys(t['variable'] for t in targets))})" if targets else "")
        notes.append(f"MCP server {name} reaches nothing (--network targets, nothing released): sandbox-ai mcp allow "
                     f"{name} {words} while it runs{given}, or sandbox-ai mcp set {name} {words} for every start")
    return notes


def switch_fixes(servers, names, own=None):
    """The fixes (fixes.py, kind mcp-network) that keep an egress-all server of the start whose target is your own
    (target_specs) to its target: `mcp set NAME --network targets` with what it was given (given_targets) and what it
    released already - offered and done by --fix where that is known; else only shown (manual), never taken: it would
    reach nothing. OWN: the names of your mcp.json (only those are set)."""
    fixes = fixes_module()
    own = set(read_config()[1]) if own is None else set(own)
    found = []
    for name in names:
        definition = servers.get(name)
        if name not in own or not isinstance(definition, dict) or "image" not in definition and \
                "rootfs" not in definition or network_value(definition.get("network")) != "full" or \
                definition.get("vpn") or target_specs(definition) is None:
            continue
        targets = given_targets(definition, target_specs(definition) or [])[0]
        words = release_args(targets, definition)
        reached = [*[t["value"] for t in targets], *released_values(definition)]
        missing = f"MCP server {name} reaches the whole internet but needs only " + (
            ", ".join(dict.fromkeys(reached)) if reached else "its own target")
        if words:
            found.append(fixes.fix("mcp-network", name, missing, "keep it to that (--network targets)",
                                   [["sandbox-ai", "mcp", "set", name, "--network", "targets", *words]],
                                   duration="seconds"))
        else:
            found.append(fixes.fix("mcp-network", name, missing, "keep it to its target (--network targets)",
                                   manual=f"its target is not known here: sandbox-ai mcp set {name} --network targets "
                                          "--allow-host NAME:PORT (or --allow-tcp IP:PORT) - the address yours to give"))
    return found


def own_target_entry(entry):
    """Whether catalog ENTRY is one of a server whose target is your own (TARGETS_KEY, or OWN_TARGET_SERVERS of
    sandbox-ai's own catalog): `mcp add` gives it the network targets."""
    if not isinstance(entry, dict):
        return False
    if isinstance(entry.get(TARGETS_KEY), dict):
        return True
    # (by its id alone: an id of sandbox-ai's own catalog; another catalog's entry with that id is tightened too)
    return entry.get("id") in OWN_TARGET_SERVERS


def checked_target_specs(value):
    """VALUE as a "targets" key's "from" (TARGET_FORMS), checked: [{"variable", "form", ...}]; ValueError otherwise."""
    if not isinstance(value, list) or len(value) > 8:
        raise ValueError("targets: from is a list of at most 8 {variable, form}")
    found = []
    for spec in value:
        if not isinstance(spec, dict) or spec.get("form") not in TARGET_FORMS or \
                not isinstance(spec.get("variable"), str) or not ENV_NAME.fullmatch(spec["variable"]) or \
                set(spec) - {"variable", "form", "port", "port_variable", "port_by"}:
            raise ValueError("targets: each of from is {variable, form: url | host-port | host, port, port_variable, "
                             "port_by}")
        if spec["form"] != "host" and set(spec) - {"variable", "form"}:
            raise ValueError("targets: port, port_variable and port_by go with the form host")
        if spec["form"] == "host":
            port = spec.get("port")
            if isinstance(port, bool) or not isinstance(port, int) or not 0 < port < 65536:
                raise ValueError("targets: a host's default port is 1-65535")
            if "port_variable" in spec and (not isinstance(spec["port_variable"], str) or
                                            not ENV_NAME.fullmatch(spec["port_variable"])):
                raise ValueError("targets: port_variable names a variable")
            by = spec.get("port_by", {"variable": "X", "ports": {}})
            if not isinstance(by, dict) or set(by) != {"variable", "ports"} or not isinstance(by["variable"], str) or \
                    not ENV_NAME.fullmatch(by["variable"]) or not isinstance(by["ports"], dict) or not all(
                        isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and 0 < v < 65536
                        for k, v in by["ports"].items()):
                raise ValueError("targets: port_by is {variable, ports: {VALUE: PORT}}")
        found.append(dict(spec))
    return found


def target_specs(definition, entry=None):
    """Where the target of the server DEFINITION is said (TARGETS_KEY's "from"): from its catalog ENTRY, else that
    catalog as last read here (cached_entry), else OWN_TARGET_SERVERS by its source; [] for an own-target server whose
    target is in no variable, None for a server whose target is not your own."""
    for found in (entry, cached_entry(definition) if isinstance(definition, dict) else None):
        targets = found.get(TARGETS_KEY) if isinstance(found, dict) else None
        if isinstance(targets, dict) and "from" in targets:
            with contextlib.suppress(ValueError):
                return checked_target_specs(targets["from"])
    source = definition.get("source") if isinstance(definition, dict) else None
    if source in OWN_TARGET_SERVERS:
        return [dict(spec) for spec in OWN_TARGET_SERVERS[source]]
    if own_target_entry(entry) or isinstance((cached_entry(definition) or {}).get(TARGETS_KEY), dict):
        return []
    return None


URL_VALUE = LazyRegex(r"(?i)(https?)://(\[[0-9a-f:.]+\]|[^/:?#@\s\[\]]+)(?::([0-9]{1,5}))?(?:[/?#][^\s]*)?")
HOST_PORT_VALUE = LazyRegex(r"(?i)(\[[0-9a-f:.]+\]|[^/:?#@\s\[\]]+):([0-9]{1,5})")


def target_release(host, port):
    """(option, value, private) that releases HOST:PORT, or (None, why, False) for what is never released."""
    host = host[1:-1] if host.startswith("[") and host.endswith("]") else host
    rt = egress_module().runtime()
    if not 0 < int(port) < 65536:
        return None, f"{host}:{port} is not an address and port", False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        name = host.lower().rstrip(".")
        if name == "localhost" or name.endswith(".localhost"):
            return None, (f"{name} is the server's own container there, not this host: give the address of the "
                          "machine that runs it"), False
        try:
            rt.egress_host(f"{name}:{port}")
        except ValueError:
            return None, (f"{name} has no dot: give its address (--allow-tcp IP:{port}) or its full name "
                          f"(--allow-host NAME:{port})"), False
        return "--allow-host", f"{name}:{port}", False
    if rt.egress_metadata(ip):  # (never proposed: only you open it, named exactly with --allow-tcp ADDRESS:PORT)
        return None, (f"{ip} is a cloud's metadata service: never proposed (--allow-tcp {ip}:{port} opens it, with a "
                      "warning)"), False
    if ip.is_loopback or ip.is_unspecified:
        return None, f"{ip} is the server's own container there, not this host: give the address of the machine", False
    return "--allow-tcp", f"[{ip}]:{port}" if ip.version == 6 else f"{ip}:{port}", rt.egress_refused(ip)


def given_targets(definition, specs, values=None):
    """([{"variable", "option", "value", "private"}], [note]) of the targets the human gave the server DEFINITION in
    the variables SPECS name (target_specs): its plain values (env_values; VALUES: a start's own instead). A secret
    (env_secrets) is never read, a variable from your environment is known only at each start: said with the command
    to give instead. Each target once."""
    values = dict(definition.get("env_values") or {}) if values is None else dict(values)
    secrets = definition.get("env_secrets") or {}
    from_env = set(definition.get("env") or []) | set(definition.get("env_optional") or [])
    targets, notes, seen = [], [], set()
    for spec in specs or []:
        variable = spec["variable"]
        value = values.get(variable)
        if value is None:
            if variable in secrets:
                notes.append(f"{variable} comes from the secret {secrets[variable]}, which sandbox-ai never reads for "
                             "this: release the address yourself (--allow-host NAME:PORT or --allow-tcp IP:PORT)")
            elif variable in from_env:
                notes.append(f"{variable} comes from your environment at each start, not known here: release the "
                             "address yourself (--allow-host NAME:PORT or --allow-tcp IP:PORT)")
            continue
        text = str(value).strip()
        host = port = None
        if spec["form"] == "url":
            match = URL_VALUE.fullmatch(text)
            if match and (match[3] is None or 0 < int(match[3]) < 65536):
                host, port = match[2], int(match[3] or (443 if match[1].lower() == "https" else 80))
        elif spec["form"] == "host-port":
            match = HOST_PORT_VALUE.fullmatch(text)
            if match:
                host, port = match[1], int(match[2])
        else:
            host = text if re.fullmatch(r"(?i)\[?[0-9a-z:._-]{1,253}\]?", text) else None
            port = spec["port"]
            by = spec.get("port_by")
            if by and str(values.get(by["variable"], "")).strip().lower() in by["ports"]:
                port = by["ports"][str(values[by["variable"]]).strip().lower()]
            given = str(values.get(spec.get("port_variable") or "", "")).strip()
            if given:
                port = int(given) if given.isdigit() else -1
        if host is None or port is None or port < 0:
            want = {"url": "http(s)://HOST[:PORT]", "host-port": "HOST:PORT", "host": "a host name or address"}
            notes.append(f"{variable}={shown_value(text)[:80]} is not a URL or address this server reaches "
                         f"({want[spec['form']]})")
            continue
        option, release, private = target_release(host, port)
        if option is None:
            notes.append(f"{variable}: {release}")
            continue
        if release not in seen:
            seen.add(release)
            targets.append({"variable": variable, "option": option, "value": release, "private": bool(private)})
    return targets, notes


def released_values(definition):
    """Everything released for DEFINITION already (allow_tcp, allow_hosts, allow_private)."""
    return [*definition.get("allow_tcp", []), *definition.get("allow_hosts", []), *definition.get("allow_private", [])]


def release_args(targets, definition=None):
    """The words of `mcp set` that release TARGETS (given_targets) beside what DEFINITION released already."""
    definition = definition or {}
    words = []
    for option, key in (("--allow-host", "allow_hosts"), ("--allow-tcp", "allow_tcp")):
        values = list(dict.fromkeys([*definition.get(key, []), *[t["value"] for t in targets if t["option"] == option]]))
        if values:
            words += [option, ",".join(values)]
    if definition.get("allow_private"):
        words += ["--allow-private", ",".join(definition["allow_private"])]
    return words


def fixes_module():
    """fixes.py (on_terminal, answer, YES: the start's fix questions), loaded once."""
    global _fixes
    if _fixes is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_fixes_for_mcp_targets", HERE / "fixes.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _fixes = loaded
    return _fixes


_fixes = None


def fix_questions():
    """Your default fix_questions (all, each) as a start asks them; all when it is not set."""
    try:
        document = json.loads((Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" /
                               "defaults.json").read_text())
    except (OSError, ValueError, RecursionError):
        return "all"
    value = document.get("fix_questions") if isinstance(document, dict) else None
    return value if value in ("all", "each") else "all"


def propose_given(name, definition, entry=None, out=print, terminal=None, read=None, questions=None, given=None):
    """`mcp add/set` of a targets server NAME whose DEFINITION has nothing released: the targets it was given in its
    variables (given_targets) proposed - on a terminal asked once (your fix_questions: each asks per target), GIVEN
    "yes" (--allow-given) taken unasked, "no" (--no-allow-given) not asked; without a terminal the exact command is
    said. A private address is said with the warning --allow-tcp carries. Returns DEFINITION, with what was taken."""
    if network_value(definition.get("network")) != "targets" or released_values(definition) or given == "no":
        return definition
    specs = target_specs(definition, entry)
    targets, notes = given_targets(definition, specs)
    for note in notes:
        out(f"sandbox-ai mcp: {name}: {note}")
    if not targets:
        return definition
    fixes = fixes_module()
    for target in targets:
        if target["private"]:
            out(f"sandbox-ai mcp: warning: {target['value']} is in your local network: {name} would reach "
                f"{target['value']} of your network, nothing else of it")

    def asked(group):
        values = " and ".join(t["value"] for t in group)
        variables = " and ".join(dict.fromkeys(t["variable"] for t in group))
        many = len(group) > 1 or len({t["variable"] for t in group}) > 1
        return (f"{name} may reach {values}, the address{'es' if many else ''} you gave it as {variables}? [Y/n] ")
    terminal = fixes.on_terminal() if terminal is None else terminal
    if given == "yes":
        chosen = list(targets)
    elif terminal:
        questions = questions or fix_questions()
        groups = [[t] for t in targets] if questions == "each" else [targets]
        chosen = []
        for group in groups:
            reply = (read or fixes.answer)(asked(group))
            if reply is not None and str(reply).strip().lower() in fixes.YES:
                chosen += group
    else:
        chosen = []
    if chosen:
        changed = json.loads(json.dumps(definition))
        for target in chosen:
            key = "allow_hosts" if target["option"] == "--allow-host" else "allow_tcp"
            changed[key] = list(dict.fromkeys([*changed.get(key, []), target["value"]]))
        definition = validated_image(changed, f"MCP server {name}")
        out(f"sandbox-ai mcp: {name} reaches {', '.join(t['value'] for t in chosen)} (released: the address you gave it)")
    left = [t for t in targets if t not in chosen]
    if left:
        words = release_args(left)
        out(f"sandbox-ai mcp: {asked(left)[:-len('? [Y/n] ')]}: sandbox-ai mcp set {name} " + " ".join(words))
    return definition


def targets_note(entry):
    """How the target of an own-target catalog ENTRY is released (its TARGETS_KEY note), or None."""
    value = entry.get(TARGETS_KEY) if isinstance(entry, dict) else None
    note = value.get("note") if isinstance(value, dict) else None
    if not isinstance(note, str) or not note.strip():
        return None
    return "".join(c for c in " ".join(note.split()) if c.isprintable())[:600]  # (one line: a catalog's own text)


def checked_tool_timeout(value, where="tool_timeout"):
    """VALUE as a server's tool_timeout: whole seconds within TOOL_TIMEOUT_RANGE (a number in the file, not text);
    ValueError otherwise."""
    low, high = TOOL_TIMEOUT_RANGE
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{where}: tool_timeout must be whole seconds, {low}-{high} (how long an agent waits for one "
                         f"call of the server), not {shown_value(value)}")
    return value


def checked_pid1(value, where="pid1"):
    """VALUE as a server's pid1: "server" (it runs as PID 1 itself, see PID1_VALUES); ValueError for anything else,
    never read as the default or as on."""
    if not isinstance(value, str) or value not in PID1_VALUES:
        raise ValueError(f'{where}: pid1 must be "server" (the server runs as PID 1 and reaps its children) or left '
                         f"out, not {shown_value(value)}")
    return value


def server_is_pid1(definition):
    """The image or rootfs server DEFINITION runs as PID 1 itself ("pid1": "server"; validated_image checked it)."""
    return definition.get("pid1") == "server"


def entry_tool_timeout(entry):
    """The tool_timeout catalog ENTRY declares, checked; None when it declares none or one that is not valid (the
    agents' default then, as limits of an entry that are not valid are left out)."""
    try:
        return checked_tool_timeout(entry["tool_timeout"]) if "tool_timeout" in entry else None
    except ValueError:
        return None


def parse_tool_timeout(value):
    """`mcp set --tool-timeout SECONDS|default`: the seconds (checked), or None for default."""
    text = str(value).strip().lower()
    if text == "default":
        return None
    if not re.fullmatch(r"[0-9]{1,5}", text):
        raise ValueError(f"--tool-timeout: whole seconds, {TOOL_TIMEOUT_RANGE[0]}-{TOOL_TIMEOUT_RANGE[1]}, or default")
    return checked_tool_timeout(int(text), "--tool-timeout")


# --- limits: the definition's for every start, a start's own (--mcp-limits) in an instance of its own ---------------

CPUS_LIMIT = 1024


def shown_value(value):
    """VALUE in an error message: short, on one line (it may come from a file or a field someone typed in)."""
    text = repr(value)
    return text if len(text) <= 40 else text[:37] + "..."


def checked_memory(value, where="memory"):
    """VALUE as a memory limit in lower case ("512m", "4g": a whole number of MiB or GiB); ValueError otherwise."""
    text = value.strip().lower() if isinstance(value, str) else None
    if text is None or not re.fullmatch(r"[1-9][0-9]{0,5}[mg]", text):
        raise ValueError(f"{where}: memory must be like 512m or 4g (a whole number with m or g), not "
                         f"{shown_value(value)}")
    return text


def checked_cpus(value, where="cpus"):
    """VALUE as a CPU limit, as text ("2", "1.5"): a number of CPUs from 0.01 to 1024 with at most two decimals (a
    number of a file, or text someone typed in); ValueError otherwise."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        number = None
    elif isinstance(value, str):
        number = float(value.strip()) if re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,2})?", value.strip()) else None
    else:
        number = float(value) if value == value and round(float(value), 2) == float(value) else None
    if number is None or not 0.01 <= number <= CPUS_LIMIT:
        raise ValueError(f"{where}: cpus must be a number of CPUs from 0.01 to {CPUS_LIMIT} (2, 1.5), not "
                         f"{shown_value(value)}")
    return f"{number:.2f}".rstrip("0").rstrip(".")


def checked_pids(value, where="pids"):
    """VALUE as a process limit: a whole number from 16 to 4096 (a number, or text of one); ValueError otherwise."""
    number = value if isinstance(value, int) and not isinstance(value, bool) else \
        int(value.strip()) if isinstance(value, str) and re.fullmatch(r"[0-9]{1,6}", value.strip()) else None
    if number is None or not 16 <= number <= 4096:
        raise ValueError(f"{where}: pids must be 16-4096 (processes and threads), not {shown_value(value)}")
    return number


def checked_tmp(value, where="tmp"):
    """VALUE as the size of a server's /tmp in lower case ("64m", "1g"); ValueError otherwise."""
    text = value.strip().lower() if isinstance(value, str) else None
    if text is None or not re.fullmatch(r"[1-9][0-9]{0,5}[mg]", text):
        raise ValueError(f"{where}: tmp must be like 64m or 1g (the size of the server's /tmp: a whole number with m "
                         f"or g), not {shown_value(value)}")
    return text


def size_mib(text):
    """MiB of a size "512m" / "2g" (None: none, or not one)."""
    match = re.fullmatch(r"([0-9]+)([mg])", str(text).strip().lower())
    return int(match[1]) * (1024 if match[2] == "g" else 1) if match else None


def check_tmp_fits(limits, where="limits"):
    """ValueError when LIMITS' tmp is more than its memory: /tmp is a tmpfs, its files are memory counted against the
    memory limit - a /tmp as large as the memory leaves the server's processes nothing and they are killed."""
    tmp, memory = size_mib(limits.get("tmp")), size_mib(limits.get("memory"))
    if tmp is not None and memory is not None and tmp > memory:
        raise ValueError(f"{where}: tmp {limits['tmp']} is more than the memory {limits['memory']}: /tmp is memory (a "
                         "tmpfs, counted against the memory limit); give it at most the memory, better half of it")


def checked_limits(limits, where="limits"):
    """{memory, cpus, pids, tmp} (each optional) checked and in their usual form: memory "2g", cpus "1.5", pids 512,
    tmp "1g"; tmp never more than memory where both are given. ValueError names what is wrong (another key, a value
    out of range)."""
    if not isinstance(limits, dict) or set(limits) - set(LIMIT_KEYS):
        raise ValueError(f"{where}: limits are memory, cpus, pids and tmp")
    found = {}
    for key, check in (("memory", checked_memory), ("cpus", checked_cpus), ("pids", checked_pids),
                       ("tmp", checked_tmp)):
        if key in limits:
            found[key] = check(limits[key], where)
    check_tmp_fits(found, where)
    return found


def engine_cpus():
    """The CPUs of the engine's machine: this host's on Linux, podman machine's VM on macOS (launcher.engine_cpus) -
    a limit above them is refused (the launcher's --cpus, Podman's). Linux asks no launcher for it (`mcp list` is
    polled: it loads none)."""
    if sys.platform != "darwin":
        return os.cpu_count() or 1
    return launcher().engine_cpus(argparse.Namespace())


def host_cpus_default():
    """Half the engine's CPUs (engine_cpus), at least one: the CPU limit of a server that names none (as an agent's
    --cpus)."""
    return str(max(1, engine_cpus() // 2))


def default_limits(definition):
    """{memory, cpus, pids, tmp} server DEFINITION runs with when a start asks for nothing else: an image server's
    (each connection's container) from its definition, else 512m, half this host's CPUs, 128, a /tmp of 64m; a command
    server's (its sandbox) from its options, else the launcher's 8g, half the CPUs, 4096 and a /tmp of half the memory
    (--tmp-size; "none": no limit). None for a helper."""
    if "helper" in definition:
        return None
    if image_kind(definition):
        return {"memory": str(definition.get("memory", IMAGE_DEFAULTS["memory"])).lower(),
                "cpus": checked_cpus(definition["cpus"]) if "cpus" in definition else host_cpus_default(),
                "pids": definition.get("pids", IMAGE_DEFAULTS["pids"]),
                "tmp": str(definition.get("tmp", IMAGE_DEFAULTS["tmp"])).lower()}
    options = definition.get("options", [])
    found = {}
    for key, default in (("memory", COMMAND_DEFAULTS["memory"]), ("cpus", None), ("pids", COMMAND_DEFAULTS["pids"]),
                         ("tmp", None)):
        value = option_value(options, LIMIT_OPTIONS[key])  # (validated() made the short forms long)
        value = str(value).strip().lower() if value is not None else default
        if key == "cpus" and value is None:
            value = host_cpus_default()
        if key == "tmp" and value is None:  # the launcher's: half the memory limit
            memory = size_mib(found["memory"])
            value = f"{memory // 2}m" if memory else "none"
        if value != "none":
            with contextlib.suppress(ValueError):  # the launcher's own check says what is wrong with it
                value = {"memory": lambda v: str(v).lower(), "cpus": checked_cpus,
                         "pids": lambda v: int(v), "tmp": lambda v: str(v).lower()}[key](value)
        found[key] = value
    return found


def parse_start_limits(value):
    """(NAME, {memory, cpus, pids}) of one --mcp-limits NAME:KEY=VALUE[,KEY=VALUE...]; ValueError says what is wrong.
    KEY=default (as `mcp set` and --mcp-mount take it): None, the definition's value again (start_limits)."""
    name, colon, rest = str(value).partition(":")
    if not colon or not re.fullmatch(MCP_NAME_PATTERN, name):
        raise ValueError(f"--mcp-limits NAME:memory=SIZE,cpus=N,pids=N,tmp=SIZE (NAME: an MCP server), not "
                         f"{shown_value(value)}")
    given = {}
    for part in rest.split(","):
        key, equals, number = part.strip().partition("=")
        if not equals or key not in LIMIT_KEYS or key in given:
            raise ValueError(f"--mcp-limits {name}: give memory=SIZE, cpus=N, pids=N and tmp=SIZE, each at most once, not "
                             f"{shown_value(part.strip())}")
        given[key] = number.strip()
    back = [key for key, number in given.items() if number.lower() == DEFAULT_HOST]
    checked = checked_limits({key: number for key, number in given.items() if key not in back}, f"--mcp-limits {name}")
    return name, {key: checked.get(key) for key in given}


def start_limits(a):
    """{server: {memory, cpus, pids}} a start asks for (its --mcp-limits, later ones over earlier ones key by key)."""
    found = {}
    for value in getattr(a, "mcp_limits", None) or []:
        name, limits = parse_start_limits(value)
        found[name] = {key: number for key, number in {**found.get(name, {}), **limits}.items() if number is not None}
        if not found[name]:
            del found[name]
    return found


def with_limits(name, definition, limits):
    """DEFINITION with LIMITS (checked: checked_limits) in place of its own: an image server's keys, a command server's
    options (--memory, --cpus, --pids after its own: the last one counts). A helper or a team's board takes none."""
    if not limits:
        return definition
    if "helper" in definition or name.startswith("team-"):
        raise ValueError(f"MCP server {name}: a helper's or a team's server takes no limits of its own "
                         "(--mcp-limits); it runs with its lead's start")
    if image_kind(definition):
        return {**definition, **limits}
    return {**definition, "options": [*definition.get("options", []),
                                      *[token for key in LIMIT_KEYS if key in limits
                                        for token in (LIMIT_OPTIONS[key], str(limits[key]))]]}


def instance_for(name, definition, limits, mounts=None, env=None):
    """(instance name, definition with the limits, folders and variables) of server NAME for a start asking for LIMITS
    ({}: none), MOUNTS ({target: {host, mode}} of its --mcp-mount; None: none) and ENV ({VAR: (kind, detail)} of its
    --mcp-env; None: none): NAME itself where they are its own (shared by every such start), else NAME.HASH, one per
    set of limits, folders and variables."""
    import hashlib
    if is_endpoint(definition):  # (no container of it runs: limits nothing holds - the start says so, check_mcp_names)
        limits = None
    mounted = with_mounts(name, definition, mounts) if mounts else definition
    if env:
        # The start's own variables: an instance of its own unless they are what the definition says already.
        own = with_start_env(name, mounted, env)
        if own != mounted:
            found, changed = instance_for(name, definition, limits, mounts)
            changed = with_start_env(name, changed, env)
            variables = {key: changed[key] for key in ENV_KEYS if key in changed}
            key = {"base": found, "env": variables}
            return f"{name}.{hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:8]}", changed
    if not limits and mounted == definition:
        return name, definition
    defaults = default_limits(definition) or {}
    # What it runs with then (a command server's /tmp follows its memory unless it names one: half of it).
    wanted = {**defaults, **(default_limits(with_limits(name, definition, limits)) or {}), **limits} if limits \
        else defaults
    check_tmp_fits(wanted, f"MCP server {name}")  # its own memory with the server's /tmp, or the other way round
    if wanted == defaults and mounted == definition:
        return name, definition
    # Limits alone: the hash of the limits, as before; with folders of the start's own, of both.
    key = wanted if mounted == definition else {"limits": wanted, "mounts": mounted.get("mounts", [])}
    digest = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:8]
    # All three, the defaults too: two starts with the same limits run the same definition (one names cpus, one not)
    return f"{name}.{digest}", with_limits(name, mounted, wanted) if wanted != defaults else mounted


# --- folders: the definition's for every start, a start's own (--mcp-mount) in an instance of its own --------------

START_MOUNT_ALL = "*"  # --mcp-mount *:TARGET=...: every MCP server of the start whose definition has TARGET


def parse_start_mount(value):
    """(NAME, TARGET, HOST, MODE) of one --mcp-mount NAME:TARGET=HOST[:ro|rw] (HOST absolute or ~/..., expanded;
    MODE None where it is not given: the definition's - but the project, `workspace`, without a mode is read-only,
    for every server: it is writable only with an explicit :rw). HOST default (DEFAULT_HOST, as `mcp add`/`mcp set` take it):
    (NAME, TARGET, None, None), the definition's folder again (start_mounts). NAME `*`: every MCP server of the start
    that has TARGET (start_mounts expands it). ValueError says what is wrong."""
    text = str(value)
    usage = (f"--mcp-mount NAME:TARGET=HOST[:ro|rw] (NAME: an MCP server, or * for every one that has TARGET; TARGET: "
             f"one of the folders its definition mounts, HOST: a folder of this machine, or for /work: exchange, "
             f"empty or workspace), not {shown_value(value)}")
    name, colon, rest = text.partition(":")
    target, equals, host = rest.partition("=")
    if not colon or not equals or not (name == START_MOUNT_ALL or re.fullmatch(MCP_NAME_PATTERN, name)) \
            or not MOUNT_TARGET.fullmatch(target) or ".." in target.split("/"):
        raise ValueError(usage)
    mode = None
    if host.endswith((":ro", ":rw")):
        host, mode = host[:-3], host[-2:]
    if host == DEFAULT_HOST:
        if mode:
            raise ValueError(f"--mcp-mount {name}:{target}=default takes no :ro or :rw: the folder is the "
                             "definition's, with its mode")
        return name, target, None, None
    if folder_word(host):  # exchange, empty, workspace (a folder of the session, or the project)
        chosen = chosen_folder(text, target, host, mode, "--mcp-mount")
        return name, target, chosen["host"], chosen["mode"] if folder_word(host) == "workspace" else None
    expanded = os.path.expanduser(host)
    if not host or not os.path.isabs(expanded) or any(c in host for c in (",", ":")) \
            or any(ord(c) < 32 for c in host):
        raise ValueError(f"--mcp-mount {name}: HOST must be an absolute folder of this machine (or ~/...) without "
                         f", or :, not {shown_value(host)}")
    return name, target, os.path.normpath(expanded), mode


def start_mounts(a, servers=None):
    """{server: {target: {"host", "mode"}}} a start asks for (its --mcp-mount, a later one for a target over an
    earlier one; TARGET=default takes the target's back: the definition's folder). `*:TARGET=...` is expanded here,
    for every consumer: to each server of the start (its --mcp list, which a live attach and a change add to) whose
    definition has TARGET (SERVERS: the definitions, default start_servers(a)); a server with a --mcp-mount of its own
    for that target (a folder or default) keeps that, whatever the order; one without the target is left out."""
    found, said, wild = {}, {}, {}
    for value in getattr(a, "mcp_mount", None) or []:
        name, target, host, mode = parse_start_mount(value)
        if name == START_MOUNT_ALL:
            if host is None:
                wild.pop(target, None)
            else:
                wild[target] = {"host": host, "mode": mode}
            continue
        said.setdefault(name, set()).add(target)
        if host is None:
            found.get(name, {}).pop(target, None)
            if name in found and not found[name]:
                del found[name]
            continue
        found.setdefault(name, {})[target] = {"host": host, "mode": mode}
    if wild and getattr(a, "mcp", None):
        for name, mounts in wildcard_mounts(a, wild, servers)[0].items():
            given = {target: chosen for target, chosen in mounts.items() if target not in said.get(name, ())}
            if given:
                found.setdefault(name, {}).update(given)
    return found


def wildcard_choices(a):
    """{target: {host, mode}} the `*` --mcp-mount values of the start A choose (a later one over an earlier one;
    TARGET=default takes it back)."""
    wild = {}
    for value in getattr(a, "mcp_mount", None) or []:
        name, target, host, mode = parse_start_mount(value)
        if name != START_MOUNT_ALL:
            continue
        if host is None:
            wild.pop(target, None)
        else:
            wild[target] = {"host": host, "mode": mode}
    return wild


def wildcard_mounts(a, wild, servers=None):
    """({server: {target: {host, mode}}}, {target: [servers that have it]}) of the `*` choices WILD ({target: {host,
    mode}}) for the --mcp servers of the start A (SERVERS: the definitions): a server that is not defined (the start
    says so), a helper's, a team's, one defined with a command or one whose definition lacks the target is left out
    without a word, and so is one whose definition mounts the target read-only where the choice says :rw (a blanket
    never makes a read-only folder writable; one server's own --mcp-mount says it is meant)."""
    servers = start_servers(a) if servers is None else servers
    chosen, having = {}, {target: [] for target in wild}
    for name in dict.fromkeys(str(n) for n in getattr(a, "mcp", None) or []):
        definition = servers.get(name)
        if not isinstance(definition, dict) or not separable(name, definition) or \
                (not image_kind(definition)):
            continue
        own = {m["target"]: m for m in definition.get("mounts", []) if isinstance(m, dict) and "target" in m}
        for target, given in wild.items():
            if target not in own:
                LOG.debug("mcp", f"--mcp-mount *:{target}: MCP server {name} has no {target}: left out")
                continue
            having[target].append(name)
            if given.get("mode") == "rw" and own[target].get("mode", "ro") != "rw" and \
                    given["host"] not in SESSION_MARKERS:
                LOG.debug("mcp", f"--mcp-mount *:{target}=...:rw: MCP server {name} mounts it read-only: left out")
                continue
            chosen.setdefault(name, {})[target] = dict(given)
    return chosen, having


def wildcard_notes(a, servers=None):
    """["--mcp-mount *:TARGET: no MCP server of this start has TARGET"] for each TARGET a `*` choice of the start A
    names that none of its --mcp servers has (a note, never a refusal: a preset's blanket choice for a start with
    other servers). [] for a start without --mcp, and where a server is not defined (the start refuses that itself)."""
    wild = wildcard_choices(a)
    if not wild or not getattr(a, "mcp", None):
        return []
    servers = start_servers(a) if servers is None else servers
    if any(str(name) not in servers for name in a.mcp):
        return []
    return [f"--mcp-mount *:{target}: no MCP server of this start has {target}"
            for target, names in wildcard_mounts(a, wild, servers)[1].items() if not names]


def with_mounts(name, definition, mounts):
    """DEFINITION with the host folders MOUNTS ({target: {host, mode}}) in place of its own for those targets. Only an
    image server's folders, only the targets its definition mounts already (a start never adds one), and never a
    read-only one made writable (a mode left out: the definition's) - but for the exchange and the empty folder and for
    the project (a definition's @workspace: the same project, the start's explicit :rw is the human's word). A helper, a team's board or a command server
    takes none (a command server's folders are its options' --mount)."""
    if not mounts:
        return definition
    if "helper" in definition or name.startswith("team-"):
        raise ValueError(f"MCP server {name}: a helper's or a team's server takes no folders of its own "
                         "(--mcp-mount); it works on its lead's workspace")
    if not image_kind(definition):
        raise ValueError(f"MCP server {name} is defined with a command: its folders are the --mount options of its "
                         "definition (sandbox-ai mcp list), not --mcp-mount")
    own = {m["target"]: m for m in definition.get("mounts", [])}
    for target, given in mounts.items():
        if target not in own:
            raise ValueError(f"--mcp-mount {name}:{target}: the server mounts "
                             + (", ".join(sorted(own)) if own else "no folder") + f", not {target} (a start only "
                             "changes the host folder of a target its definition has)")
        if given.get("mode") == "rw" and own[target].get("mode", "ro") != "rw" and not given.get("folder") \
                and given.get("host") not in SESSION_MARKERS and not (
                    own[target].get("host") == WORKSPACE_HOST and (given.get("host") == WORKSPACE_HOST
                                                                   or given.get("project"))):
            raise ValueError(f"--mcp-mount {name}:{target}: its definition mounts it read-only; a start does not make "
                             f"it writable (sandbox-ai mcp set {name} --mount {target}=HOST:rw, if you mean it)")
    changed = [{**mount, **({"host": mounts[mount["target"]]["host"],
                            "mode": "rw" if mounts[mount["target"]]["host"] in SESSION_MARKERS or
                            mounts[mount["target"]].get("folder") else
                            mounts[mount["target"]].get("mode") or mount.get("mode", "ro")}
                           if mount["target"] in mounts else {})}
               for mount in definition.get("mounts", [])]
    return validated_image({**definition, "mounts": changed}, f"--mcp-mount {name}")


def start_change(a, name):
    """(limits, mounts) the start A asks for server NAME (--mcp-limits, --mcp-mount): None for what it does not."""
    return start_limits(a).get(name), start_mounts(a).get(name)


def start_mount_hosts(a):
    """[Path] of the host folders the start A gives its MCP servers (--mcp-mount), resolved: no workspace of it may
    hold one (the agent could swap the folder for a link before the next connection mounts it)."""
    hosts = []
    for mounts in start_mounts(a).values():
        for given in mounts.values():
            if given["host"] in FOLDER_MARKERS:
                continue  # (the project's, or a folder of the session's: made by sandbox-ai)
            with contextlib.suppress(OSError, RuntimeError):
                hosts.append(Path(given["host"]).resolve())
    return hosts


def check_start_mounts(a, servers, create=False, out=None):
    """The --mcp-mount folders of the start A for the servers it uses (SERVERS: {name: definition}), checked as `mcp
    add --mount` checks them (mount_host: a folder that is there; a writable one that is not is created with CREATE,
    else only checked to be creatable) and for what with_mounts allows. ValueError says what is wrong."""
    for name, mounts in start_mounts(a).items():
        if name not in servers:
            continue
        mounted = with_mounts(name, servers[name], mounts)
        for mount in mounted.get("mounts", []):
            if mount["target"] in mounts and mount["host"] not in FOLDER_MARKERS and \
                    not mounts[mount["target"]].get("folder"):
                mount_host(f"{name}:{mount['target']}={mount['host']}:{mount.get('mode', 'ro')}", mount["host"],
                           mount.get("mode", "ro"), create, out, option="--mcp-mount")


# --- variables: required ones, optional ones, plain values and secrets of another name ------------------------------
#
# A definition names the variables its server's containers get, each in one of four ways:
#   "env": [NAME]                  required: NAME of your environment, else the secret NAME (sandbox-ai secrets) - the
#                                  only form before 0.1.95, so every older definition stays as it was
#   "env_optional": [NAME]         the same where there is one; left out where there is none (no refusal)
#   "env_values": {NAME: VALUE}    a fixed value that is no secret (ALLOW_PRIVATE_TARGETS=1); checked: one line, at most
#                                  ENV_VALUE_LIMIT characters, nothing of a secret's shape or name
#   "env_secrets": {NAME: SECRET}  required: the secret SECRET (sandbox-ai secrets); its value is never in the file
# `mcp add` and `mcp set` take --env NAME, --env NAME=VALUE and --env NAME@SECRET; a start's own values (the board's MCP
# part) are --mcp-env NAME:VAR=VALUE and NAME:VAR@SECRET, in an instance of its own as with --mcp-limits.

ENV_NAME = LazyRegex(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
ENV_VALUE_LIMIT = 1024
ENV_LIMIT = 64  # variables of one server
ENV_KEYS = ("env", "env_optional", "env_values", "env_secrets")
# Words of a variable's name that say it holds a secret (split at "_": MAX_TOKENS is none, GITHUB_TOKEN is one).
SECRET_WORDS = frozenset({"TOKEN", "SECRET", "PASSWORD", "PASSWD", "PASSPHRASE", "APIKEY", "CREDENTIAL", "CREDENTIALS",
                          "COOKIE", "PW", "PWD", "PASS", "PASSCODE"})
# Words that end in one of these are a secret's too (AUTHTOKEN, CLIENTSECRET, ROOTPASSWORD; TOKENS and TOKENIZER not).
SECRET_ENDINGS = ("TOKEN", "SECRET", "PASSWORD", "PASSWD", "PASSPHRASE", "APIKEY")
SECRET_PAIRS = frozenset({("API", "KEY"), ("PRIVATE", "KEY"), ("ACCESS", "KEY"), ("AUTH", "KEY"), ("SIGNING", "KEY")})
# What the server's run sets itself: never a definition's or a start's.
RESERVED_ENV = frozenset({"SANDBOX_AI_MCP_MOUNTS", "SANDBOX_AI_MCP_NAME", "SANDBOX_AI_MCP_INSTANCE",
                          "SANDBOX_AI_MCP_RECORDS"})  # (the bridge's own: bridge_environment)
ENV_HELP = ("--env NAME (NAME of your environment, else the secret NAME of sandbox-ai secrets), --env NAME=VALUE (a "
            "value that is no secret, kept in the definition) or --env NAME@SECRET (the secret SECRET)")
_privacy = None


def privacy_module():
    """privacy.py: the shapes of credentials its check knows (BUILTIN), so that none is kept as a plain value."""
    global _privacy
    if _privacy is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_privacy_for_mcp", HERE / "privacy.py")
        with LOADING:
            if _privacy is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _privacy = loaded
    return _privacy


def secret_looking(name, value):
    """Why NAME=VALUE looks like a secret, or None: a name that says so (GITHUB_TOKEN, BRAVE_API_KEY, DB_PASSWORD -
    split at "_", so MAX_TOKENS is none), or a value of a credential's shape (the privacy check's patterns)."""
    parts = [part for part in str(name).upper().split("_") if part]
    if SECRET_WORDS & set(parts) or any(pair in SECRET_PAIRS for pair in zip(parts, parts[1:])) or \
            any(part.endswith(SECRET_ENDINGS) for part in parts):
        return f"{name} is the name of a secret"
    for _key, regex, _severity, reason in privacy_module().BUILTIN:
        if re.search(regex, str(value)):
            return f"the value has the shape of a credential ({reason})"
    return None


def checked_env_value(name, value, where="--env"):
    """VALUE as the plain value of variable NAME: text of one line (no control character), at most ENV_VALUE_LIMIT
    characters, nothing that looks like a secret (secret_looking). ValueError says what is wrong and how a secret is
    kept instead."""
    if not isinstance(value, str):
        raise ValueError(f"{where} {name}: its value must be text")
    if len(value) > ENV_VALUE_LIMIT:
        raise ValueError(f"{where} {name}: its value is longer than {ENV_VALUE_LIMIT} characters")
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError(f"{where} {name}: its value must be one line, without control characters")
    reason = secret_looking(name, value)
    if reason:
        if where.startswith("--mcp-env "):  # a start's own variable (--mcp-env NAME:): its own option says how
            raise ValueError(f"{where} {name}: {reason}, and a secret is never kept as a plain value: keep it with "
                             f"sandbox-ai secrets set {name} and give {where}{name}@{name} (--mcp-env "
                             f"{where[len('--mcp-env '):]}{name}@SECRET for a secret of another name)")
        raise ValueError(f"{where} {name}: {reason}, and a secret is never kept as a plain value: keep it with "
                         f"sandbox-ai secrets set {name} and give --env {name} (or --env {name}@SECRET for a secret "
                         "of another name)")
    return value


def parse_env_spec(value, where="--env", check=True):
    """(NAME, kind, detail) of one --env value: NAME ("pass": your environment's NAME, else the secret NAME), NAME=VALUE
    ("value", the value checked: checked_env_value, unless not CHECK - the caller checks it) or NAME@SECRET ("secret",
    the secret's name). ValueError otherwise."""
    text = value if isinstance(value, str) else ""
    match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]{0,63})(?:=(.*)|@([A-Za-z_][A-Za-z0-9_]{0,63}))?", text, re.S)
    if not match:
        raise ValueError(f"{where}: {ENV_HELP}; not {shown_value(value)}")
    name = match[1]
    if name in RESERVED_ENV:
        raise ValueError(f"{where} {name}: the server's start sets this variable itself")
    if match[3] is not None:
        return name, "secret", match[3]
    if match[2] is not None:
        return name, "value", checked_env_value(name, match[2], where) if check else match[2]
    return name, "pass", None


def check_variables(definition, where):
    """The variables of an image server's DEFINITION (env, env_optional, env_values, env_secrets) checked: names of
    variables (secrets' names too), plain values as checked_env_value takes them, each variable in one of them only,
    at most ENV_LIMIT, none the start sets itself. ValueError otherwise."""
    for key in ("env", "env_optional"):
        names = definition.get(key, [])
        if not isinstance(names, list) or not all(isinstance(v, str) and ENV_NAME.fullmatch(v) for v in names):
            raise ValueError(f"{where}: {key} must be a list of variable names")
    values, secrets = definition.get("env_values", {}), definition.get("env_secrets", {})
    if not isinstance(values, dict) or not all(isinstance(k, str) and ENV_NAME.fullmatch(k) for k in values):
        raise ValueError(f"{where}: env_values must be an object of NAME: VALUE (values that are no secret)")
    for name, value in values.items():
        checked_env_value(name, value, f"{where}: env_values")
    if not isinstance(secrets, dict) or not all(isinstance(k, str) and ENV_NAME.fullmatch(k) and isinstance(v, str)
                                                and ENV_NAME.fullmatch(v) for k, v in secrets.items()):
        raise ValueError(f"{where}: env_secrets must be an object of NAME: SECRET (the names of sandbox-ai secrets)")
    names = [*definition.get("env", []), *definition.get("env_optional", []), *values, *secrets]
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise ValueError(f"{where}: each variable once (env, env_optional, env_values or env_secrets), not "
                         f"{', '.join(twice)} twice")
    if len(names) > ENV_LIMIT:
        raise ValueError(f"{where}: at most {ENV_LIMIT} variables")
    reserved = sorted(RESERVED_ENV & set(names))
    if reserved:
        raise ValueError(f"{where}: the server's start sets {', '.join(reserved)} itself")


def variables_of(definition):
    """[{"name", "source": "env" | "optional" | "value" | "secret", "value" (a plain one), "secret" (its secret's
    name)}] of DEFINITION's variables: what `mcp list --json` and the app show."""
    found = [{"name": name, "source": "env"} for name in definition.get("env", [])]
    found += [{"name": name, "source": "optional"} for name in definition.get("env_optional", [])]
    found += [{"name": name, "source": "value", "value": value}
              for name, value in (definition.get("env_values") or {}).items()]
    found += [{"name": name, "source": "secret", "secret": secret}
              for name, secret in (definition.get("env_secrets") or {}).items()]
    return found


def with_variables(definition, given):
    """DEFINITION with the variables GIVEN ({NAME: (kind, detail)}, kind "pass" (required), "optional", "value" or
    "secret") in place of what it says of them. env stays (an older reader finds it); the other keys only when they
    hold something."""
    changed = {key: value for key, value in definition.items() if key not in ENV_KEYS}
    env = [n for n in definition.get("env", []) if n not in given]
    optional = [n for n in definition.get("env_optional", []) if n not in given]
    values = {n: v for n, v in (definition.get("env_values") or {}).items() if n not in given}
    secrets = {n: v for n, v in (definition.get("env_secrets") or {}).items() if n not in given}
    for name, (kind, detail) in given.items():
        if kind == "value":
            values[name] = detail
        elif kind == "secret":
            secrets[name] = detail
        elif kind == "optional":
            optional.append(name)
        else:
            env.append(name)
    changed["env"] = env
    for key, value in (("env_optional", optional), ("env_values", values), ("env_secrets", secrets)):
        if value:
            changed[key] = value
    return changed


def entry_variables(entry, specs, where="--env", declare_required=False):
    """{env, env_optional, env_values, env_secrets} of the --env values SPECS (parse_env_spec) for catalog ENTRY,
    whose "env" declares each variable it uses as {name, description, secret, required}: only those, each once, every
    required one. NAME of a required variable is required (env), of another one optional (env_optional: passed where
    there is one); NAME=VALUE is never taken for a secret one (its value comes from sandbox-ai secrets, never the
    file); NAME@SECRET names the secret it comes from."""
    declared = {v.get("name"): v for v in entry.get("env", []) if isinstance(v, dict) and isinstance(v.get("name"), str)}
    given, unknown = {}, []
    for spec in specs:
        name, kind, detail = parse_env_spec(spec, where, check=False)
        if name not in declared:
            unknown.append(name)
            continue
        if name in given:
            raise ValueError(f"{where} {name}: given twice")
        if kind == "value" and declared[name].get("secret"):
            raise ValueError(f"{where} {name}=...: {entry['name']} takes {name} as a secret, so its value is never "
                             f"kept in the definition: keep it with sandbox-ai secrets set {name} and give --env "
                             f"{name} (or --env {name}@SECRET)")
        if kind == "value":
            detail = checked_env_value(name, detail, where)
        if kind == "pass" and not declared[name].get("required"):
            kind = "optional"
        given[name] = (kind, detail)
    if unknown:
        raise ValueError(f"{entry['name']} does not use {', '.join(unknown)}"
                         + (f" (it takes {', '.join(declared)})" if declared else ""))
    missing = [n for n, v in declared.items() if v.get("required") and n not in given]
    if missing and declare_required:
        # (mcp add, user 2026-12-09: a preset's server out of the box) declared by its own name: read from your
        # environment, else from the secret of that name, when the server starts - a start without it says so then
        for name in missing:
            given[name] = ("pass", None)
        missing = []
    if missing:
        raise ValueError(f"{entry['name']} needs --env {missing[0]} (the variable is read from your environment, else "
                         f"from the secret {missing[0]} of sandbox-ai secrets, when the server starts; --env "
                         f"{missing[0]}@SECRET names another secret)")
    return with_variables({}, given)


def entry_env(entry, env):
    """The names of the variables ENV (--env values) for catalog ENTRY, checked as entry_variables checks them (the
    form before 0.1.95; add and set use entry_variables)."""
    found = entry_variables(entry, env)
    return [*found["env"], *found.get("env_optional", []), *found.get("env_values", {}), *found.get("env_secrets", {})]


_secrets = None


def secret_store_module():
    """secret_store.py (sandbox-ai secrets): where a variable's secret comes from."""
    global _secrets
    if _secrets is None:
        spec = importlib.util.spec_from_file_location("secret_store_for_mcp", HERE / "secret_store.py")
        with LOADING:
            if _secrets is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _secrets = loaded
    return _secrets


def secret_value(name):
    """The value of the secret NAME (sandbox-ai secrets), or None (none, or no store to read)."""
    try:
        return secret_store_module().get(name)
    except (OSError, ValueError):
        return None


def run_variables(name, definition, environ=None, secret=None, notes=None):
    """({variable: value} the containers of server NAME get, [problem]) from DEFINITION: env from ENVIRON (your
    environment) or the secret of its name, env_optional the same where there is one, env_values as they are,
    env_secrets from their secrets (SECRET: name -> value or None). A problem (a required variable without a value)
    says its fix; no value is ever said. A required one without a value that its catalog declares optional
    (catalog_optional: a definition of before 0.1.95) is left out, said in NOTES (a list) instead."""
    environ = os.environ if environ is None else environ
    secret = secret or secret_value
    found, problems = {}, []
    for variable in definition.get("env", []):
        value = environ.get(variable)
        value = value if value is not None else secret(variable)
        if value is None and catalog_optional(definition, variable):
            if notes is not None:
                notes.append(f"MCP server {name}: {variable} not set: left out (optional in the catalog); set it with "
                             f"sandbox-ai mcp set {name} --env {variable}=VALUE (with its other variables), or make it "
                             f"optional in the definition: sandbox-ai mcp set {name} --env {variable}")
            continue
        if value is None:
            problems.append(f"MCP server {name} needs the variable {variable}: set it, or keep it with sandbox-ai "
                            f"secrets set {variable}; a value that is no secret goes into its definition: sandbox-ai "
                            f"mcp set {name} --env {variable}=VALUE (with its other variables)"
                            + (f"; if its catalog declares it optional, sandbox-ai mcp set {name} --env {variable} "
                               "(with its other variables) makes it optional"
                               if isinstance(definition.get("catalog"), str) else ""))
            continue
        found[variable] = value
    for variable in definition.get("env_optional", []):
        value = environ.get(variable)
        value = value if value is not None else secret(variable)
        if value is not None:
            found[variable] = value
    found.update(definition.get("env_values") or {})
    for variable, source in (definition.get("env_secrets") or {}).items():
        value = secret(source)
        if value is None:
            problems.append(f"MCP server {name} takes {variable} from the secret {source}, which is not there: "
                            f"sandbox-ai secrets set {source}")
            continue
        found[variable] = value
    return found, problems


def run_definition(definition, passed):
    """DEFINITION as its containers run it: "env" the variables PASSED (each --env=NAME, the values in the bridge's
    environment, never on a command line), the other forms gone."""
    return {**{key: value for key, value in definition.items() if key not in ENV_KEYS}, "env": list(passed)}


# --- a start's own variables (--mcp-env), in an instance of its own --------------------------------------------------

def parse_start_env(value):
    """(NAME, VAR, kind, detail) of one --mcp-env NAME:VAR=VALUE or NAME:VAR@SECRET (parse_env_spec); ValueError says
    what is wrong."""
    name, colon, rest = str(value).partition(":")
    if not colon or not re.fullmatch(MCP_NAME_PATTERN, name) or not rest:
        raise ValueError(f"--mcp-env NAME:VAR=VALUE or NAME:VAR@SECRET (NAME: an MCP server), not {shown_value(value)}")
    variable, kind, detail = parse_env_spec(rest, f"--mcp-env {name}:")
    if kind == "pass":
        raise ValueError(f"--mcp-env {name}:{variable}: give its value (VAR=VALUE) or the secret it comes from "
                         "(VAR@SECRET)")
    return name, variable, kind, detail


def start_env(a):
    """{server: {VAR: (kind, detail)}} a start asks for (its --mcp-env, a later one for a variable over an earlier
    one), and the project of the start for a server that keeps what it is told under a project (project_env)."""
    found = {}
    for value in getattr(a, "mcp_env", None) or []:
        name, variable, kind, detail = parse_start_env(value)
        found.setdefault(name, {})[variable] = (kind, detail)
    for name, variable, project in project_env(a, found):
        found.setdefault(name, {})[variable] = ("value", project)
    return found


def project_value(text, fallback=PROJECT_FALLBACK):
    """TEXT (a project's or a folder's name) in the form a project variable takes (PROJECT_VARIABLES: Engram's): lower
    case, letters, digits, '.', '_' and '-' only (anything else one '-'), no run of '-', '_' or '.', beginning with a
    letter or digit, at most 63; FALLBACK where nothing of it is left."""
    value = re.sub(r"[^a-z0-9._-]+", "-", str(text).lower())
    value = re.sub(r"[-_]{2,}", "-", re.sub(r"\.{2,}", ".", value))
    value = re.sub(r"^[^a-z0-9]+", "", value)[:63].rstrip("-_.")
    return value or fallback


def project_env(a, given=None):
    """[(server, VAR, project)] of the start A's servers that keep what they are told under a project
    (PROJECT_VARIABLES, by their source): VAR of each is the start's project - its --project-name, else its first
    workspace's folder name (project_value) - so that its memory is that project's, in an instance of the project's
    own (instance_for: the variable is the start's). Never over what the human gave: the definition's own value or
    secret, a variable its definition passes from the environment where that has it, the start's --mcp-env (GIVEN)."""
    workspaces = getattr(a, "workspaces", None) or []
    names = [name for name in getattr(a, "mcp", None) or [] if isinstance(name, str)]
    if not workspaces or not names:
        return []
    try:
        servers = definitions(getattr(a, "project_document", None))
    except (OSError, ValueError):
        return []
    label = getattr(a, "project_name", None) or PurePosixPath(str(workspaces[0]).rstrip("/")).name
    found = []
    for name in dict.fromkeys(names):
        definition = servers.get(name)
        variable = PROJECT_VARIABLES.get(definition.get("source")) if isinstance(definition, dict) else None
        if variable is None or variable in (given or {}).get(name, {}) or \
                variable in (definition.get("env_values") or {}) or variable in (definition.get("env_secrets") or {}):
            continue
        if variable in [*definition.get("env", []), *definition.get("env_optional", [])] and \
                os.environ.get(variable) is not None:
            continue  # (passed from your environment: yours)
        found.append((name, variable, project_value(label)))
    return found


def vpn_type(profile):
    """The type of the VPN profile PROFILE (wireguard, openvpn, tor ...), None where there is none or it is not read."""
    if not isinstance(profile, str) or not profile:
        return None
    try:
        return launcher().load_vpn_module().load_profile(profile).get("type")
    except Exception:  # noqa: BLE001 - a profile that is not read: its own start says why
        return None


def server_needs(definition, behind=None, given=(), environ=None):
    """What the server DEFINITION needs that it is not given here, by design (LIMITED_SERVERS, by its source): "a
    device" (frida: none of its device's variables has a value - its definition's own, a secret, your environment
    where it passes one on, the start's --mcp-env (GIVEN: names) or a link to a service of the start), "Tor"
    (onion-search: not behind a Tor profile - BEHIND: the type of the VPN it runs behind, default its own one's), or
    None."""
    found = LIMITED_SERVERS.get(definition.get("source")) if isinstance(definition, dict) else None
    if found is None:
        return None
    needs, variables = found
    if needs == "Tor":
        return None if (behind if behind is not None else vpn_type(definition.get("vpn"))) == "tor" else needs
    environ = os.environ if environ is None else environ
    have = {*(definition.get("env_values") or {}), *(definition.get("env_secrets") or {}), *given}
    have |= {name for name in [*definition.get("env", []), *definition.get("env_optional", [])]
             if environ.get(name)}
    link = definition.get("service_link")
    if isinstance(link, dict) and isinstance(link.get("variable"), str):
        have.add(link["variable"])
    return None if have & set(variables) else needs


# Variables that change what code a program runs: the loader's libraries (LD_*, macOS' DYLD_*), an interpreter's
# startup, options and module path, a shell's startup, the programs found on PATH. A value of one makes the server's
# sandbox run other code than its own - with a folder the agent can write mounted there (--mcp-mount), the agent's
# code, with the server's secrets and network. You choose it: set, with a warning; a preset passed on may not.
CODE_ENV = frozenset({"NODE_OPTIONS", "NODE_PATH", "PYTHONSTARTUP", "PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE",
                      "PYTHONINSPECT", "PERL5OPT", "PERL5LIB", "PERLLIB", "PERL5DB", "RUBYOPT", "RUBYLIB", "BASH_ENV",
                      "ENV", "PROMPT_COMMAND", "PATH", "JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS",
                      "CLASSPATH", "GCONV_PATH", "LUA_INIT", "LUA_PATH", "LUA_CPATH", "GIT_EXEC_PATH",
                      "DENO_DIR", "BUN_OPTIONS", "GODEBUG", "PHPRC", "PHP_INI_SCAN_DIR", "LOCPATH",
                      "GLIBC_TUNABLES", "NLSPATH", "MALLOC_CONF"})
CODE_ENV_PREFIXES = ("LD_", "DYLD_")


def code_variable(name):
    """Whether the variable NAME changes what code a program runs (CODE_ENV, LD_*, DYLD_*)."""
    return str(name) in CODE_ENV or str(name).startswith(CODE_ENV_PREFIXES)


def code_env_in(options, given=()):
    """["--mcp-env NAME:VAR", ...] of the --mcp-env values among OPTIONS (canonical, as on the command line) whose
    VAR changes what code runs (code_variable) - but a whole value the user GIVES (--preset-value) is theirs."""
    given, found = {str(value).strip() for value in given if value}, []
    for index, token in enumerate(options):
        flag, equals, value = str(token).partition("=")
        if flag != "--mcp-env":
            continue
        value = value if equals else (str(options[index + 1]) if index + 1 < len(options) else "")
        match = re.fullmatch(r"([^:]*):([A-Za-z_][A-Za-z0-9_]{0,63})(?:[=@].*)?", value, re.S)
        if match and code_variable(match[2]) and value.strip() not in given:
            found.append(f"--mcp-env {match[1]}:{match[2]}")
    return found


def code_env_warnings(a):
    """The warnings of the start A's --mcp-env variables that change what code runs in an MCP server's sandbox
    (code_variable): you chose them, so they are set - the warning names the risk. [] for a value that is not valid
    (start_problems says what is wrong with it)."""
    try:
        wanted = start_env(a)
    except ValueError:
        return []
    # (short enough to be relayed whole from a session's supervisor: sessions.RELAYED)
    return [f"--mcp-env {name}:{variable}: {variable} changes what code runs in the MCP server {name}'s sandbox: "
            "code in a folder the agent can write (a --mcp-mount) would run as the server, with its secrets and "
            "network; set as you chose it"
            for name, variables in wanted.items() for variable in variables if code_variable(variable)]


def with_start_env(name, definition, env):
    """DEFINITION with a start's own variables ENV ({VAR: (kind, detail)}) in place of its own: only an image
    server's (a command server's are its options' --env), never a helper's or a team's board."""
    if not env:
        return definition
    if "helper" in definition or name.startswith("team-"):
        raise ValueError(f"MCP server {name}: a helper's or a team's server takes no variables of its own "
                         "(--mcp-env); it runs with its lead's start")
    if not image_kind(definition):
        raise ValueError(f"MCP server {name} is defined with a command: its variables are the --env options of its "
                         "definition (sandbox-ai mcp list), not --mcp-env")
    # As mcp add -e NAME=VALUE: never a plain value for a variable the server takes from a secret (its definition's
    # env_secrets) - the value would be kept in the instance's definition and a saved board, whatever its name says.
    secret_ones = sorted(variable for variable, (kind, _) in env.items()
                         if kind == "value" and variable in (definition.get("env_secrets") or {}))
    if secret_ones:
        variable = secret_ones[0]
        raise ValueError(f"--mcp-env {name}:{variable}=...: {name} takes {variable} from the secret "
                         f"{definition['env_secrets'][variable]}, so its value is never kept as a plain value: give "
                         f"--mcp-env {name}:{variable}@SECRET (sandbox-ai secrets set SECRET)")
    return validated_image(with_variables(definition, env), f"--mcp-env {name}")


# --- a start's link of a server to one port of one service of that start (--mcp-service; mcp_link.py) -------------
#
# --mcp-service NAME:VAR=SERVICE:PORT: the server NAME gets VAR=127.0.0.1:PORT and at that address of its own container
# the port PORT of the start's service SERVICE - nothing else of the run. In an instance of the run alone (never shared
# with another start: its service is that run's), stopped when the run ends (stop_linked). Each connection goes
# through mcp_egress.py's guard, which opens the link before the server runs (docs/design/mcp-service-link.md).

LINK_HELP = ("--mcp-service NAME:VAR=SERVICE:PORT (NAME: an MCP server of this start, VAR: its variable that gets the "
             "address, SERVICE:PORT: a port of a --service of this start)")
SERVICE_NAME = r"[a-z0-9][a-z0-9-]{0,23}"  # (services.SERVICE_NAME)
LINK_RUN = LazyRegex(r"[A-Za-z0-9_.-]{1,80}")


def link_module():
    return egress_module().link_module()


def link_address(port):
    """The address a linked server reaches its service's PORT at: in its own container."""
    return f"127.0.0.1:{int(port)}"


def parse_start_service(value):
    """(NAME, VAR, SERVICE, PORT) of one --mcp-service NAME:VAR=SERVICE:PORT; ValueError says what is wrong. VAR is a
    plain variable: never one that changes what code runs, one of a secret's name, or one the server's start sets."""
    match = re.fullmatch(rf"({MCP_NAME_PATTERN}):([A-Za-z_][A-Za-z0-9_]{{0,63}})=({SERVICE_NAME}):([0-9]{{1,5}})",
                         str(value))
    if not match or not 0 < int(match[4]) < 65536:
        raise ValueError(f"{LINK_HELP}, not {shown_value(value)}")
    name, variable, service, port = match[1], match[2], match[3], int(match[4])
    where = f"--mcp-service {name}:{variable}"
    if code_variable(variable):
        raise ValueError(f"{where}: {variable} changes what code runs in the server: a link sets an address, give "
                         "the variable the server reads it from")
    if variable in RESERVED_ENV:
        raise ValueError(f"{where}: the server's start sets this variable itself")
    reason = secret_looking(variable, link_address(port))
    if reason:
        raise ValueError(f"{where}: {reason}; a link sets an address, give the variable the server reads it from")
    return name, variable, service, port


def start_links(a):
    """{server: {"variable", "service", "port"}} a start asks for (its --mcp-service): one link per server."""
    found = {}
    for value in getattr(a, "mcp_service", None) or []:
        name, variable, service, port = parse_start_service(value)
        wanted = {"variable": variable, "service": service, "port": port}
        if found.get(name, wanted) != wanted:
            raise ValueError(f"--mcp-service {name}: one link per server - exactly one port of one service")
        found[name] = wanted
    return found


def checked_service_link(value, where):
    """A definition's "service_link" (linked): {service, port, variable, run}, each checked."""
    if not isinstance(value, dict) or set(value) != {"service", "port", "variable", "run"} or \
            not isinstance(value["service"], str) or not re.fullmatch(SERVICE_NAME, value["service"]) or \
            isinstance(value["port"], bool) or not isinstance(value["port"], int) or not 0 < value["port"] < 65536 or \
            not isinstance(value["variable"], str) or not ENV_NAME.fullmatch(value["variable"]) or \
            not isinstance(value["run"], str) or not LINK_RUN.fullmatch(value["run"]):
        raise ValueError(f"{where}: service_link is {{service, port, variable, run}} of a start's --mcp-service")
    return value


def human_value(definition, a, name, variable):
    """Who set VARIABLE of server NAME already (the start's --mcp-env, the definition's own value or secret, or a
    required variable of yours), or None: the human's value wins over a link."""
    with contextlib.suppress(ValueError):
        if variable in start_env(a).get(name, {}):
            return f"--mcp-env {name}:{variable}"
    if variable in (definition.get("env_values") or {}) or variable in (definition.get("env_secrets") or {}) or \
            variable in (definition.get("env") or []):
        return f"its definition (sandbox-ai mcp set {name} --env ...)"
    return None


def link_where(name, wanted):
    """The --mcp-service value of server NAME's WANTED link, as problems name it."""
    return f"--mcp-service {name}:{wanted['variable']}={wanted['service']}:{wanted['port']}"


def endpoint_link_problem(where, name, definition):
    """Why server NAME, reached at its endpoint (Burp's host mode, an endpoint entry's machine of yours), takes no
    --mcp-service link: no container of it runs here."""
    return (f"{where}: MCP server {name} is reached at its endpoint ({definition['endpoint']}), on this host or a "
            "machine of yours: it runs no container here, so there is nothing to link; the relay reaches exactly "
            "that address and port")


def linked(name, a, definition):
    """(DEFINITION as the start A runs it with its link, the link or None, a note or None) of server NAME: VAR set to
    the link's address and "service_link" (the run's) - unless the human set VAR (human_value: then no link, said)."""
    wanted = start_links(a).get(name)
    if not wanted or "service_link" in definition:
        return definition, definition.get("service_link"), None
    if "endpoint" in definition:
        raise ValueError(endpoint_link_problem(link_where(name, wanted), name, definition))
    variable = wanted["variable"]
    who = human_value(definition, a, name, variable)
    if who:
        return definition, None, (f"MCP server {name}: {variable} is set by {who}, which wins: its link to "
                                  f"{wanted['service']}:{wanted['port']} (--mcp-service) is not made")
    run = getattr(a, "run_id", None)
    if not isinstance(run, str) or not LINK_RUN.fullmatch(run):
        raise ValueError(f"--mcp-service {name}: a link is made for a start that runs (it has no run yet)")
    changed = linked_network(with_variables(definition, {variable: ("value", link_address(wanted["port"]))}),
                             getattr(a, "mode", None))
    found = {"service": wanted["service"], "port": wanted["port"], "variable": variable, "run": run}
    return validated_image({**changed, "service_link": found}, f"--mcp-service {name}"), found, None


OPENED_KEYS = ("allow_private", "allow_tcp", "allow_hosts")


def linked_network(definition, mode=None):
    """DEFINITION's network for a start that links it to a service of its own (--mcp-service): the link and what you
    released for it, never more - egress-all, allowlist and lan become targets for that start (its own setting stays
    for every other start); in the security mode high the link alone (no network of its own). docs/design/
    mcp-service-link.md."""
    network = network_value(definition.get("network", "none"))
    if network == "none":
        return definition
    if mode == "high":
        return {**{key: value for key, value in definition.items()
                   if key not in ("hosts", *OPENED_KEYS, "vpn")}, "network": "none"}
    if network in ("full", "internet", "allowlist", "lan"):
        return {**{key: value for key, value in definition.items() if key != "hosts"}, "network": "targets"}
    return definition


def link_network_text(name, own, mode=None):
    """What a start says of the network of server NAME (OWN: its definition as defined) that it links to a service:
    what it reaches beside the link for this start."""
    network = network_value(own.get("network", "none"))
    if network == "none":
        return "no network of its own"
    if mode == "high":
        return (f"no network of its own for this start (the security mode high: the link alone; its own "
                f"{network_word(network)} stays for its other starts)")
    shown = network_label(linked_network(own, mode))
    if network in ("full", "internet", "allowlist", "lan"):
        return (f"beside it only what you released, {shown} - for this start (its own {network_word(network)} stays "
                "for its other starts)")
    return f"beside it {shown}"


def linked_instance(name, digest, run):
    """NAME.HASH of the instance of server NAME linked for the run RUN alone."""
    return own_instance(name, f"{digest}|service-link:{run}")


def link_problems(a, names, servers):
    """[problem] of the start A's --mcp-service links that its MCP servers' definitions decide (its services' part
    is the launcher's: check_mcp_services): a server of the start, an image server's Podman form (not a command
    server, a helper, a team's board, Bubblewrap, a server reached at its endpoint), not behind a VPN (its own or the
    start's, where it has network)."""
    try:
        links = start_links(a)
    except ValueError as exc:
        return [str(exc)]
    problems = []
    for name, wanted in links.items():
        where = link_where(name, wanted)
        definition = servers.get(name)
        if name not in names:
            problems.append(f"{where}: this start does not use the MCP server {name} (--mcp {name})")
        elif definition is None:
            continue  # (unknown: said by the start's own check)
        elif "helper" in definition or name.startswith("team-"):
            problems.append(f"{where}: a helper's or a team's server takes no link; it runs with its lead's start")
        elif not image_kind(definition):
            problems.append(f"{where}: MCP server {name} is defined with a command, whose sandbox has a firewall of "
                            "its own; a link is for an image server's containers")
        elif "endpoint" in definition:
            problems.append(endpoint_link_problem(where, name, definition))
        elif server_engine(definition, a) != "podman":
            problems.append(f"{where}: MCP server {name} runs under Bubblewrap here; a link is made for its Podman "
                            "containers (sandbox-ai mcp add ... --backend podman)")
        else:
            reaches, own = network_of(definition)
            if reaches and (own or getattr(a, "vpn", None)):
                problems.append(f"{where}: MCP server {name} reaches the network behind a VPN ({own or a.vpn}): "
                                "its connections share the VPN container's network namespace, where one "
                                "connection's port cannot be kept to it; a link is not made behind a VPN")
    return problems


def linked_instances(run):
    """The running instances linked for the run RUN alone (their state's "linked_run")."""
    root = state_dir("x").parent
    try:
        names = sorted(path.name for path in root.iterdir() if path.is_dir() and not path.is_symlink())
    except OSError:
        return []
    return [name for name in names if re.fullmatch(INSTANCE_PATTERN, name) and
            load_state(name).get("linked_run") == run and status(name) == "running"]


def stop_linked(run, timeout=30):
    """When the run RUN ends: every server linked to one of its services is stopped (it served that run alone, and
    its service is gone). Returns their names; one that cannot be stopped is said, the others stopped all the same."""
    stopped = []
    for name in linked_instances(run):
        try:
            with server_lock(name):
                stop_locked(name, timeout, quiet=True)
            stopped.append(name)
        except (OSError, ValueError) as exc:
            LOG.warning("mcp", f"{name}: linked to a service of the run {run}, which ends; it could not be stopped",
                        exc)
            print(f"agent-sandbox: MCP server {name} could not be stopped ({exc}); its link reaches nothing without "
                  f"the run {run} (sandbox-ai mcp stop {name})", file=sys.stderr)
    return stopped


def server_of(instance):
    """The server an instance is of: NAME of NAME.HASH, NAME itself."""
    return instance.split(".", 1)[0]


def instance_of(a, name):
    """The instance of server NAME the start A reaches: the one its check chose (a.mcp_instances: start_instance, an
    instance of its own where NAME runs with another definition), else instance_for its --mcp-limits, --mcp-mount and
    --mcp-env; NAME without them."""
    chosen = (getattr(a, "mcp_instances", None) or {}).get(name)
    if isinstance(chosen, str) and re.fullmatch(INSTANCE_PATTERN, chosen) and server_of(chosen) == name:
        return chosen
    with contextlib.suppress(ValueError):
        if name in start_links(a):  # (linked: the run's own instance)
            return start_definition(name, a)[0]
    limits, mounts = start_change(a, name)
    env = start_env(a).get(name)
    servers = {**definitions(getattr(a, "project_document", None)), **(getattr(a, "helper_definitions", None) or {})}
    if name not in servers:
        return name
    mounts = start_folders(a, name, servers[name], mounts)  # (the start's workspace: an instance of that workspace's)
    if not limits and not mounts and not env:
        return name
    return instance_for(name, servers[name], limits, mounts, env)[0]


def instances(name, include_stopped=False):
    """The instances of server NAME with state here (NAME and its NAME.HASH), running ones only unless
    INCLUDE_STOPPED; NAME first."""
    found = [name] if include_stopped or status(name) == "running" else []
    root = state_dir(name).parent
    try:  # (the names first, a Path only for this server's: a listing of 80 servers made 40000 of them)
        directories = sorted(entry for entry in read_once(("folders", str(root)), lambda: os.listdir(root))
                             if entry.startswith(name + ".") and (root / entry).is_dir()
                             and not (root / entry).is_symlink())
    except OSError:
        directories = []
    for instance in directories:
        if re.fullmatch(INSTANCE_PATTERN, instance) and server_of(instance) == name and \
                (include_stopped or status(instance) == "running"):
            found.append(instance)
    return found


def limits_text(limits):
    """'2g, 2 CPUs, 512 processes' of LIMITS ({memory, cpus, pids}; "none": no limit), '-' for none."""
    if not limits:
        return "-"
    parts = []
    for key, unit in (("memory", ""), ("cpus", " CPUs"), ("pids", " processes"), ("tmp", "")):
        if key in limits:
            value = limits[key]
            parts.append(f"no {key} limit" if value == "none" else f"/tmp {value}" if key == "tmp" else
                         f"{value}{unit}")
    return ", ".join(parts) or "-"


_rootfs = None


def rootfs_module():
    global _rootfs
    if _rootfs is None:
        spec = importlib.util.spec_from_file_location("mcp_rootfs_for_mcp", HERE / "mcp_rootfs.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _rootfs is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _rootfs = loaded
    return _rootfs


_burp = None


def burp_module():
    """burp.py (Burp Suite's two modes: its definition, the extension jar, the endpoint check), loaded once."""
    global _burp
    if _burp is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_burp_for_mcp", HERE / "burp.py")
        with LOADING:
            if _burp is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _burp = loaded
    return _burp


_endpoints = None


def endpoints_module():
    """endpoints.py (the servers reached at their endpoint on a machine of yours: x64dbg's plugin), loaded once."""
    global _endpoints
    if _endpoints is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_endpoints_for_mcp", HERE / "endpoints.py")
        with LOADING:
            if _endpoints is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _endpoints = loaded
    return _endpoints


def endpoint_listening(url, timeout=1.0, lan=False):
    """Whether something accepts a TCP connection at the host and port of the endpoint URL (a quick look, no MCP)."""
    import socket
    try:
        host, port, _path = burp_module().http_module().checked_url(url, lan=lan)
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def is_endpoint(definition):
    """Whether DEFINITION is reached at its endpoint from this host (mcp_http.py), not run as a container."""
    return isinstance(definition, dict) and "endpoint" in definition


def entry_rootfs(entry, read=None):
    """The definition's "rootfs" for catalog ENTRY: its archive fetched, checked against the SHA-256 the signed
    catalog gives and unpacked (rootfs_module), with the entry's entrypoint, user, workdir and environment."""
    given = entry.get("rootfs")
    if not isinstance(given, dict) or not isinstance(given.get("url"), str):
        raise ValueError(f"{entry.get('name')}: the catalog has no rootfs for Bubblewrap yet (use Podman)")
    module = rootfs_module()
    rootfs = {"path": str(module.rootfs_dir(str(given.get("sha256")))), "sha256": given["sha256"],
              "entrypoint": given.get("entrypoint"), "user": given.get("user", 65534),
              "workdir": given.get("workdir", "/tmp"), "env": given.get("env", {})}
    module.validated(rootfs, entry.get("name"))
    module.install(given["url"], given["sha256"], read)
    return rootfs


def check_image_policy(name, definition):
    """An image server runs podman itself, outside the launcher: the administrator's policy is applied here. A
    server with network acts for the agent past its firewall and proxy, so mcp_network none (or a network
    ceiling, allow_within) refuses it. require_vpn holds for a server with network as for an agent; a policy
    that forbids --vpn forbids a server's VPN too."""
    l = launcher()
    policy = l.load_policy()
    network = definition.get("network", "none")  # (full, allowlist, lan: each reaches the network)
    if network != "none" and \
            (policy.get("mcp_network", "full") == "none" or policy.get("allow_within") is not None):
        raise ValueError(f"MCP server {name}: network {network} is not allowed by the administrator's policy "
                         f"({l.POLICY_FILE})")
    required, vpn = policy.get("require_vpn", False), definition.get("vpn")
    if network != "none" and required and \
            (not vpn or (isinstance(required, list) and vpn not in required)):
        raise ValueError(f"MCP server {name}: the administrator's policy requires a VPN for network {network}"
                         + (f" ({', '.join(required)})" if isinstance(required, list) else "")
                         + f" ({l.POLICY_FILE}); add one with: sandbox-ai mcp add ... --vpn PROFILE")
    if vpn and any(entry.split("=", 1)[0] == "--vpn" for entry in policy.get("forbid", [])):
        raise ValueError(f"MCP server {name}: --vpn is not allowed by the administrator's policy ({l.POLICY_FILE})")


def check_image_mounts(name, definition, remember=True, warn=None):
    """The host folders of an image server - yours: `mcp add|set --mount`, the project file you trusted - pass the
    launcher's host-path policy, read-only or not, as a --mount does (agent_sandbox.check_given_path): no symlink a
    sandbox may have planted on the way (refused: not your choice); a folder of your sockets or a tree with a live
    socket, a file system of the kernel's own, sandbox-ai's own folders, a private location, a folder of the VPNs'
    keys, one inside a tree an agent can write (it could swap the folder for a link: each connection checks it is
    still the one it was) - given, with a warning (WARN(text), default: the launcher's warner). Their rw folders join
    the registry (with REMEMBER: the server's start; `mcp add|set` and a start's first check only check)."""
    l = launcher()
    before = l.exposed_before()
    writable = []
    vpn = l.load_vpn_module()
    for mount in definition.get("mounts", []):
        if mount["host"] in FOLDER_MARKERS:
            continue  # (the start's workspace, the session's folders: checked as its start resolves them, start_folders)
        if is_session_folder(mount["host"]):
            continue  # (made by sandbox-ai for this session's server alone, exchange_base)
        host = os.path.expanduser(mount["host"])
        option = f"MCP server {name}: mount {mount['target']}"
        vpn.check_paths([host], option, warn=warn)
        l.check_planted(host, option, before)
        resolved = Path(host).resolve()
        for tree in before:
            if tree in resolved.parents:
                l.warner(warn)(f"{option}: {resolved} lies inside {tree}, which a sandbox can write: an agent there "
                               "can change what the server keeps in it, or replace the folder with a link (a "
                               "connection is refused then); a folder of its own is safer")
                break
        # As a --mount gets, whatever its mode (the container runs as root, you): a folder of sockets, a file system
        # of the kernel's own, a tree with a live socket, sandbox-ai's own folders, a private location - each said.
        # (its own folder, made by sandbox-ai for it alone, is no risk you chose: not said as sandbox-ai's own folder)
        # (a workspace's own one below it, start_folders, is so too: journeys round 1, warned at every start)
        # (2026-11-29, a HOME reached through a link, on another disk: the folder was compared as
        # named, the path checked as resolved, and every start said it of smali's own /out. Now: the data directory
        # as it resolves - taken as it is, it may be your link to another disk - and below it exactly the parts
        # sandbox-ai makes, never through a link: managed_folder. A link planted below resolves elsewhere: said.)
        managed = managed_folder(name, mount["target"], mount["host"])
        own = [managed] if managed is not None else []
        l.check_given_path(resolved, option, mount.get("mode", "ro") == "rw", own=own, warn=warn)
        if mount.get("mode", "ro") == "rw":
            writable.append(resolved)
    if writable and remember:
        l.remember_exposed(None, writable)


def folder_warnings(name, definition):
    """[text] of what the launcher says of the host folders an image server's DEFINITION mounts that are yours (check_image_mounts: `/`,
    your HOME or a folder that holds it, sandbox-ai's own folders, sockets, `/tmp`, a tree the agent can write): the red
    line of the server's row in the app and the web interface, `mcp show`, where the human sees it - not only the
    launcher's log. A folder that is the session's, the server's own, or one of the markers says nothing; [] for
    a definition without such a folder or where the check cannot run."""
    mounts = [mount for mount in (definition.get("mounts") or []) if isinstance(mount, dict)
              and isinstance(mount.get("host"), str) and mount["host"] not in FOLDER_MARKERS
              and not is_session_folder(mount["host"]) and managed_folder(name, mount.get("target"), mount["host"]) is None]
    if not mounts:
        return []
    found = []
    try:
        check_image_mounts(name, {**definition, "mounts": mounts}, remember=False, warn=found.append)
    except (ValueError, OSError, RuntimeError, AttributeError) as exc:
        found.append(str(exc))
    return [shown_text(text)[:600] for text in dict.fromkeys(found)]


def unbound_host(mount):
    """The host folder of MOUNT as given (~ expanded); ValueError for the start's workspace that no start bound
    (start_folders binds it): never run with the marker, never with a folder it would resolve to."""
    host = os.path.expanduser(str(mount.get("host")))
    if mount.get("host") in FOLDER_MARKERS or not os.path.isabs(host):
        raise ValueError(f"the folder {mount.get('target')} is the start's workspace or a folder of its session, "
                         "bound only for a start: this server runs for a start that uses it (--mcp NAME, mcp start "
                         "NAME --for START)")
    return host


def mounted_host(mount):
    """The host folder of MOUNT as the server's container is given it: resolved (a folder of yours may be a link of
    yours) - but a folder of the session (is_session_folder) never through a link in its last place. That place is in
    the folder the agent has as /mcp: a link to a folder of the host put there between the folder's making and the
    server's start was resolved, recorded (mount_records) and mounted as the server's /work (review 0.2.80 f).
    ValueError where it is a link or no folder."""
    host = unbound_host(mount)
    if not is_session_folder(host):
        return Path(host).resolve()
    path = Path(host).parent.resolve() / Path(host).name
    try:
        info = os.lstat(path)
    except OSError as exc:
        raise ValueError(f"the folder {mount.get('target')} ({path}, a folder of the session) is not there: "
                         f"{exc.strerror or exc}") from None
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"the folder {mount.get('target')} ({path}, a folder of the session) is a link or no folder - "
                         "something put it there after sandbox-ai made the folder; remove it (sandbox-ai never follows "
                         "it)")
    return path
