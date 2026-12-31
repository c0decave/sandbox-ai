# Part 2 of 9 of sandbox/agent_sandbox.py: not a module. agent_sandbox.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of agent_sandbox.py.
def sockets_below(path, entries=None, depth=None, seconds=None, clock=time.monotonic):
    """(socket, complete): the first Unix socket file at or below the host tree PATH whose listener lives
    (live_socket; a stale one left by a process that ended is no way to anything), and whether the whole tree was
    looked at (at most ENTRIES entries, DEPTH folders deep, SECONDS by CLOCK; links are not followed). A socket a
    sandbox is given reaches what listens on it (gpg-agent's, an SSH ControlMaster's, a desktop's), even through a
    read-only mount. Only an entry whose listed type may be a socket is stat()ed (SOCKET_SCAN_ENTRIES)."""
    entries = SOCKET_SCAN_ENTRIES if entries is None else entries
    depth = SOCKET_SCAN_DEPTH if depth is None else depth
    seconds = SOCKET_SCAN_SECONDS if seconds is None else seconds
    path = Path(path)
    try:
        info = os.lstat(path)
    except OSError:
        return None, True
    if stat.S_ISSOCK(info.st_mode):
        return (path, True) if live_socket(path) else (None, True)
    if not stat.S_ISDIR(info.st_mode):
        return None, True
    budget, pending, deadline = entries, [(str(path), 0)], clock() + seconds
    while pending:
        folder, level = pending.pop()
        if clock() > deadline:
            return None, False
        try:
            listing = os.scandir(folder)
        except OSError:
            continue
        with listing:
            items = iter(listing)
            while True:
                try:  # a kernel tree you chose (/proc) may fail half-way through a listing: what was read counts
                    item = next(items)
                except (StopIteration, OSError):
                    break
                budget -= 1
                if budget < 0:
                    return None, False
                try:  # (the listing's own type: no system call for these; DT_UNKNOWN asks lstat by itself)
                    if item.is_symlink() or item.is_file(follow_symlinks=False):
                        continue
                    if item.is_dir(follow_symlinks=False):
                        if level + 1 >= depth:
                            return None, False
                        pending.append((item.path, level + 1))
                        continue
                    mode = os.lstat(item.path).st_mode  # a socket, a FIFO, a device
                except OSError:
                    continue
                if stat.S_ISSOCK(mode) and live_socket(item.path):
                    return Path(item.path), True
    return None, True


def check_sockets_below(path, option, warn=None):
    """A host tree PATH (resolved) given to a sandbox that is or holds a Unix socket something listens on
    (sockets_below): you decide, so it is given, with a warning (WARN, default: warner) - whoever connects to it gets
    what runs behind it, even through a read-only mount; a warning too when the tree is too large to look at all of
    it, with how to look yourself. The warning, or None."""
    found, complete = sockets_below(path)
    if found is not None and socket_state(found) == "unknown":
        text = (f"{option} {path} {'is' if Path(found) == Path(path) else 'holds'} the socket {found}, which could not "
                "be tried (its path is too long to connect to): it may be one a program of yours listens on, and then "
                "the agent can connect to it and get what runs behind it, even through a read-only mount; check it, "
                "or give a folder beside it")
        warner(warn)(text)
        return text
    if found is not None:
        text = (f"{option} {path} {'is' if Path(found) == Path(path) else 'holds'} the socket {found}, where a "
                "program of yours listens: the agent can connect to it and get what runs behind it (an agent of "
                "your keys, a shared SSH connection, a container engine: commands as you outside the sandbox), even "
                "through a read-only mount; stop that program, or give a folder beside it")
        warner(warn)(text)
        return text
    if not complete:
        text = (f"{option} {path} is too large to look through for sockets (more than {SOCKET_SCAN_ENTRIES} entries, "
                f"{SOCKET_SCAN_DEPTH} folders deep or {SOCKET_SCAN_SECONDS} seconds): a socket of a program of yours "
                "in it could not be ruled out, and the agent could connect to one even through a read-only mount; "
                f"look yourself (find {shlex.quote(str(path))} -type s lists every socket in it), or give a smaller "
                "folder")
        warner(warn)(text)
        return text
    return None


def check_given_path(path, option, writable, own=(), warn=None, refused=()):
    """Every host PATH (resolved) a sandbox is given, read-only or not (a workspace, --mount, --state-dir, an MCP
    image server's folder, a workspace added during the run): you decide what a sandbox gets, so it is given, with a
    warning (WARN, default: warner) for each risk it holds - a folder of your sockets, a file system of the kernel's
    own or its trees, a live socket in it, sandbox-ai's own folders (OWN: the folders of the internal start this is,
    said nothing of; REFUSED: further own folders a start recorded), a private location. Read-only, a file or folder
    of the launcher itself is given without a word (an MCP helper's script); WRITABLE, what is, lies in or holds the
    launcher's tree or the package it runs from is said. [warning] of what was said."""
    path, said = Path(path), []
    if str(path) in REMOTE_POINTS:
        return said  # a remote folder's mount point of this start (remotefs.warning says its risk)

    def say(text):
        said.append(text)
        warner(warn)(text)
    check_socket_location(path, option, warn=say)
    check_kernel_mounts(path, option, warn=say)
    if writable and not check_package_location(path, option, warn=say):  # the package's own words say where to
        check_launcher_location(path, option, warn=say)                   # move it
    if not (not writable and in_launcher_tree(path)):
        check_private_location(path, option, say, own, refused)
    check_sockets_below(path, option, say)
    return said


def project_directory(a):
    """The working directory when it holds a project configuration that is meant to apply - then it is the project
    (its main workspace, and the file that applies) - else None. Not with --no-config, --config or
    --workspaces-as-given, not without --workspace (then the working directory is the main workspace anyway), and
    not when the first workspace named is the working directory, or one lies in it or holds it (the user chose
    that folder)."""
    if a.no_config or a.config or getattr(a, "workspaces_as_given", False) or not a.workspace:
        return None
    here = logical_cwd()
    try:
        if not (Path(here) / CONFIG_NAME).is_file():
            return None
    except OSError:
        return None
    # The first workspace named is this directory (in any spelling: ., $PWD/, ../proj): it is the main one already.
    # One that lies in it or holds it is the folder the user chose (--workspace packages/web from a monorepo's
    # root): their order stands, and the project file that applies is that folder's.
    try:
        real = Path(here).resolve()
        named = [Path(os.path.expanduser(value)).resolve() for value in a.workspaces]
    except (OSError, RuntimeError):
        return None
    if not named or named[0] == real or any(real in path.parents or path in real.parents for path in named):
        return None
    return here


def parse_args(argv, parser=None):
    """PARSER: a build_parser() to read ARGV with, for a caller that reads the options of many starts (list --folders:
    building the parser, 150 options, took 4 ms for each start); the reading is the same as with a parser of its own."""
    # The separator belongs to this wrapper; everything afterwards is opaque.
    tail = []
    if "--" in argv:
        pos = argv.index("--")
        argv, tail = argv[:pos], argv[pos + 1:]
    if parser is None and asks_for_help(argv):
        a = build_parser(argv[0] if argv else None).parse_args(argv)  # (its own --help: the agent's option groups)
    else:
        with PARSER_LOCK if parser is None else contextlib.nullcontext():
            used = shared_parser(argv[0] if argv else None) if parser is None else parser
            a = used.parse_args(argv)
            # argparse hands out an option's default (and constant) itself: a list this function adds to below (a
            # preset's hosts, a login's host) must be this reading's own, or the parser's next reading began with it.
            for action in used._actions:
                value = getattr(a, action.dest, None)
                if isinstance(value, (list, dict, set)) and (value is action.default or value is action.const):
                    setattr(a, action.dest, copy.deepcopy(value))
    expand_domains(a)
    expand_shared_wildcards(a)
    split_tcp_names(a)
    # Commas are invalid in workspace paths, so they can separate entries.
    a.workspaces = [part for value in (a.workspace or [logical_cwd()]) for part in value.split(",")]
    a.cwd_project = project_directory(a)
    if a.cwd_project:
        # The directory you are in holds a project configuration: it is the project (/work, and the file that
        # applies), and what --workspace names comes after it. Without a project file here, --workspace decides as
        # before. Starts built by sandbox-ai itself (the app, the web interface, team members, `resume` and
        # `restart`) pass --workspaces-as-given, so their own working directory can never take a project over.
        real = Path(a.cwd_project).resolve()  # named again in another spelling (--workspace .): listed once
        a.workspaces = [a.cwd_project, *(w for w in a.workspaces if Path(os.path.expanduser(w)).resolve() != real)]
    a.subnet_origin = {}  # where a --subnet/--subnet6 came from when no option set it (defaults, policy)
    a.workspace = a.workspaces[0]
    a.gui = a.gui or bool(a.gui_vnc)
    for name in a.profile:
        profile = PROFILES[name]
        a.presets += [preset for preset in profile.get("presets", []) if preset not in a.presets]
        for flag in ("frontier", "dns", "egress_all_allow", "offline"):
            if profile.get(flag):
                setattr(a, flag, True)
    a.implied_allows = {}  # what further options opened, by source (reach(): "what it may reach, and why")
    before = opened_now(a)
    credentials = []
    for kind, value in git_token_values(a):
        try:
            credentials.append(git_token_credential(value, kind))
        except ValueError:
            continue  # validate() reports it
    try:
        credentials += [credential for credential, _ in git_credentials_file(a)[0]]
    except ValueError:
        pass  # validate() reports it
    for credential in credentials:
        if credential["loopback"]:
            # Reachable only through pasta's host forward; validate() refuses other setups.
            if loopback_reachable(a) and str(credential["port"]) not in a.allow_host_port:
                a.allow_host_port.append(str(credential["port"]))
        elif credential["url"] == "https://github.com":
            if "github" not in a.presets:
                a.presets.append("github")  # api.github.com and the download hosts too
        elif credential["host"] not in a.allow_host:  # pins the name; other ports need --allow-tcp
            a.allow_host.append(credential["host"])
    before = note_opened(a, "git-login", before)
    for host, _, _ in api_key_values(a, check=False):
        if host not in a.allow_host:
            a.allow_host.append(host)  # validate() reports a wrong --api-key
    before = note_opened(a, "api-key", before)
    for host in publish_hosts(a):
        if host not in a.allow_host:
            a.allow_host.append(host)
    before = note_opened(a, "publish", before)
    if a.llm:
        llm = load_llm_module()
        llm.network_options(a, loopback_reachable(a))
        try:
            a.llm_vpn_note = llm.apply_vpn(a)
        except ValueError as exc:  # (its VPN beside another --vpn: refused by validate, with the ways on - R29)
            if not getattr(exc, "vpn_clash", False):
                raise
            a.llm_vpn_note, a.llm_vpn_clash = None, str(exc)
        before = note_opened(a, "llm", before)
    if getattr(a, "ssh_key", None):  # ssh key agent: the addresses among the targets of a key container's key
        load_ssh_key_agent_module().network_options(a)  # (their source in reach(): "ssh key NAME")
        load_ssh_proxy_module().network_options(a)  # the same for the targets of a key of mode proxy
    # --AGENT-enable: each feature's hosts (and secrets) for the run's agent, or for one --with: they are the run's.
    if "hermes" in team(a):
        load_hermes_module().network_options(agent_view(a, "hermes"))
    for agent in ("qwen", "goose", "openhands", "nanobot", "letta", "opencode2", "pi", "omp", "vibe", "zcode"):
        if agent in team(a):
            agent_module(agent).network_options(agent_view(a, agent))
    note_opened(a, "feature", before)
    if not hasattr(a, "image_given"):  # (--image named it: never rebuilt by itself - launcher_03.refresh_check)
        a.image_given = a.image is not None
    if a.image is None and companions(a) and not a.image_variant:
        # Every agent of the run in one image: the team image, with the layers of the agents beyond its base (a
        # built one that holds them all is taken instead when this one is not there: start_image_checks).
        a.image = team_image_for(team(a))
        a.team_image_chosen = True
    if a.image is None:
        a.image = f"localhost/{a.agent}-sandbox{'-' + a.image_variant if a.image_variant else ''}:latest"
    a.agent_args = tail
    return a


def settle_network(a, hosts, resolve_names):
    """Once the allowed HOSTS are resolved (RESOLVE_NAMES resolves further names the same way: by the host, the
    Podman machine or, with --vpn, from what the tunnel resolved): --llm's name on a port other than 443 is pinned
    and opened on that port alone, and no address lies inside the sandbox's own network."""
    try:
        a.llm_pins = load_llm_module().resolved_network(a, hosts, resolve_names) if a.llm else {}
        if getattr(a, "ssh_key", None):  # ssh key agent: the names among a key container's targets, pinned like --llm's
            a.llm_pins = {**a.llm_pins, **load_ssh_key_agent_module().resolved_network(a, hosts, resolve_names),
                          **load_ssh_proxy_module().resolved_network(a, hosts, resolve_names)}
    except Unresolved as exc:  # the --llm server's name: the start cannot work without it
        raise ValueError(required_refusal(a, exc, sorted(exc.failed))) from None
    a.follow_pins = follow_tcp_network(a, hosts, resolve_names)  # --allow-tcp NAME:PORT (pinned with --llm's)
    a.llm_pins = {**a.follow_pins, **a.llm_pins}
    resolved = [addr for values in hosts.values() for addr in values]
    own_address_subnets(a, resolved)
    check_subnets(a, resolved)
    if not a.podman_url:  # (a remote engine's sandbox reaches that machine, not this one)
        warn_own_addresses(a)
    # (as an MCP server's --allow-tcp and --allow-private: mcp.metadata_said)
    for line in metadata_warnings(tcp_targets(a), getattr(a, "allow", None) or []):
        warner(None)(line)
    for key, version in (("subnet", "ipv4"), ("subnet6", "ipv6")):
        if getattr(a, key):
            entry = sandbox_network(a)[version]
            print(f"agent-sandbox: sandbox network {printable(subnet_label(a, key))}: the sandbox "
                  f"{entry['address']}, gateway {entry['gateway']}", file=sys.stderr)


def domain_of(value):
    """The domain --allow-domain VALUE names: lower case, without one leading "*." or "." and one trailing "."
    (*.example.com, .example.com and example.com. all name example.com). ValueError, naming --allow-domain, for a
    value that is no host name in ASCII (a name in another script is given in its xn-- form), for a top-level domain
    alone and for what --allow-host '*.DOMAIN' refuses: a public suffix (co.uk) or a hosting service (github.io), or
    a name below one, where anyone can have a name of their own."""
    shown = printable(str(value))[:100]
    name = str(value).lower()
    name = name[2:] if name.startswith("*.") else name[1:] if name.startswith(".") else name
    name = name[:-1] if name.endswith(".") else name
    if not name.isascii():
        raise ValueError(f"--allow-domain {shown}: a name outside ASCII is given in its xn-- form (as --allow-host "
                         "takes it)")
    if len(name) > 253 or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
                                  for part in name.split(".")):
        raise ValueError(f"--allow-domain {shown}: not a domain name such as example.com")
    if "." not in name:
        raise ValueError(f"--allow-domain {shown}: a whole top-level domain, where anyone can have a name of their "
                         f"own; give a domain below it, such as example.{name}")
    try:
        RUNTIME.wildcard_suffix("*." + name)
    except RUNTIME.SharedWildcardError as exc:
        raise ValueError(f"--allow-domain {name}: refused: it reaches {exc.shared}, where anyone can have a name of "
                         f"their own (a hosting or cloud service): the agent could open any server anyone rents below "
                         f"{exc.shared}, and send data there; give the hosts by name instead, or accept that risk with "
                         f"--allow-shared-wildcard '*.{name}' (and --allow-host {name})") from None
    except ValueError as exc:
        raise ValueError(f"--allow-domain {name}: " + str(exc).replace("not a host wildcard here", "refused", 1)
                         .replace("not a host wildcard *.DOMAIN.TLD", "not a domain such as example.com", 1)) from None
    return name


def expand_shared_wildcards(a):
    """--allow-shared-wildcard '*.DOMAIN' as what it means: --allow-host '*.DOMAIN', its risk confirmed (the one place
    it is turned into it). a.shared_confirmed: the wildcards (lower case) whose risk the human confirmed - given so,
    or answered yes to on a terminal (confirm_shared_wildcards). Returns the host entries it added."""
    added = []
    a.shared_confirmed = set(getattr(a, "shared_confirmed", None) or ())
    for value in getattr(a, "allow_shared_wildcard", None) or []:
        host = str(value).lower()
        a.shared_confirmed.add(host)
        if host not in a.allow_host:
            a.allow_host.append(host)
            added.append(host)
    return added


def shared_wildcards(a):
    """{"*.DOMAIN": the shared suffix} of the run's host wildcards below a shared service whose risk the human
    confirmed (run.json and config.json "shared_wildcards", the plan, sandbox-ai report: marked as a risk)."""
    found = {}
    for host in host_wildcards(a):
        if host in (getattr(a, "shared_confirmed", None) or ()):
            with contextlib.suppress(ValueError):
                shared = RUNTIME.shared_wildcard(host)
                if shared:
                    found[host] = shared
    return dict(sorted(found.items()))


def confirm_shared_wildcards(a, ask=None):
    """The host wildcards of A below a shared service (--allow-host '*.DOMAIN') not confirmed yet: confirmed by --yes,
    or by the human's yes to "allow anyway? [y/N]" on a terminal (ASK: the question, for tests; None: asked on the
    terminal when standard input and error are one). What stays unconfirmed is refused by validate(), naming
    --allow-shared-wildcard. Then each confirmed one is said as a warning with its risk. Returns the risks said."""
    risks = []
    for host in dict.fromkeys(h for h in a.allow_host if h.startswith("*.")):
        try:
            risk = RUNTIME.shared_wildcard_risk(host)
        except ValueError:
            risk = None
        if not risk:
            continue
        if host not in a.shared_confirmed:
            if getattr(a, "yes", False):
                a.shared_confirmed.add(host)
                a.shared_answered = [*getattr(a, "shared_answered", []), host]
            else:
                question = ask
                if question is None and sys.stdin.isatty() and sys.stderr.isatty():
                    def question(text):
                        print(f"agent-sandbox: {printable(text)}", file=sys.stderr)
                        try:
                            return input("agent-sandbox: allow anyway? [y/N] ").strip().lower() in ("y", "yes")
                        except EOFError:
                            return False
                if question is not None and question(f"--allow-host {host}: {risk}"):
                    a.shared_confirmed.add(host)
                    a.shared_answered = [*getattr(a, "shared_answered", []), host]
        if host in a.shared_confirmed:
            risks.append(risk)
            warner()(f"--allow-shared-wildcard {host}: {risk} (you confirmed it)")
    return risks


def confirmed_argv(a, argv):
    """ARGV with what was confirmed by the start's risk question or --yes (a.shared_answered: wildcards below a shared
    service given with --allow-host) as --allow-shared-wildcard, before a "--": the options a session keeps for its
    supervisor and its later runs, which have no terminal to ask on (and must not ask unseen in tmux)."""
    added = [token for host in getattr(a, "shared_answered", None) or [] for token in ("--allow-shared-wildcard", host)]
    if not added:
        return list(argv)
    at = argv.index("--") if "--" in argv else len(argv)
    return [*argv[:at], *added, *argv[at:]]


def expand_domains(a):
    """--allow-domain DOMAIN as what it means, the one place it is turned into it: --allow-host DOMAIN and
    --allow-host '*.DOMAIN' (each once), so that everything after the parser (pins, wildcards, the policy, the
    modes, the plan) sees only those. A value domain_of refuses adds nothing (validate() reports it). Returns the
    host entries it added."""
    added = []
    for value in getattr(a, "allow_domain", None) or []:
        try:
            domain = domain_of(value)
        except ValueError:
            continue
        for host in (domain, "*." + domain):
            if host not in a.allow_host:
                a.allow_host.append(host)
                added.append(host)
    return added


def allowed_hosts(a):
    """The names pinned at the start and allowed on TCP/443 (no wildcards: see host_wildcards)."""
    if a.offline:
        return []
    defaults = [host for agent in provider_agents(a) for host in PROVIDERS[agent]]
    return list(dict.fromkeys(([] if a.no_provider_defaults or a.local_config else defaults)
                              + (FRONTIER if a.frontier else [])
                              + [host for preset in a.presets for host in PRESETS[preset]]
                              + [host for host in a.allow_host if not host.startswith("*.")]))


def host_wildcards(a):
    """--allow-host *.DOMAIN: every name below DOMAIN (not DOMAIN itself), each pinned and opened when it is looked
    up: the DNS stub holds the lookup, the launcher answers its question on the host (approvals.watch), the address
    goes back at once. As "*.DOMAIN", sorted."""
    if a.offline:
        return []
    return sorted({host for host in a.allow_host if host.startswith("*.")})


def opened_now(a):
    """What the options open so far: (names, TCP targets, host ports, presets), each a set (note_opened)."""
    return (set(a.allow_host), set(a.allow_tcp), set(a.allow_host_port), set(a.presets))


def note_opened(a, source, before):
    """Remember what was opened since BEFORE (opened_now) as opened by SOURCE (a.implied_allows: {"host:NAME",
    "tcp:IP:PORT", "port:N", "preset:NAME": source}); returns what is open now."""
    now = opened_now(a)
    for kind, was, current in zip(("host", "tcp", "port", "preset"), before, now):
        for value in current - was:
            a.implied_allows.setdefault(f"{kind}:{value}", source)
    return now


# The sources of what a start may reach (reach()), as `sandbox-ai net show` names them; SCOPES: how long each holds.
REACH_SOURCES = {"provider": "the agent's provider", "frontier": "--frontier", "profile": "the profile",
                 "project": "the project file", "option": "the start's options", "approved": "approved always",
                 "toolchain": "a toolchain's registries", "git-login": "a Git login", "api-key": "an API key",
                 "publish": "a publish login", "llm": "--llm", "feature": "an agent feature",
                 "policy": "the administrator's policy", "again": "released again at its resume (this run only)"}
REACH_SCOPES = {"project": "every start of the project", "approved": "every start of the project"}


def option_values(tokens, names):
    """{option: [values]} of the options NAMES in TOKENS (long forms, as canonical_options writes them; "--x=v" or
    "--x v"; a value may list several, separated by commas or spaces); a flag of NAMES that takes no value: [True]."""
    found, index, tokens = {}, 0, [str(t) for t in tokens or []]
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if token == "--":
            break
        name, has, value = token.partition("=")
        if name not in names:
            continue
        if names[name] is None:  # a flag
            found.setdefault(name, []).append(True)
            continue
        if not has:
            if index >= len(tokens):
                break
            value, index = tokens[index], index + 1
        found.setdefault(name, []).extend(v for v in re.split(r"[\s,]+", value.lower() if names[name] == "lower"
                                                               else value) if v)
    return found


REACH_OPTIONS = {"--allow-host": "lower", "--allow-domain": "lower", "--allow-shared-wildcard": "lower",
                 "--allow-tcp": "", "--allow-udp": "", "--allow": "", "--allow-net": "", "--allow-host-port": "", "--nameserver": "",
                 "--dns": None,
                 "--frontier": None, "--egress-all-allow": None, "--offline": None, "--profile": "",
                 **{f"--allow-{name}": None for name in PRESETS}}


def given_by(tokens):
    """What TOKENS (start options) name themselves: {"hosts", "tcp", "nets", "ports", "presets", "profiles"} (sets)
    and the flags "dns", "frontier", "egress", "offline"."""
    values = option_values(tokens, REACH_OPTIONS)
    hosts = set(values.get("--allow-host", [])) | set(values.get("--allow-shared-wildcard", []))
    for value in values.get("--allow-domain", []):
        try:
            domain = domain_of(value)
        except ValueError:
            continue
        hosts |= {domain, "*." + domain}
    return {"hosts": hosts, "tcp": set(values.get("--allow-tcp", [])), "udp": set(values.get("--allow-udp", [])),
            "nets": set(values.get("--allow", [])) | set(values.get("--allow-net", [])),
            "ports": set(values.get("--allow-host-port", [])), "nameservers": set(values.get("--nameserver", [])),
            "presets": {name for name in PRESETS if values.get(f"--allow-{name}")},
            "profiles": set(values.get("--profile", [])), "dns": bool(values.get("--dns")),
            "frontier": bool(values.get("--frontier")), "egress": bool(values.get("--egress-all-allow")),
            "offline": bool(values.get("--offline"))}


def reach(a):
    """What the start A may reach, and why: [{"kind", "what", "source", "detail"?, "hosts"?, "scope"?}] - its
    provider's hosts, the presets (with their names), host names and wildcards, TCP targets, networks, the host's
    ports, DNS, everything (--egress-all-allow) or nothing (--offline) - each with the source that opened it
    (REACH_SOURCES: the agent's provider, a profile, the project file, the start's own options, an approval
    "always", a toolchain, a Git login, an API key, --llm, an agent feature) and, where it outlasts this start, its
    scope (REACH_SCOPES). For run.json (`sandbox-ai net show` lists it beside what was allowed during the run, the
    app and the web show it) and the plan. What only the policy, the mode or a kill switch takes away is not in it."""
    project = given_by((getattr(a, "project_document", None) or {}).get("options") or [])
    typed = given_by(getattr(a, "start_tokens", None) or [])
    again = given_by(getattr(a, "again_tokens", None) or [])  # (released again at its resume: again_released)
    implied = getattr(a, "implied_allows", None) or {}
    remembered_hosts = set(getattr(a, "remembered_hosts", None) or [])
    approved_tcp = set(getattr(a, "approved_tcp", None) or [])
    plan = getattr(a, "toolchain_plan", None) or {}
    toolchain_hosts, toolchain_presets = set(plan.get("hosts") or []), set(plan.get("presets") or [])
    toolchain_names = ", ".join(str(e.get("name")) for e in plan.get("entries") or [] if isinstance(e, dict))
    profiles = [name for name in getattr(a, "profile", None) or [] if name in PROFILES]
    entries = []

    unresolved = getattr(a, "unresolved_hosts", None) or {}

    def add(kind, what, source, detail=None, **more):
        entry = {"kind": kind, "what": what, "source": source, **({"detail": detail} if detail else {}), **more}
        # A name that did not resolve at the start: {"error", "text"} (a name), {name: ...} (a set's hosts) - net show
        # and the app mark it "not resolved yet" until it is pinned.
        if kind == "https" and what in unresolved:
            entry["unresolved"] = unresolved[what]
        elif more.get("hosts") and any(host in unresolved for host in more["hosts"]):
            entry["unresolved"] = {host: unresolved[host] for host in more["hosts"] if host in unresolved}
        if source in REACH_SCOPES:
            entry["scope"] = REACH_SCOPES[source]
        entries.append(entry)

    def source_of(kind, value, given_key):
        """(source, detail) of VALUE: the project file, the start's options, an approval, a toolchain, another
        option that implies it (implied_allows), else the start's options (a preset's, the mode's, the app's)."""
        if value in project[given_key]:
            return "project", getattr(a, "project_config", None)
        if value in again[given_key] and value not in project[given_key]:
            return "again", None
        if value in typed[given_key]:
            return "option", None
        if kind == "host" and value in remembered_hosts or kind == "tcp" and value in approved_tcp:
            return "approved", None
        if kind == "host" and value in toolchain_hosts:
            return "toolchain", toolchain_names
        if f"{kind}:{value}" in implied:
            source = implied[f"{kind}:{value}"]
            return source, getattr(a, "llm", None) if source == "llm" else None
        return "option", None

    if a.offline:
        add("nothing", "--offline", "project" if project["offline"] else "profile" if "offline" in profiles
            else "option", "offline" if "offline" in profiles and not project["offline"] else None)
        return entries
    if a.egress_all_allow:
        source = "project" if project["egress"] else "profile" if "egress-all" in profiles and not typed["egress"] \
            else "option"
        add("everything", "--egress-all-allow", source, "egress-all" if source == "profile" else None)
    covered = set()
    if not (a.no_provider_defaults or a.local_config):
        for agent in provider_agents(a):
            hosts = [host for host in PROVIDERS.get(agent, []) if host not in covered]
            if hosts:
                add("preset", agent, "provider", agent, hosts=hosts)
                covered.update(hosts)
    if a.frontier:
        hosts = [host for host in FRONTIER if host not in covered]
        if hosts:
            by_profile = [p for p in profiles if PROFILES[p].get("frontier")]
            source = "project" if project["frontier"] else "option" if typed["frontier"] or not by_profile \
                else "profile"
            add("preset", "--frontier", source, by_profile[0] if source == "profile" else None, hosts=hosts)
            covered.update(hosts)
    for name in a.presets:
        hosts = PRESETS.get(name, [])
        by_profile = [p for p in profiles if name in PROFILES[p].get("presets", [])]
        if name in project["presets"]:
            source, detail = "project", getattr(a, "project_config", None)
        elif name in typed["presets"]:
            source, detail = "option", None
        elif by_profile:
            source, detail = "profile", by_profile[0]
        elif name in toolchain_presets:
            source, detail = "toolchain", toolchain_names
        elif f"preset:{name}" in implied:
            source, detail = implied[f"preset:{name}"], None
        else:
            source, detail = "option", None
        add("preset", f"--allow-{name}", source, detail, hosts=list(hosts))
        covered.update(hosts)
    for host in allowed_hosts(a):
        if host not in covered:
            add("https", host, *source_of("host", host, "hosts"))
            covered.add(host)
    for wildcard in host_wildcards(a):
        add("wildcard", wildcard, *source_of("host", wildcard, "hosts"))
    named = {}  # --allow-tcp NAME:PORT: the name, the addresses it was opened on at the start (it follows them)
    for name, port in getattr(a, "allow_tcp_names", None) or []:
        given = f"{name}:{port}"
        hosts = [t.rpartition(":")[0].strip("[]") for t in a.allow_tcp if implied.get(f"tcp:{t}") == f"--allow-tcp {given}"]
        named.update((t, given) for t in a.allow_tcp if implied.get(f"tcp:{t}") == f"--allow-tcp {given}")
        add("tcp", given, source_of("tcp", given, "tcp")[0], "followed", hosts=hosts)
    for target in dict.fromkeys(a.allow_tcp):
        if target not in named:
            add("tcp", target, *source_of("tcp", target, "tcp"))
    for target in dict.fromkeys(getattr(a, "allow_udp", None) or []):
        add("udp", target, *source_of("udp", target, "udp"))
    for net in dict.fromkeys(a.allow):
        add("network", net, *source_of("net", net, "nets"))
    for port in dict.fromkeys(str(p) for p in a.allow_host_port):
        add("host-port", port, *source_of("port", port, "ports"))
    servers = nameservers(a)
    if servers:
        if a.nameserver:
            source = "project" if set(a.nameserver) <= project["nameservers"] else \
                "again" if set(a.nameserver) <= again["nameservers"] else "option"
        elif a.egress_all_allow and not a.dns:
            source = entries[0]["source"] if entries and entries[0]["kind"] == "everything" else "option"
        else:
            source = "project" if project["dns"] else "option" if typed["dns"] or "dns" not in profiles else "profile"
        add("dns", ", ".join(servers), source, "dns" if source == "profile" else None)
    for target in getattr(a, "vpn_bypass_tcp", None) or []:
        add("tcp", str(target), "option", "past Tor")
    return entries


def reach_source_text(entry):
    """How `sandbox-ai net show` names the source of a reach() ENTRY: "the agent's provider (claude)",
    "the project file (/path/.sandbox-ai.json)"."""
    text = REACH_SOURCES.get(entry.get("source"), str(entry.get("source")))
    return f"{text} ({entry['detail']})" if entry.get("detail") else text


def recorded_reach(a):
    """reach(A) for run.json and the plan; [] where it cannot be told (never stops a start: it only explains)."""
    try:
        return reach(a)
    except Exception as exc:  # noqa: BLE001 - an explanation, never a reason to refuse a start
        LOG.warning("start", f"what the start may reach could not be listed: {exc}")
        return []


def host_ports(a):
    """Sorted unique ports from --allow-host-port."""
    ports = set()
    for value in a.allow_host_port:
        if not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= 65535:
            raise ValueError(f"--allow-host-port expects a TCP port 1-65535: {value!r}")
        ports.add(int(value))
    web = sorted(ports & set(web_service_ports()))
    if web:
        raise ValueError(f"--allow-host-port {web[0]}: the web interface (sandbox-ai web) listens there; no sandbox "
                         "may reach it")
    return sorted(ports)


WEB_DEFAULT_PORT = 8443  # sandbox-ai web's own port by default (webui.DEFAULT_LISTEN: a test keeps them alike)


def web_service_ports():
    """The ports every running `sandbox-ai web` listens on (sorted): each one's record (web/listen-PID.json; an
    older one's listen.json) while its PID lives. Two may run at once (loopback and the LAN): each port counts."""
    folder = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "web"
    try:
        paths = [folder / "listen.json", *folder.glob("listen-*.json")]
    except OSError:
        return []
    found = set()
    for path in paths:
        try:
            record = json.loads(path.read_text())
            port, pid = int(record["port"]), int(record["pid"])
            os.kill(pid, 0)
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            continue
        if 1 <= port <= 65535:
            found.add(port)
    return sorted(found)


def pod_network(a):
    """Podman --network value; host ports are pasta's namespace-to-host forwards (-T), a --subnet/--subnet6 its
    address (-a), IPv4 prefix (-n; IPv6 is a /64) and gateway (-g), laid out as slirp4netns would."""
    if a.offline:
        return "none"
    if a.network:
        return a.network
    # macOS: pasta runs in podman machine's VM, its -T reaches the VM's loopback; the supervisor relays the ports
    # to the Mac instead (runtime.PortRelay).
    ports = host_ports(a) if not on_machine(a) else []
    options = list(PASTA_OPTIONS)
    if host_loopback(a) and not on_machine(a):
        # The mode open: this host's loopback at HOST_LOOPBACK_PASTA (pasta 2024_08_21 and later), the gateway stays the
        # gateway (--map-host-loopback in place of --no-map-gw, which is "--map-host-loopback none").
        index = options.index("--no-map-gw")
        options[index:index + 1] = ["--map-host-loopback", HOST_LOOPBACK_PASTA]
        # Inbound too (Pentest Mode's restart, the user 2026-12-30): every port the agent listens on is forwarded from
        # this host's addresses - a reverse shell's callback, a listener a target calls back (the input chain accepts).
        for flag in ("-t", "-u"):
            index = options.index(flag)
            options[index + 1] = "auto"
    if ports:
        index = options.index("-T")
        options[index:index + 2] = [part for port in ports for part in ("-T", str(port))]
    for key in ("subnet", "subnet6"):
        if getattr(a, key, None):
            net = ipaddress.ip_network(getattr(a, key))
            hosts = subnet_hosts(net)
            options += ["-a", hosts["address"], *(["-n", str(net.prefixlen)] if net.version == 4 else []),
                        "-g", hosts["gateway"]]
    if getattr(a, "subnet", None):
        # DNS sent to .3 goes to the host's resolvers, as slirp4netns's forwarder does; the firewall lets it
        # through only for --nameserver .3. Podman adds its own (169.254.1.1) only when none is given.
        options += ["--dns-forward", subnet_hosts(ipaddress.ip_network(a.subnet))["dns"]]
    elif host_resolver(a):  # (the mode open asks it: given here, not left to a Podman that adds it - 5.0 and later)
        options += ["--dns-forward", host_resolver(a)]
    return "pasta:" + ",".join(options)


def pasta_rst(a):
    """Whether the start's pod is on pasta's network (pod_network), not behind a VPN: its supervisor gives pasta's
    resets their ACK (runtime.pasta_rst_text - a pasta before 2025_01_21 sends a refusal without it, and a closed port
    looked filtered)."""
    return a.backend == "podman" and not getattr(a, "vpn", None) and pod_network(a).startswith("pasta:")


def slirp_command(a, pid, ready_fd):
    """slirp4netns for the bwrap sandbox PID: its own network or --subnet (--cidr; slirp4netns places the sandbox
    at .100, its gateway at .2 and its DNS forwarder at .3), IPv6 always fd00::/64, the host's loopback hidden - in the
    mode open reached at the gateway (host_loopback)."""
    return ["slirp4netns", "--configure", *([] if host_loopback(a) else ["--disable-host-loopback"]),
            "--enable-sandbox", "--enable-seccomp",
            "--enable-ipv6", *([f"--cidr={a.subnet}"] if getattr(a, "subnet", None) else []),
            "--ready-fd", str(ready_fd), str(pid), "tap0"]


# Where the mode open puts this host's loopback for a Podman start on Linux: an address of the link-local range that
# Podman's own (169.254.1.1 its DNS forwarder, 169.254.1.2 host.containers.internal) leave free.
HOST_LOOPBACK_PASTA = "169.254.1.3"


def host_loopback(a):
    """{"address", "how"}: where the start A reaches this host's loopback (127.0.0.1 there) - only in the mode open
    (modes.open_addresses), on its own network (not --offline, --network or behind a VPN); None otherwise. pasta maps
    HOST_LOOPBACK_PASTA to it, slirp4netns its gateway (10.0.2.2, the .2 of --subnet), podman machine on a Mac reaches
    the Mac's loopback at the Mac's address in the VM (machine_host)."""
    if not MODES.open_addresses(a) or a.offline or getattr(a, "network", None) or getattr(a, "vpn", None):
        return None
    if a.backend == "bwrap":
        net = ipaddress.ip_network(a.subnet) if getattr(a, "subnet", None) else ipaddress.ip_network(SLIRP_SUBNETS[0])
        return {"address": subnet_hosts(net)["gateway"], "how": "slirp4netns: its gateway is this host's loopback"}
    if on_machine(a):
        return {"address": machine_host(), "how": "podman machine: the Mac's address in the VM leads to its loopback"}
    return {"address": HOST_LOOPBACK_PASTA, "how": "pasta --map-host-loopback"}


# pasta's forwarder to this host's resolver (the first nameserver of its /etc/resolv.conf; Podman's own address for it):
# what the mode open resolves names with (host_resolver).
PASTA_DNS_FORWARD = "169.254.1.1"


def host_resolver(a):
    """The address at which the start A asks this host's own resolver - only in the mode open (its "addresses", as
    host_loopback), on its own network: pasta's forwarder (PASTA_DNS_FORWARD; in podman machine's VM the VM's resolver,
    gvproxy, which asks the Mac's), slirp4netns's (.3 of its network), with a --subnet its .3 on both. Each sends a
    lookup to this host's /etc/resolv.conf nameservers (a systemd-resolved 127.0.0.53 too: open keeps the host's
    loopback reachable), so LAN names resolve as on the host. None otherwise (lax asks the public ones)."""
    if not MODES.open_addresses(a) or a.offline or getattr(a, "network", None) or getattr(a, "vpn", None):
        return None
    if getattr(a, "subnet", None):
        return subnet_hosts(ipaddress.ip_network(a.subnet))["dns"]
    if a.backend == "bwrap":
        return subnet_hosts(ipaddress.ip_network(SLIRP_SUBNETS[0]))["dns"]
    return PASTA_DNS_FORWARD


# Podman's host.containers.internal on pasta's network (Podman 5.3 and later: --map-guest-addr): this host itself, at
# its own address - where the sandbox's own copy of that address leads back into the sandbox.
PODMAN_GUEST_HOST = "169.254.1.2"


def host_hidden(a):
    """[address]: where the start A would reach this host itself - podman machine's address of the Mac (its loopback,
    machine_host) and gvproxy's gateway (its API forwards ports to the Mac), Podman's host.containers.internal
    (PODMAN_GUEST_HOST), slirp4netns's gateway (the host's loopback: 10.0.2.2, the .2 of --subnet). Its firewall and
    proxy refuse them to whatever opens everything (--egress-all-allow, a range such as 0.0.0.0/0): only a pair the
    human names (--allow-tcp, an answered question) and --allow-host-port reach one (the user 2026-12-28: no mode but
    open reaches the host's services). [] in the mode open (host_loopback) and without a network (--offline)."""
    if MODES.open_addresses(a) or a.offline:
        return []
    found = []
    if on_machine(a):
        host = machine_host()
        found += [host, str(ipaddress.ip_network(f"{host}/24", strict=False)[1])]
    if getattr(a, "network", None):
        return found
    if a.backend == "bwrap":
        net = ipaddress.ip_network(a.subnet) if getattr(a, "subnet", None) else ipaddress.ip_network(SLIRP_SUBNETS[0])
        found.append(subnet_hosts(net)["gateway"])
    else:
        found.append(PODMAN_GUEST_HOST)
    return list(dict.fromkeys(found))


def subnet_hosts(net):
    """{"address", "gateway", "dns"} of the sandbox's own network NET (see SUBNET_HOSTS)."""
    return {name: str(net[offset if net.version == 4 else int(str(offset), 16)])
            for name, offset in SUBNET_HOSTS.items()}


def parse_subnet(value, version, option="--subnet"):
    """VALUE as the network of a sandbox's own default network, IPv4 or IPv6 by VERSION; ValueError says why not."""
    example = "10.20.0.0/24" if version == 4 else "fd20::/64"
    if not isinstance(value, str) or "%" in value or "/" not in value:
        raise ValueError(f"{option} expects a network with its prefix, such as {example}: {value!r}")
    try:
        net = ipaddress.ip_network(value)
    except ValueError:
        try:
            loose = ipaddress.ip_network(value, strict=False)
        except ValueError:
            raise ValueError(f"{option} expects a network with its prefix, such as {example}: {value!r}") from None
        # slirp4netns refuses 10.0.2.100/24 as well: the network is named, not an address in it.
        raise ValueError(f"{option} {value}: give the network address, {loose}") from None
    if net.version != version:
        raise ValueError(f"{option} expects an IPv{version} network such as {example}: {value!r}")
    for kind in ("loopback", "link_local", "multicast"):
        if getattr(net, f"is_{kind}"):
            raise ValueError(f"{option} {value} is a {kind.replace('_', '-')} network; choose a private range")
    low, high = SUBNET_PREFIXES[version]
    if not low <= net.prefixlen <= high:
        raise ValueError(f"{option} {value}: the prefix must be " + (f"/{low}" if low == high else f"/{low} to /{high}")
                         + (" (the sandbox takes the 100th address)" if version == 4 else
                            " (pasta and slirp4netns configure the interface as a /64)"))
    if not any(net.subnet_of(r) for r in SUBNET_RANGES[version]):
        raise ValueError(f"{option} {value}: not a private range ({', '.join(map(str, SUBNET_RANGES[version]))}): the "
                         "sandbox would no longer reach the real addresses in it; choose a network inside one of them")
    return net


def host_routes(files=None):
    """Networks this host routes to (main table, default routes left out), from /proc/net/route and
    /proc/net/ipv6_route. An unreadable file counts as no routes: the check spares clashes, it guards nothing."""
    files = files or ROUTE_FILES
    routes = []
    for path, version in zip(files, (4, 6)):
        try:
            lines = Path(path).read_text().splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        for line in lines[1:] if version == 4 else lines:
            fields = line.split()
            try:
                if len(fields[1 if version == 4 else 0]) != (8 if version == 4 else 32):
                    continue
                if version == 4:
                    # Hexadecimal in the kernel's byte order.
                    address, mask = (int(fields[i], 16).to_bytes(4, sys.byteorder) for i in (1, 7))
                    net = ipaddress.IPv4Network((ipaddress.IPv4Address(address),
                                                 bin(int.from_bytes(mask, "big")).count("1")), strict=False)
                else:
                    net = ipaddress.IPv6Network((int(fields[0], 16), int(fields[1], 16)), strict=False)
            except (IndexError, ValueError, OverflowError):
                continue
            if net.prefixlen and not (net.is_loopback or net.is_link_local or net.is_multicast):
                routes.append(net)
    return routes


HOST_ADDRESS_FILES = ("/proc/net/fib_trie", "/proc/net/if_inet6")


def host_addresses(files=None, run=None):
    """This computer's own addresses (loopback and link-local left out), from /proc/net/fib_trie (its LOCAL /32
    entries) and /proc/net/if_inet6 on Linux, else (macOS: no /proc) from `ifconfig -a` (RUN: subprocess.run). [] when
    none can be read: it only warns (warn_own_addresses), it guards nothing."""
    found = []
    for path, version in zip(files or HOST_ADDRESS_FILES, (4, 6)):
        try:
            lines = Path(path).read_text().splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        last = None
        for line in lines:
            words = line.split()
            if version == 4:
                if len(words) == 2 and words[0] == "|--":
                    last = words[1]
                elif "/32 host LOCAL" in line and last:
                    found.append(last)
            elif words and re.fullmatch(r"[0-9a-fA-F]{32}", words[0]):
                found.append(str(ipaddress.IPv6Address(int(words[0], 16))))
    if not found and not any(Path(path).exists() for path in files or HOST_ADDRESS_FILES):
        try:
            done = (run or subprocess.run)(["ifconfig", "-a"], stdin=subprocess.DEVNULL, capture_output=True,
                                           text=True, timeout=5)
            text = done.stdout if done.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            text = ""
        found = [match.split("%")[0] for match in re.findall(r"^\s*inet6? ([0-9A-Fa-f:.%a-z0-9]+)", text or "", re.M)]
    addresses = []
    for value in found:
        try:
            address = ipaddress.ip_address(value)
        except ValueError:
            continue
        if not (address.is_loopback or address.is_link_local or address.is_unspecified) and str(address) not in addresses:
            addresses.append(str(address))
    return addresses


def metadata_warnings(pairs, nets=()):
    """[warning] for each (address, port) of PAIRS (--allow-tcp, net allow --allow-tcp) that is a cloud's metadata
    service, named exactly, and each --allow-net range of NETS that holds one (metadata_held): it is opened - you named
    it - and what it hands the sandbox is said (the same rule as an MCP server's --allow-tcp and --allow-private,
    mcp.metadata_said - the user, 2026-12-28; by a name it is never followed: runtime.follow_refusal)."""
    found = []
    for address, port in pairs:
        try:
            ip = ipaddress.ip_address(str(address))
        except ValueError:
            continue
        if ip in RUNTIME.FOLLOW_METADATA or (ip.version == 6 and ip.ipv4_mapped in RUNTIME.FOLLOW_METADATA):
            found.append(f"--allow-tcp {printable(str(address))}:{int(port)} is a cloud's metadata service: the sandbox "
                         "reaches it and can take this host's cloud credentials there (its instance role, tokens)")
    for value in nets:
        held = metadata_held(value)
        if held:
            found.append(f"--allow-net {printable(str(value))} holds a cloud's metadata service ({', '.join(held)}): the "
                         "sandbox reaches it and can take this host's cloud credentials there (its instance role, "
                         "tokens)")
    return found


def metadata_held(value):
    """The clouds' metadata services (runtime.FOLLOW_METADATA) the network or address VALUE holds, in any notation (an
    IPv4-mapped one, ::ffff:169.254.0.0/112, as its IPv4 network): [address]; [] for none or what is no network."""
    try:
        net = ipaddress.ip_network(str(value).strip(), strict=False)
    except ValueError:
        return []
    if net.version == 6 and net.subnet_of(ipaddress.ip_network("::ffff:0:0/96")):
        net = ipaddress.ip_network((int(net.network_address) & 0xFFFFFFFF, net.prefixlen - 96))
    return [str(ip) for ip in RUNTIME.FOLLOW_METADATA if ip.version == net.version and ip in net]


def warn_own_addresses(a, addresses=None, warn=None):
    """A warning for each --allow range that holds one of this computer's own ADDRESSES (host_addresses): the sandbox
    reaches what listens there on this computer (pasta and podman machine connect from it), past --allow-host-port.
    You decide: it is said, not refused (a pentest's range may hold the tester's own machine on purpose)."""
    nets = []
    for value in getattr(a, "allow", None) or []:
        try:
            nets.append((value, ipaddress.ip_network(value, strict=False)))
        except ValueError:
            continue
    if not nets:
        return
    say = warner(warn)
    for address in (host_addresses() if addresses is None else addresses):
        ip = ipaddress.ip_address(address)
        for value, net in nets:
            if ip.version == net.version and ip in net and net.num_addresses == 1:
                # (named alone: every port of it, the sandbox on a network of its own - own_address_subnets)
                say(f"--allow-net {value} is {address}, an address of this computer: the sandbox reaches every port "
                    "this computer serves there (one port alone: --allow-host-port PORT)")
                break
            if ip.version == net.version and ip in net:
                say(f"--allow {value} holds {address}, an address of this computer: the sandbox reaches what listens "
                    "there on this computer (a host port goes through --allow-host-port instead); narrow the range "
                    "if that is not meant")
                break


# Podman's default network (pasta) gives the sandbox this computer's own address: a connection to it stays inside the
# sandbox, where nothing listens - the proxy's dial is refused and the client reset (CI 13: ARTEX's curl to an
# --allow-tcp target on the runner's own address). Where the run names an address of this computer exactly (an
# --allow-tcp pair, an --allow-net of that one address, an allowed host's address), the sandbox gets the first of these
# networks that is clear of the host's routes and of every allowed destination (as --subnet gives it): pasta then makes
# that connection on this computer - every port of it for --allow-net (the user 2026-12-30: "allow-net ... sollte jetzt
# nicht der ganze host also alle ports erreichbar sein"; every port was refused inside the sandbox). An --allow range
# holding one changes nothing: there the host stays hidden as before (warn_own_addresses).
OWN_ADDRESS_SUBNETS = {4: (*(f"10.231.{n}.0/24" for n in range(16)), "172.31.231.0/24", "192.168.231.0/24",
                           "100.127.231.0/24"),
                       6: tuple(f"fd5a:1d0:0:{n:x}::/64" for n in range(16))}


def single_address_nets(a):
    """[(value, network)] of the start A's --allow-net values that name one address (192.0.2.7, 192.0.2.7/32,
    2001:db8::7/128): what own_address_subnets counts as an address named exactly. A range, or a value that is no
    network, is none."""
    found = []
    for value in getattr(a, "allow", None) or []:
        try:
            net = ipaddress.ip_network(str(value), strict=False)
        except ValueError:
            continue
        if net.num_addresses == 1:
            found.append((str(value), net))
    return found


def own_address_subnets(a, addresses=(), own=None, warn=None):
    """A network of its own (a.subnet, a.subnet6, with its origin) for a sandbox on Podman's default network whose run
    names an address of this computer (OWN, else host_addresses) exactly - an --allow-tcp pair, an --allow-net of that
    one address (single_address_nets), an allowed host's resolved ADDRESSES: pasta would give the sandbox that very
    address. The first of OWN_ADDRESS_SUBNETS clear of the host's routes and of every allowed destination
    (subnet_destinations); where none is, WARN (warner) says so and how to choose one. Nothing (this computer's
    addresses not even read) where the network is not pasta's default or is chosen already: --subnet/--subnet6, the
    defaults, the policy, --network, --offline, bwrap, --vpn, a remote engine, podman machine. {key: subnet} of what it
    chose."""
    if getattr(a, "backend", None) != "podman" or getattr(a, "offline", False) or getattr(a, "network", None) or \
            getattr(a, "vpn", None) or not (getattr(a, "allow_tcp", None) or addresses or single_address_nets(a)) or \
            not local_engine(a) or on_machine(a) or (getattr(a, "subnet", None) and getattr(a, "subnet6", None)):
        return {}
    named = [(f"--allow-tcp {f'[{addr}]' if ':' in addr else addr}:{port}", ipaddress.ip_address(addr))
             for addr, port in tcp_targets(a)]
    named += [(f"--allow-net {value}", net.network_address) for value, net in single_address_nets(a)]
    named += [(f"{addr} (an allowed host's address)", ipaddress.ip_address(addr)) for addr in addresses]
    if not named:
        return {}
    chosen, say, taken = {}, warner(warn), None
    for address in (host_addresses() if own is None else own):
        ip = ipaddress.ip_address(address)
        key = "subnet" if ip.version == 4 else "subnet6"
        label = next((label for label, named_ip in named if named_ip == ip), None)
        if label is None or getattr(a, key, None) or key in chosen:
            continue
        if taken is None:
            taken = [net for _, net in subnet_destinations(a, addresses)] + host_routes()
        fits = next((value for value in OWN_ADDRESS_SUBNETS[ip.version]
                     if not any(net.version == ip.version and net.overlaps(ipaddress.ip_network(value))
                                for net in taken)), None)
        if fits is None:
            say(f"{label} is {address}, this computer's own address, which Podman's network (pasta) gives the sandbox "
                f"too: a connection to it stays inside the sandbox and is refused there. No network of sandbox-ai's "
                f"own is clear of what the run allows: choose one with --{key}")
            continue
        setattr(a, key, fits)
        a.subnet_origin[key] = (f"sandbox-ai's choice: {label} is this computer's own address, which pasta would give "
                                "the sandbox too - it would never reach this computer there")
        chosen[key] = fits
    return chosen


def load_user_defaults(a):
    """Your own defaults ({} without the file): {"version": 1, "subnet": CIDR, "subnet6": CIDR}. Options and
    the project file win over them; the administrator's policy binds them like options."""
    path = defaults_file()
    # The agent must not be able to choose the network of its next start.
    check_host_source(a, path, "The defaults file (XDG_CONFIG_HOME)")
    try:
        data = read_config_bytes(path, 1 << 16)
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise ValueError(f"{path}: {exc.strerror}") from None
    try:
        document = json.loads(data.decode())
    except (ValueError, RecursionError):
        raise ValueError(f"{path}: invalid JSON") from None
    if not isinstance(document, dict) or document.get("version") != 1 or set(document) - DEFAULTS_KEYS:
        raise ValueError(f"{path}: expected version 1 with keys {sorted(DEFAULTS_KEYS)}")
    for key, version in (("subnet", 4), ("subnet6", 6)):
        if key in document:
            parse_subnet(document[key], version, f"{path}: {key}")
    if "mode" in document:
        MODES.check_name(document["mode"], f"{path}: mode")
    if "canaries" in document and not (document["canaries"] is False or isinstance(document["canaries"], list)):
        raise ValueError(f"{path}: canaries is false or a list of categories (credentials, home, workspace)")
    if "canaries" in document:
        load_canary_module().parse_categories(document["canaries"], f"{path}: canaries")
    if document.get("telemetry") == TELEMETRY_RETIRED:  # an old file's: ignored (telemetry is always off)
        note_telemetry_retired()
        document.pop("telemetry")
    if "telemetry" in document and document["telemetry"] not in TELEMETRY_LEVELS:
        raise ValueError(f"{path}: telemetry is one of {', '.join(TELEMETRY_LEVELS)}")
    if "name_style" in document and document["name_style"] not in NAME_STYLES:
        raise ValueError(f"{path}: name_style is one of {', '.join(NAME_STYLES)}")
    if "desktop_notifications" in document and document["desktop_notifications"] not in DESKTOP_NOTIFICATIONS:
        raise ValueError(f"{path}: desktop_notifications is one of {', '.join(DESKTOP_NOTIFICATIONS)}")
    if "preset_dirs" in document:
        # Extra preset directories (presets.py): their shape here; where they lie when one is used (presets.py and
        # check_host_sources: never where an agent writes).
        load_presets_module().check_dirs(document["preset_dirs"], f"{path}: preset_dirs")
    if "loop_guard" in document:  # the loop guard's layers for --llm starts (llm.py: LOOP_DEFAULTS)
        load_llm_module().check_loop(document["loop_guard"], str(path))
    if "llm_traffic" in document and document["llm_traffic"] not in RUNTIME.LLM_TRAFFIC_MODES:
        raise ValueError(f"{path}: llm_traffic is one of {', '.join(RUNTIME.LLM_TRAFFIC_MODES)}")
    if "llm_traffic_limit" in document:
        check_traffic_limit(document["llm_traffic_limit"], f"{path}: llm_traffic_limit")
    if "fix_questions" in document and document["fix_questions"] not in FIXES.QUESTIONS:
        raise ValueError(f"{path}: fix_questions is one of {', '.join(FIXES.QUESTIONS)} (what a start lacks: one "
                         "question for everything, or one per fix)")
    if "privacy_writes" in document and document["privacy_writes"] not in PRIVACY_WRITES:
        raise ValueError(f"{path}: privacy_writes is one of {', '.join(PRIVACY_WRITES)} (which writes the privacy "
                         "check's warnings are asked about: every one, or only those to publishing endpoints)")
    if "address_by_name" in document and document["address_by_name"] not in ADDRESS_BY_NAME:
        raise ValueError(f"{path}: address_by_name is one of {', '.join(ADDRESS_BY_NAME)} (a connection to an address "
                         "nobody released, for a released name: follows the name, passes once the name is proven, "
                         "or is asked about)")
    if "mcp_egress_default" in document and document["mcp_egress_default"] not in MCP_EGRESS_DEFAULTS:
        raise ValueError(f"{path}: mcp_egress_default is one of {', '.join(MCP_EGRESS_DEFAULTS)} (where an egress-all "
                         "MCP server may go: what its session's agent may reach, or the whole internet)")
    if "mcp_tls_check" in document and not isinstance(document["mcp_tls_check"], bool):
        raise ValueError(f"{path}: mcp_tls_check is true or false (true: an egress-all MCP server's TLS connections "
                         "must name a host its session allows; false, the default)")
    if "dns_lists" in document and not (document["dns_lists"] is False or (
            isinstance(document["dns_lists"], list) and all(isinstance(v, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", v)
                                                           for v in document["dns_lists"]))):
        raise ValueError(f"{path}: dns_lists is false (no DNS blocklist in a start without --dns-lists) or a list of "
                         "list ids (sandbox-ai dns-lists catalog); without it the lists you ticked are used")
    if "keep_at_stop" in document and document["keep_at_stop"] not in KEEP_AT_STOP:
        raise ValueError(f"{path}: keep_at_stop is one of {', '.join(KEEP_AT_STOP)} (when a sandbox ends: ask what to "
                         "save into its project file, save it unasked, or neither)")
    if "again_at_resume" in document and document["again_at_resume"] not in AGAIN_AT_RESUME:
        raise ValueError(f"{path}: again_at_resume is one of {', '.join(AGAIN_AT_RESUME)} (at a resume: ask whether "
                         "to release again what the last run released for the run, release it unasked, or neither)")
    if "packages_sync" in document and document["packages_sync"] not in PACKAGES_SYNC:
        raise ValueError(f"{path}: packages_sync is one of {', '.join(PACKAGES_SYNC)} (the copy of the known "
                         "malicious packages: built at the installation and refreshed once a day by the update "
                         "timer, or left alone)")
    if "images_refresh" in document and document["images_refresh"] not in IMAGES_REFRESH:
        raise ValueError(f"{path}: images_refresh is one of {', '.join(IMAGES_REFRESH)} (the images in use rebuilt "
                         "by the update timer when a rebuild is advised, or left alone)")
    if "file_reads" in document and document["file_reads"] not in RUNTIME.FILE_READS:
        raise ValueError(f"{path}: file_reads is one of {', '.join(RUNTIME.FILE_READS)} (how the file log of --log-dir "
                         "keeps reads: summed per folder, each file, none)")
    if "log_days" in document:
        check_log_days(document["log_days"], f"{path}: log_days")
    storage_keys = sorted(key for key in document if isinstance(key, str) and key.startswith("storage_"))
    if storage_keys:  # (storage.py: the storage check's settings and its rules, each off unless set)
        spec = importlib.util.spec_from_file_location("sandbox_storage_defaults", HERE / "storage.py")
        storage_settings = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(storage_settings)
        for key in storage_keys:
            why = storage_settings.check_value(key, document[key])
            if why:
                raise ValueError(f"{path}: {why}")
    if "budget" in document:
        try:
            budget_usd(document["budget"], f"{path}: budget")
        except argparse.ArgumentTypeError as exc:
            raise ValueError(str(exc)) from None
    if "login" in document and login_setting_problem(document["login"]):
        raise ValueError(f"{path}: {login_setting_problem(document['login'])}")
    if "ask_timeout" in document and (isinstance(document["ask_timeout"], bool) or not isinstance(
            document["ask_timeout"], int) or not ASK_TIMEOUT_RANGE[0] <= document["ask_timeout"] <= ASK_TIMEOUT_RANGE[1]):
        raise ValueError(f"{path}: ask_timeout is a number of seconds, {ASK_TIMEOUT_RANGE[0]}-{ASK_TIMEOUT_RANGE[1]} "
                         "(how long a request waits for the answer to its question)")
    if "privacy_rules" in document:  # your own rules' folder (privacy_rules_dir): a path of the host
        value = document["privacy_rules"]
        if not isinstance(value, str) or not value.strip() or "\0" in value or \
                not Path(value).expanduser().is_absolute():
            raise ValueError(f"{path}: privacy_rules is the absolute path of the folder with your own privacy rules "
                             "(global.rules.toml, PROJECT.rules.toml)")
    if "package_min_age_days" in document:  # the package guard's minimum release age (0: no age check)
        low, high = RUNTIME.PACKAGE_AGE_RANGE
        if isinstance(document["package_min_age_days"], bool) or not isinstance(document["package_min_age_days"], int) \
                or not low <= document["package_min_age_days"] <= high:
            raise ValueError(f"{path}: package_min_age_days is a number of days, {low}-{high} (the package guard asks "
                             "before a download of a version younger than that; 0: no age check)")
    if "pentest_profile" in document:  # the pentest profile of every start (--pentest-profile), by name
        if not isinstance(document["pentest_profile"], str) or not RUNTIME.PROFILE_NAME.fullmatch(document["pentest_profile"]):
            raise ValueError(f"{path}: pentest_profile is the name of a pentest profile (sandbox-ai approvals profiles list); "
                             "every start without --pentest-profile applies it")
    if "instructions" in document:  # the instructions of every start (--instructions): a library name, or a file
        if not isinstance(document["instructions"], str) or not document["instructions"].strip() \
                or len(document["instructions"]) > 4096:
            raise ValueError(f"{path}: instructions is the name of a prompt of your library (sandbox-ai prompts list) or "
                             "an absolute path to a .md file; every start without --instructions applies it")
        if load_prompts_module().looks_like_file(document["instructions"]) and not os.path.isabs(
                os.path.expanduser(document["instructions"])):
            raise ValueError(f"{path}: instructions as a file is an absolute path (or ~/...), not "
                             f"{document['instructions'][:80]!r}")
    if "upstream_ca" in document:  # the CA files of servers with a private CA (--upstream-ca HOST=FILE)
        found = document["upstream_ca"]
        if not isinstance(found, dict) or len(found) > RUNTIME.UPSTREAM_CA_ITEMS or any(
                not isinstance(path, str) or not os.path.isabs(os.path.expanduser(path)) for path in found.values()):
            raise ValueError(f"{path}: upstream_ca is an object {{HOST: FILE}} - HOST a name or *.DOMAIN, FILE the absolute "
                             "path of the PEM file of the CA that signed its certificate (every start verifies it against "
                             "that CA as well as the system's)")
        for host in found:
            try:
                RUNTIME.tls_host(host, "upstream_ca")
            except ValueError as exc:
                raise ValueError(f"{path}: {exc}") from None
    if "package_registries" in document:  # mirrors and registries of your own, for the package guard
        try:
            if not isinstance(document["package_registries"], dict):
                raise ValueError("an object {\"HOST[/PREFIX]\": ECOSYSTEM}")
            RUNTIME.package_registries(document["package_registries"])
        except ValueError as exc:
            raise ValueError(f"{path}: package_registries: {exc} (the base of every start's --package-registry)") \
                from None
    if "decide" in document:  # one decision per kind of question (--decide)
        try:
            RUNTIME.decide_settings(document["decide"])
        except ValueError as exc:
            raise ValueError(f"{path}: {exc} (the base of every start's --decide)") from None
    if "monitor_interval" in document:  # the system monitor's seconds between two samples (monitor.py; 0: off)
        value = document["monitor_interval"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not (
                value == 0 or load_monitor_module().INTERVAL_RANGE[0] <= value <= load_monitor_module().INTERVAL_RANGE[1]):
            raise ValueError(f"{path}: monitor_interval is the seconds between two samples of the system monitor, 1 to "
                             "3600 (default 10), or 0: no recording")
    for key in UPDATE_KEYS:  # the update mode (updates.py)
        if key in document:
            load_updates_module().check_setting(key, document[key], str(path))
    for key in OUTDATED_KEYS:  # the update modes of what runs (outdated.py)
        if key in document and document[key] not in OUTDATED_MODES:
            raise ValueError(f"{path}: {key} is one of {', '.join(OUTDATED_MODES)} (off: nothing by itself; notify, the "
                             "default: a notice; ask: also the question; auto: taken in the update window when "
                             "nothing uses it, never in the modes high and paranoid)")
    for key in CHECKPOINT_KEYS:  # the workspace checkpoints (checkpoints.py)
        if key in document:
            load_checkpoints_module().check_setting(key, document[key], str(path))
    if "connection_bodies" in document and document["connection_bodies"] not in RUNTIME.CONNECTION_BODIES:
        raise ValueError(f"{path}: connection_bodies is one of {', '.join(RUNTIME.CONNECTION_BODIES)} (all, the "
                         "default: a binary answer is logged up to response_body_limit, as the text ones are, images, "
                         "video and audio apart: response_media; text: only by its size, digest and first bytes)")
    low, high = RUNTIME.RESPONSE_LIMIT_RANGE
    if "response_body_limit" in document and (not isinstance(document["response_body_limit"], int)
                                              or isinstance(document["response_body_limit"], bool)
                                              or not low <= document["response_body_limit"] <= high):
        raise ValueError(f"{path}: response_body_limit is a number of KiB, {low} to {high} (the answer body the "
                         f"connection log keeps of each request; without it {RUNTIME.RESPONSE_LIMIT >> 10})")
    low, high = RUNTIME.CAPTURE_LIMIT_RANGE
    if "tcp_capture_limit" in document and (not isinstance(document["tcp_capture_limit"], int)
                                            or isinstance(document["tcp_capture_limit"], bool)
                                            or not low <= document["tcp_capture_limit"] <= high):
        raise ValueError(f"{path}: tcp_capture_limit is a number of KiB, {low} to {high} (what the proxy keeps of each "
                         f"direction of a connection that is no HTTP: databases, mail, raw TCP; 0: nothing; without it "
                         f"{RUNTIME.CAPTURE_LIMIT >> 10})")
    if "pcap_limit" in document and (type(document["pcap_limit"]) is not int
                                     or not 1 <= document["pcap_limit"] <= 1 << 20):
        raise ValueError(f"{path}: pcap_limit is a number of MiB, 1 to {1 << 20} (what a pcap service keeps of one "
                         "run's packets, in 10 files; without it 100)")
    for key in ("response_media", "tls_debug"):
        if key in document and not isinstance(document[key], bool):
            raise ValueError(f"{path}: {key} is true or false ("
                             + ("true: images, video and audio answers are stored in the connection log too; false, the "
                                "default: only their type, size and SHA-256" if key == "response_media" else
                                "true: the connection log's records carry the TLS proxy's debug record - TLS details, "
                                "decisions, timings, its own answers; false, the default: none") + "; applies from the "
                             "next start)")
    if "mcp_auto_update" in document and not isinstance(document["mcp_auto_update"], bool):
        raise ValueError(f"{path}: mcp_auto_update is true or false (false: a start does not update an MCP server to "
                         "the image its signed catalog pins; sandbox-ai mcp update does it when you ask)")
    if "prune_caches" in document and not isinstance(document["prune_caches"], bool):
        raise ValueError(f"{path}: prune_caches is true or false (false: the download caches of a kept HOME - pip, uv, "
                         "npm, Playwright's browsers ... - are not dropped at the end of a start, by gc and its daily "
                         "pass)")
    if "agent_intro" in document and not isinstance(document["agent_intro"], bool):
        # (intro.py: /sandbox/session/INTRO.md and the line that names it in the agent's instructions)
        raise ValueError(f"{path}: agent_intro is true or false (false: a start tells its agent nothing about what its "
                         "sandbox has - no INTRO.md, no line in its instructions; --intro turns it on for one start)")
    if "redact_activity" in document and not isinstance(document["redact_activity"], bool):
        # (runtime.record_text: the records of the connection log, the LLM traffic log, the MCP calls, the processes, the
        # Activity timeline)
        raise ValueError(f"{path}: redact_activity is true or false (true: the records are redacted - token shapes, "
                         "values under key names like api_key, login headers; false, the default: they keep what the "
                         "agent sent and received; what the proxy adds and the secrets of the start are masked "
                         "either way; applies from the next start)")
    if "usage_limits" in document:  # (limits.py: the limits an account or key has left)
        load_limits_module().check_setting(document["usage_limits"], f"{path}: usage_limits")
    if "hide_secrets" in document and not isinstance(document["hide_secrets"], bool):
        # (session_inspect.py: true leaves logins and keys out of the file views; false or none: listed and marked)
        raise ValueError(f"{path}: hide_secrets is true or false (true: files that look like logins or keys are left "
                         "out of the file views - sandbox-ai session files and memory, the app's and the web's)")
    if "safeguard_mute" in document:  # kinds of safeguard warnings never announced (still recorded)
        load_safeguards_module().check_mute(document["safeguard_mute"], f"{path}: safeguard_mute")
    days = document.get("keep_days", 1)
    if not isinstance(days, int) or isinstance(days, bool) or not 0 <= days <= 36500:
        raise ValueError(f"{path}: keep_days is a number of days (1 or more): kept starts unused for longer expire; "
                         "0: they never expire (without it: 90 days, applied by sandbox-ai gc and its daily pass)")
    return document


def apply_subnet_defaults(a, values, origin):
    """Fill --subnet/--subnet6 from VALUES (your defaults file, the policy) where no option chose them and the
    run has a default network to give them to: not --offline, not --network, IPv6 only with Podman."""
    if a.offline or a.network:
        return
    for key in ("subnet", "subnet6"):
        if getattr(a, key) is None and values.get(key) and (key == "subnet" or a.backend == "podman"):
            setattr(a, key, values[key])
            a.subnet_origin[key] = origin


def subnet_label(a, key):
    origin = getattr(a, "subnet_origin", {}).get(key)
    return f"--{key} {getattr(a, key)}" + (f" (from {origin})" if origin else "")


def subnet_destinations(a, addresses=()):
    """(label, network) of every destination the run allows by address, ADDRESSES (resolved hosts) included."""
    found = [(f"--allow {v}", ipaddress.ip_network(v, strict=False)) for v in a.allow]
    found += [(f"--allow-tcp {addr}:{port}", ipaddress.ip_network(addr)) for addr, port in tcp_targets(a)]
    found += [(f"the nameserver {ns}", ipaddress.ip_network(ns)) for ns in nameservers(a)]
    found += [(f"{net} (an allowed host's network)", ipaddress.ip_network(net))
              for net in host_networks(allowed_hosts(a))]
    found += [(f"{addr} (an allowed host's address)", ipaddress.ip_network(addr)) for addr in addresses]
    return found


def check_subnets(a, addresses=()):
    """A chosen --subnet/--subnet6 fits this run's default network and stays clear of the host's routes and of
    every destination the run allows: an allowed address inside the sandbox's own network would never be reached
    (it is the sandbox's own link, gateway or DNS forwarder), and widening there must not reach those instead.
    The one exception is --nameserver at .3, the backend's DNS forwarder to the host's resolvers."""
    chosen = {key: getattr(a, key, None) for key in ("subnet", "subnet6") if getattr(a, key, None)}
    if not chosen:
        return
    if a.network:
        raise conflict_ways(a, "--subnet/--subnet6 set the default network; with --network the Podman network "
                               "decides (use --ip/--ip6)", ["--network", *(f"--{key}" for key in chosen)],
                            lacking="--subnet/--subnet6 beside --network")
    if "subnet6" in chosen and a.backend == "bwrap":
        raise backend_ways(a, f"{subnet_label(a, 'subnet6')}: slirp4netns (bwrap) has no IPv6 option and always uses "
                              f"{SLIRP_SUBNETS[1]}; use the Podman backend", "--subnet6")
    routes = host_routes() if local_engine(a) else []  # a remote Podman's (or podman machine's) are not visible here
    destinations = subnet_destinations(a, addresses)
    for key, value in chosen.items():
        net = parse_subnet(value, 4 if key == "subnet" else 6, subnet_label(a, key))
        for route in routes:
            if route.version == net.version and route.overlaps(net):
                raise ValueError(f"{subnet_label(a, key)} overlaps {route}, a network this host routes to; the "
                                 "sandbox could no longer reach it. Choose another range")
        forwarder = ipaddress.ip_network(subnet_hosts(net)["dns"])
        for label, dest in destinations:
            if dest.version != net.version or not dest.overlaps(net):
                continue
            if label.startswith("the nameserver") and dest == forwarder:
                continue
            raise ValueError(f"{label} lies inside the sandbox's own network, {subnet_label(a, key)}: it would "
                             "reach the sandbox's link, gateway or DNS forwarder, not that destination. Choose "
                             "another range")


def in_subnet(a, address):
    """ADDRESS lies inside a chosen --subnet/--subnet6 (an invalid one is reported by check_subnets)."""
    try:
        address = ipaddress.ip_address(address)
        return any(address in ipaddress.ip_network(v) for v in (a.subnet, a.subnet6) if v)
    except ValueError:
        return False


def sandbox_network(a):
    """The sandbox's own addresses on its default network (the plan, the start's log); None without one."""
    if a.offline or a.network:
        return None
    result = {}
    for key, version in (("subnet", 4), ("subnet6", 6)):
        value = getattr(a, key, None)
        origin = getattr(a, "subnet_origin", {}).get(key) or ("--" + key if value else None)
        if value is None and a.backend == "bwrap":
            value, origin = SLIRP_SUBNETS[version == 6], "slirp4netns"
        if value is None:
            result[f"ipv{version}"] = {"subnet": None, "from": "the host's addresses (pasta)"}
            continue
        hosts = subnet_hosts(ipaddress.ip_network(value))
        if version == 6 and a.backend == "bwrap":
            hosts["address"] = None  # slirp4netns: from its router advertisements
        if version == 6 and a.backend == "podman":
            hosts["dns"] = None  # pasta forwards DNS for IPv4 only (--dns-forward at .3)
        result[f"ipv{version}"] = {"subnet": value, **hosts, "from": origin}
    return result


def read_private_file(path, option, limit):
    """Content of a private file: regular, not a symlink, owned by the user, mode 0600 or stricter.
    At most LIMIT + 1 bytes are read, so a longer file shows as longer than LIMIT.
    The content is never part of an error message."""
    path = Path(path).expanduser()
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        reason = "it is a symlink" if exc.errno == 40 else exc.strerror
        raise ValueError(f"{option}: cannot read {path}: {reason}") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"{option}: {path} is not a regular file")
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError(f"{option}: {path} must belong to you and be private: chmod 600 {shlex.quote(str(path))}")
        if info.st_nlink > 1:
            # Another name for the same file could lie in a tree the agent can write.
            raise ValueError(f"{option}: {path} has other hard links; use a file of its own")
        data = b""
        while len(data) <= limit:
            chunk = os.read(fd, limit + 1 - len(data))
            if not chunk:
                break
            data += chunk
    finally:
        os.close(fd)
    return data


def read_token_file(path, pattern, option):
    """A token from a private file (see read_private_file); the token is never part of an error message. A token
    file of the wizard's moved into sandbox-ai secrets (since 0.1.98) names its secret: read from there (locked: the
    message says how to unlock). A plain one in the wizard's folder moves there now when that needs nobody to type
    anything; a plain file of the user's own is read as it is, with a warning."""
    path = Path(path).expanduser()
    data = read_private_file(path, option, 4096)
    store = load_secret_store_module()
    if len(data) <= 4096 and store.token_reference(data):
        token = store.read_moved_token(path, data, option)
    else:
        try:
            token = data.decode("ascii").strip()
        except UnicodeDecodeError:
            token = ""
    if len(data) > 4096 or not re.fullmatch(pattern, token):
        raise ValueError(f"{option}: {path} does not hold a token (one line of letters, digits and _.~+/=-)")
    if not store.token_reference(data) and not store.move_token_on_use(path, option):
        store.warn_plain_token(path, option)
    return token


# Tokens of Gitea, Forgejo, GitLab, GitHub and others: one line of characters that
# cannot add fields to git's credential protocol.
GIT_TOKEN = r"[A-Za-z0-9_.~+/=-]{8,512}"
GIT_TOKEN_USER = r"[A-Za-z0-9_.-]{1,64}"
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "[::1]"}


def git_token_values(a):
    """[(kind, URL=REF)] of --git-token-env (kind "env"), --git-token-file ("file") and --git-token-secret
    ("secret")."""
    return ([("env", value) for value in a.git_token_env] + [("file", value) for value in a.git_token_file]
            + [("secret", value) for value in getattr(a, "git_token_secret", [])])


def git_token_credential(value, kind="env"):
    """Parse URL=NAME (--git-token-env) or URL=FILE (--git-token-file); the token is read by git_tokens()."""
    option = f"--git-token-{kind}"
    # The URL cannot contain "=", so the first one separates it from the name or path.
    url, sep, ref = value.partition("=")
    if kind == "env" and (not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ref)):
        raise ValueError(f"{option} expects URL=NAME, a variable NAME without a value: {value!r}")
    if kind == "file" and (not sep or not ref or any(ord(c) < 32 for c in ref)):
        raise ValueError(f"{option} expects URL=FILE: {value!r}")
    if kind == "secret" and (not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", ref)):
        raise ValueError(f"{option} expects URL=SECRET, the name of a secret (sandbox-ai secrets list): {value!r}")
    credential = git_server(url, option)
    if credential["user"] is not None and not re.fullmatch(GIT_TOKEN_USER, credential["user"]):
        raise ValueError(f"{option}: user may contain only letters, digits, '.', '_' and '-': {url!r}")
    return {**credential, "user": credential["user"] or "x-access-token", kind: ref}


def token_proxy_target(value, kind="env"):
    """The credential of a --git-token-KIND URL=REF whose token --token-proxy adds on the wire; ValueError when it
    cannot: plain http to anything but this host's loopback (the app's Board asks this same rule)."""
    credential = git_token_credential(value, kind)
    if not credential["url"].startswith("https://") and not credential["loopback"]:
        raise ValueError(f"--token-proxy: {credential['url']} is plain http; the proxy adds tokens only to "
                         "HTTPS servers whose certificate it checked, or to a server on this host's loopback")
    return credential


def git_server(url, option):
    """{url, user (None without one), host, port, loopback} of http(s)://[USER@]HOST[:PORT]; plain http
    only on loopback. "url" is the origin git matches credential.<url> against."""
    match = re.fullmatch(r"(https?)://(?:([^@/]*)@)?([A-Za-z0-9.-]+|\[::1\])(?::([0-9]{1,5}))?/?", url)
    if not match:
        raise ValueError(f"{option} expects http(s)://[USER@]HOST[:PORT], without a path: {url!r}")
    scheme, user, host, port = match[1], match[2], match[3].lower(), match[4]
    if user is not None and ":" in user:
        # A password in the URL would sit in the command line, a project file or the list: the token comes from
        # its own place (a variable, a file, sandbox-ai secrets) instead.
        raise ValueError(f"{option}: no password in the URL; the token comes from its variable, file or secret: "
                         f"{scheme}://{user.split(':', 1)[0]}:***@{host}")
    if not port or not 1 <= int(port) <= 65535:
        if port:
            raise ValueError(f"{option}: port out of range: {url!r}")
        port = 443 if scheme == "https" else 80
    port, loopback = int(port), host in LOOPBACK_HOSTS
    if host != "[::1]" and (len(host) > 253 or any(
            not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part) for part in host.split("."))):
        raise ValueError(f"{option}: invalid host name: {url!r}")
    if scheme == "http" and not loopback:
        raise ValueError(f"{option}: plain http would send the token unencrypted; use https: {url!r}")
    # Git matches credential.<url> against the remote without user; default ports are normalized away.
    origin = f"{scheme}://{host}" + ("" if port == {"http": 80, "https": 443}[scheme] else f":{port}")
    return {"url": origin, "user": user, "host": host, "port": port, "loopback": loopback}


def loopback_reachable(a):
    """Whether the sandbox reaches the host's loopback (pasta's host forwards, --allow-host-port)."""
    return a.backend == "podman" and not a.network and not a.offline


GIT_CREDENTIALS_LIMIT = 1 << 16
# One line of git-credential-store: user and password are percent-encoded, so neither holds ":", "@" or "/".
# As git parses it, user and password end at the first ":" and "@"; anything from "/", "?" or "#"
# on is the path (credential.useHttpPath), which git ignores here.
GIT_CREDENTIALS_LINE = RUNTIME.LazyRegex(r"(https?)://([^:@/?#]*):([^@/?#]*)@([^@/?#]+)(?:[/?#].*)?")


def git_credentials_line(line):
    """(server, user, password) of one line of a git-credential-store file; ValueError names no secret."""
    match = GIT_CREDENTIALS_LINE.fullmatch(line)
    if not match:
        raise ValueError("not a login (https://USER:PASSWORD@HOST[:PORT])")
    try:
        user, password = (urllib.parse.unquote(part, errors="strict") for part in (match[2], match[3]))
    except UnicodeDecodeError:
        raise ValueError("user or password is not UTF-8") from None
    if not user or not password:
        raise ValueError("user or password is empty")
    if len(user) > 256 or len(password) > 4096:
        raise ValueError("user or password is too long")
    # A line break would add fields to git's credential protocol.
    if any(ord(c) < 32 or ord(c) == 127 for c in user + password):
        raise ValueError("user or password contains control characters")
    # Only scheme, host and port reach error messages, never the login.
    try:
        host = urllib.parse.unquote(match[4])  # git's store writes HOST:PORT as HOST%3aPORT, [::1] as %5b%3a%3a1%5d
        if any(c in host for c in "@/?#"):
            raise ValueError("invalid host name")
        server = git_server(f"{match[1]}://{host}", "--git-credentials")
    except ValueError as exc:
        raise ValueError(str(exc).removeprefix("--git-credentials: ").replace(", without a path", "")
                         .replace("the token", "the login")) from None
    return server, user, password


def git_credentials_file(a):
    """([(credential, password)], notes) from --git-credentials, a file in git-credential-store's format:
    one https://USER:PASSWORD@HOST[:PORT][/PATH] per line, user and password percent-encoded.
    As in git, the first line for a server wins and a path does not narrow it; a --git-token-* option
    for the same server wins over the file. Lines the sandbox cannot use are skipped with a note that
    names the line, never its content. The file is read once per parsed argument set."""
    if not a.git_credentials:
        return [], []
    cached = getattr(a, "_git_credentials", None)
    if cached is not None and cached[0] == (a.backend, a.network, a.offline):
        return cached[1]
    option, path = "--git-credentials", Path(os.path.normpath(Path(a.git_credentials).expanduser().absolute()))
    data = read_private_file(path, option, GIT_CREDENTIALS_LIMIT)
    if len(data) > GIT_CREDENTIALS_LIMIT:
        raise ValueError(f"{option}: {path} is larger than {GIT_CREDENTIALS_LIMIT // 1024} KiB")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{option}: {path} is not UTF-8 text") from None
    tokens = set()
    for kind, value in git_token_values(a):
        try:
            tokens.add(git_token_credential(value, kind)["url"])
        except ValueError:
            pass  # reported by git_tokens()
    entries, notes, seen = [], [], set()
    for number, line in enumerate(text.split("\n"), 1):
        line = line.strip()
        if not line:
            continue
        where = f"{path} line {number}"
        try:
            server, user, password = git_credentials_line(line)
        except ValueError as exc:
            notes.append(f"{where} skipped: {exc}")
            continue
        url = server["url"]
        if url in tokens:
            notes.append(f"{where} skipped: {url} has a --git-token-* option")
        elif url in seen:
            notes.append(f"{where} skipped: an earlier line holds the login for {url}")
        elif server["loopback"] and not loopback_reachable(a):
            notes.append(f"{where} skipped: {url} is on the host's loopback, which only the Podman backend "
                         "with its default network reaches")
        else:
            seen.add(url)
            entries.append(({**server, "user": user, "credentials": str(path), "line": number}, password))
            if not server["loopback"] and server["port"] != 443:
                # The host is allowed by name on HTTPS's port only.
                notes.append(f"{where}: {url} uses port {server['port']}, which the sandbox reaches only "
                             f"with --allow-tcp IP:{server['port']}")
    if not entries:
        raise ValueError(f"{option}: {path} holds no login the sandbox can use"
                         + "".join(f"\n  {printable(note)}" for note in notes))
    a._git_credentials = ((a.backend, a.network, a.offline), (entries, notes))
    return entries, notes


def git_tokens(a):
    """[(credential, token)] for --git-token-env, --git-token-file and --git-credentials;
    tokens are never printed."""
    result, seen = [], {}
    for kind, value in git_token_values(a):
        credential = git_token_credential(value, kind)
        key = (credential["user"], kind, credential[kind])
        if credential["url"] in seen:
            # The same entry from the command line and the project file is fine; two tokens are not.
            if seen[credential["url"]] == key:
                continue
            raise ValueError(f"--git-token-{kind}: {credential['url']} given twice with different values")
        seen[credential["url"]] = key
        if credential["loopback"] and (a.backend != "podman" or a.network or a.offline):
            raise ValueError(f"--git-token-{kind}: {credential['url']} is on the host's loopback, which only the "
                             "Podman backend with its default network reaches (--allow-host-port)")
        result.append((credential, git_token_value(credential, kind)))
    return result + git_credentials_file(a)[0]


def token_problem(token):
    """Why TOKEN (a Git token as kept: already stripped of the blanks and line ends around it) is no access token, or
    None when it looks like one: never the value itself, only what is wrong with it (said where a secret, a file or a
    variable holds something else: a USER:TOKEN pair, a second line, a space inside, too short or too long)."""
    if re.fullmatch(GIT_TOKEN, token):
        return None
    scheme = re.match(r"[A-Za-z][A-Za-z0-9+.-]*://", token)
    if scheme:  # (a whole clone or credential URL kept as the token: git's credential store keeps logins so)
        login, at, _ = token[scheme.end():].partition("@")
        if at and "/" not in login:
            return ("it is a URL with the login in it (SCHEME://USER:TOKEN@HOST) - keep only the TOKEN part in the "
                    "secret, the user goes into the login (--user)")
        return "it is a URL, not a token"
    user, colon, rest = token.partition(":")
    if colon and re.fullmatch(GIT_TOKEN_USER, user) and re.fullmatch(GIT_TOKEN, rest):
        return "it holds USER:TOKEN - keep only the token, the user goes into the URL or --user"
    if any(c in token for c in "\r\n"):
        return "it holds more than one line"
    if any(c.isspace() for c in token):
        return "it holds a space"
    if len(token) < 8:
        return f"it is {len(token)} characters long, a token has at least 8"
    if len(token) > 512:
        return f"it is {len(token)} characters long, a token has at most 512"
    return "it holds a character an access token never has (one line of letters, digits and _.~+/=-)"


def git_token_value(credential, kind):
    """The token of CREDENTIAL (git_token_credential) of --git-token-KIND: from the file, the secret store or
    the host variable it names; checked to look like a token. Never printed."""
    if kind == "file":
        return read_token_file(credential["file"], GIT_TOKEN, "--git-token-file")
    if kind == "secret":
        token = load_secret_store_module().get(credential["secret"])
        if token is None:
            raise ValueError(f"--git-token-secret: no secret {credential['secret']}; keep one with: "
                             f"sandbox-ai secrets set {credential['secret']}")
        token = token.strip()  # (a line end or blanks around it, kept by `secrets set` from a pipe: never the token's)
        if not re.fullmatch(GIT_TOKEN, token):
            user, colon, rest = token.partition(":")
            if colon and re.fullmatch(GIT_TOKEN_USER, user) and re.fullmatch(GIT_TOKEN, rest):
                # USER:TOKEN kept as one secret: the user goes into the URL, the secret holds the token alone.
                raise ValueError(f"the secret {credential['secret']} holds USER:TOKEN; keep only the token in it "
                                 f"(sandbox-ai secrets set {credential['secret']}) and name the user in the URL: "
                                 f"{credential['url'].replace('://', '://' + user + '@', 1)}={credential['secret']}")
            raise ValueError(f"the secret {credential['secret']} does not look like an access token: "
                             f"{token_problem(token)} (enter it again: sandbox-ai secrets set {credential['secret']}; "
                             "a token is one line of letters, digits and _.~+/=-, 8 to 512 characters)")
        return token
    name = credential["env"]
    if name not in os.environ:
        raise ValueError(f"Host variable is not set: {name}")
    token = os.environ[name].strip()  # (as a secret and a file are read: blanks or a line end around it are not its)
    if not re.fullmatch(GIT_TOKEN, token):
        raise ValueError(f"{name} does not look like an access token: {token_problem(token)} "
                         "(one line of letters, digits and _.~+/=-)")
    return token


# Git logins added during the run (`sandbox-ai git-logins give`, `net allow --git-token-*`) go to the run's connection
# proxy (control op "git-logins": no token in the sandbox). Only where the proxy cannot log in - no proxy, a server
# it does not inspect - and only when the human says so (--in-sandbox), the host writes one into the run's session
# directory, which the sandbox sees read-only (the agent can read it) and which is removed when the run ends; this
# helper, configured at every start, reads them when Git asks.
RUNTIME_GIT_TOKENS = "git-tokens.json"
RUNTIME_GIT_HELPER = "!python3 -I /sandbox/agent_helpers.py --internal-git-credential"


_git_logins_module = None


class RunningLauncher:
    """This launcher as its submodules see it: each name looked up here when it is used (what a caller replaced
    included). Handing it over spares them loading agent_sandbox.py a second time (about 30 ms per start)."""

    def __getattr__(self, name):
        try:
            return globals()[name]
        except KeyError:
            raise AttributeError(name) from None


def load_git_logins_module():
    global _git_logins_module
    if _git_logins_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_git_logins", HERE / "git_logins.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _git_logins_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                loaded._launcher = RunningLauncher()
                _git_logins_module = loaded
    return _git_logins_module


def registry_git_tokens(a):
    """([(credential, token)], notes) of sandbox-ai git-logins for this run: with the connection proxy and
    --git-logins on, for the servers no --git-token-* option of the start names. Read once per start."""
    cached = getattr(a, "_registry_git_tokens", None)
    if cached is not None:
        return cached
    result = ([], [])
    # An MCP server's sandbox never gets them: a server must not push with your login.
    if getattr(a, "git_logins", "on") == "on" and proxy_enabled(a) and not getattr(a, "mcp_socket_dir", None):
        named = set()
        for kind, value in git_token_values(a):
            with contextlib.suppress(ValueError):
                named.add(git_token_credential(value, kind)["url"])
        _, identity = identity_of(a)
        result = load_git_logins_module().credentials(
            skip=named, entries=identity.get("git", []) if identity is not None else None,
            origin=f"identity {a.identity}" if identity is not None else "git-logins")
    a._registry_git_tokens = result
    return result


_identities_module = None


def load_identities_module():
    global _identities_module
    if _identities_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_identities", HERE / "identities.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _identities_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                loaded._modules["agent_sandbox"] = RunningLauncher()
                loaded._modules["git_logins"] = load_git_logins_module()
                loaded._modules["publish_logins"] = load_publish_logins_module()
                _identities_module = loaded
    return _identities_module


def identity_of(a):
    """(NAME, identity) of --identity NAME, or (None, None) for the identity default; ValueError for an unknown or
    wrong one. Read once per start."""
    name = getattr(a, "identity", None)
    if not name:
        return None, None
    cached = getattr(a, "_identity", None)
    if cached is None:
        module = load_identities_module()
        if not module.NAME.fullmatch(name) or name == module.DEFAULT:
            if name == module.DEFAULT:
                return None, None  # the same as no --identity
            raise ValueError(f"--identity {name!r}: lower-case letters, digits, - and _")
        try:
            cached = a._identity = (name, module.get(name))
        except ValueError as exc:
            if name in module.load():
                raise
            # An identity that is not there: offered to be made (empty: no logins, a commit name of its own to set).
            raise FIXES.Missing(str(exc), [FIXES.fix(
                "identity", name, f"the identity {name} is not on this host",
                "make it, empty (no logins; give it a commit name and logins later: sandbox-ai identities)",
                [["sandbox-ai", "identities", "add", "--description=made for a start (no logins)", "--", name]],
                duration="seconds")]) from None
    return cached


def check_identity(a):
    """--identity: a known identity, not with --git-identity (whose name would it be?), never for an MCP server."""
    name, identity = identity_of(a)
    if identity is None:
        return
    if a.git_identity:
        # (the ways on as fixes of the plan, one question: without --git-identity, or without --identity - R11)
        raise option_ways(a, f"--identity {name} brings its own commit name and address; drop "
                             f"{given_from(a, '--git-identity')}", "--identity", ["--git-identity"])
    if getattr(a, "mcp_socket_dir", None):
        raise ValueError("--identity is for an agent's sandbox, not an MCP server's")


def identity_plan(a):
    """The dry run's view of --identity: names, address, servers and kinds, never a secret."""
    name, identity = identity_of(a)
    if identity is None:
        return None
    return {"name": name, "commit_name": identity.get("name"), "commit_email": identity.get("email"),
            "git": [entry["url"] for entry in identity.get("git", [])],
            "publish": [entry["kind"] for entry in identity.get("publish", [])]}


def publish_logins_of(a):
    """The publish logins --publish uses: the identity's, or None for sandbox-ai publish-logins' (default)."""
    _, identity = identity_of(a)
    return identity.get("publish", []) if identity is not None else None


def proxied_git_tokens(a):
    """[(credential, token)] the connection proxy adds on the wire: --token-proxy's, then sandbox-ai git-logins'."""
    return (git_tokens(a) if a.token_proxy else []) + registry_git_tokens(a)[0]


def git_credential_helper(user_variable, token_variable):
    """Answers get requests with the user and the token in the two variables, read at use and never stored."""
    return (f"""!f() {{ test "$1" = get && printf 'username=%s\\npassword=%s\\n' "${user_variable}" """
            f""""${token_variable}"; }}; f""")


def host_git_identity():
    """(user.name, user.email) from the host's git configuration."""
    identity = []
    for key in ("user.name", "user.email"):
        try:
            # Global scope from HOME: a workspace's .git/config is written by the agent.
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            result = subprocess.run(["git", "config", "--global", "--get", key], capture_output=True, text=True,
                                    timeout=10, stdin=subprocess.DEVNULL, cwd=Path.home(), env=env)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError(f"--git-identity: cannot run git on the host: {exc}") from None
        value = result.stdout.strip() if result.returncode == 0 else ""
        if not value or len(value) > 256 or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError(f"--git-identity: host git has no usable {key}; set it with git config --global {key} ...")
        identity.append(value)
    return tuple(identity)


def git_environment(a):
    """Git settings for the agent as GIT_CONFIG_* variables: no file in the sandbox HOME is written,
    and they take precedence over any ~/.gitconfig the agent left in a persistent HOME."""
    entries, env = [], {}
    if a.git_identity:
        name, email = host_git_identity()
        entries += [("user.name", name), ("user.email", email)]
    _, identity = identity_of(a)
    if identity is not None:
        entries += [(key, identity[field]) for key, field in (("user.name", "name"), ("user.email", "email"))
                    if identity.get(field)]
    if not a.token_proxy:
        # First, so that a server's own helpers below (the empty value resets the list) win over it.
        entries.append(("credential.helper", RUNTIME_GIT_HELPER))
    for index, (credential, token) in enumerate([] if a.token_proxy else git_tokens(a)):
        variable, user = f"SANDBOX_GIT_TOKEN_{index}", f"SANDBOX_GIT_USER_{index}"
        key = f"credential.{credential['url']}.helper"
        # The empty value drops helpers from config files (e.g. one the agent planted) for this URL first.
        entries += [(key, ""), (key, git_credential_helper(user, variable))]
        env[variable], env[user] = token, credential["user"]
        if credential["url"] == "https://github.com":
            env["GH_TOKEN"] = token  # the gh CLI
    if privacy_hooks_apply(a):
        entries.append(("core.hooksPath", PRIVACY_HOOKS))
    if getattr(a, "helper_of", None):
        # A helper works in the lead's /work: what the lead writes into /work/.git must not run in the helper's
        # sandbox when its agent runs git (Claude Code and Codex run git status at once). Command-line settings
        # win over the repository's: no fsmonitor, no repository hooks, no .gitattributes filters (GIT_ATTR_SOURCE,
        # Git 2.42 and newer). Not every Git setting can be switched off this way (docs/guide/mcp.md: helpers, limits).
        entries.append(("core.fsmonitor", "false"))
        if not privacy_hooks_apply(a):
            entries.append(("core.hooksPath", "/dev/null"))
        env["GIT_ATTR_SOURCE"] = EMPTY_TREE
    if entries:
        env["GIT_CONFIG_COUNT"] = str(len(entries))
        for index, (key, value) in enumerate(entries):
            env[f"GIT_CONFIG_KEY_{index}"], env[f"GIT_CONFIG_VALUE_{index}"] = key, value
    return env


def tcp_targets(a):
    """[(address, port)] from --allow-tcp (its NAME:PORT entries are a.allow_tcp_names: split_tcp_names)."""
    result = []
    for value in a.allow_tcp:
        match = re.fullmatch(r"\[([0-9A-Fa-f:.]+)\]:(\d{1,5})|([0-9.]+):(\d{1,5})", value)
        named = TCP_NAME.fullmatch(str(value).lower())
        if not match and named and named[1] in LOOPBACK_NAMES:
            raise ValueError(f"--allow-tcp {printable(value)[:100]}: this computer's own port is --allow-host-port "
                             f"{named[2]} (the sandbox's loopback is its own)")
        if not match and named:
            raise ValueError(f"--allow-tcp port out of range: {printable(value)[:100]!r}")
        if not match:
            raise ValueError(f"--allow-tcp expects IP:PORT, [IPv6]:PORT or NAME:PORT: {value!r}")
        address, port = ipaddress.ip_address(match[1] or match[3]), int(match[2] or match[4])
        if not 1 <= port <= 65535:
            raise ValueError(f"--allow-tcp port out of range: {value!r}")
        result.append((str(address), port))
    return result


def udp_targets(a):
    """[(address, port)] from --allow-udp: ADDRESS:PORT, [IPv6]:PORT, or a range ADDRESS:FIRST-LAST of at most
    RUNTIME.UDP_RANGE_PORTS ports (one pair each); every pair is one host's address (runtime.udp_pair), each once.
    The UDP relay serves RUNTIME.UDP_RELAY_PAIRS pairs at most."""
    result = []
    for value in getattr(a, "allow_udp", None) or []:
        match = re.fullmatch(r"(?:\[([0-9A-Fa-f:.]+)\]|([0-9.]+)):(\d{1,5})(?:-(\d{1,5}))?", str(value))
        if not match:
            raise ValueError(f"--allow-udp expects IP:PORT, [IPv6]:PORT or IP:FIRST-LAST: {value!r}")
        first, last = int(match[3]), int(match[4] or match[3])
        if not 1 <= first <= last <= 65535:
            raise ValueError(f"--allow-udp port out of range: {value!r}")
        if last - first + 1 > RUNTIME.UDP_RANGE_PORTS:
            raise ValueError(f"--allow-udp {value}: a range names at most {RUNTIME.UDP_RANGE_PORTS} ports")
        for port in range(first, last + 1):
            try:
                pair = RUNTIME.udp_pair(match[1] or match[2], port)
            except ValueError as exc:
                raise ValueError(f"--allow-udp {value}: {exc}") from None
            if pair not in result:
                result.append(pair)
    if len(result) > RUNTIME.UDP_RELAY_PAIRS:
        raise ValueError(f"--allow-udp: at most {RUNTIME.UDP_RELAY_PAIRS} UDP targets (address and port), not "
                         f"{len(result)}")
    return result


# --allow-tcp NAME:PORT: the name follows its addresses (runtime NameFollow, docs/design/name-follows-addresses.md).
TCP_NAME = re.compile(r"((?=[^:]{1,253}\.?:)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)*[a-z](?:[a-z0-9-]{0,61}"
                      r"[a-z0-9])?)\.?:(\d{1,5})")
LOOPBACK_NAMES = ("localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback")


def split_tcp_names(a):
    """--allow-tcp NAME:PORT taken out of a.allow_tcp into a.allow_tcp_names [(name, port)] (lower case, without a
    trailing dot, each once): IP:PORT entries stay, and so does anything else (tcp_targets refuses it with why: a port
    out of range, localhost). Returns a.allow_tcp_names."""
    kept, names = [], list(getattr(a, "allow_tcp_names", None) or [])
    for value in getattr(a, "allow_tcp", None) or []:
        match = TCP_NAME.fullmatch(str(value).lower())
        if not match or match[1] in LOOPBACK_NAMES or not 1 <= int(match[2]) <= 65535:
            kept.append(value)
        elif (match[1], int(match[2])) not in names:
            names.append((match[1], int(match[2])))
    a.allow_tcp, a.allow_tcp_names = kept, names
    return names


def follow_tcp_network(a, hosts, resolve_names, say=None):
    """At the start, once the allowed HOSTS are resolved: each --allow-tcp NAME:PORT's name resolved (RESOLVE_NAMES,
    unless HOSTS has it), pinned ({name: addresses}, returned for /etc/hosts) and each of its addresses opened on that
    port (added to --allow-tcp, implied by "--allow-tcp NAME:PORT"). Addresses a name may never point to
    (runtime.follow_refusal: loopback, link-local, metadata; a private one is fine, the human gave the name) and those
    outside the administrator's ceiling or the sandbox's own --subnet are left out, each said (SAY, default stderr);
    ValueError for a name left with none. A name that does not resolve now is said and still follows (config.json
    "follow"): its addresses open once the run learns them."""
    say = say or (lambda line: print(f"agent-sandbox: {line}", file=sys.stderr))
    names = getattr(a, "allow_tcp_names", None) or []
    if not names or a.offline:
        return {}
    a.implied_allows = getattr(a, "implied_allows", None) or {}
    pins, found, own = {}, {}, own_networks(a)
    for name in dict.fromkeys(name for name, _ in names):
        if (hosts or {}).get(name):
            found[name] = list(hosts[name])
            continue
        try:
            found[name] = pins[name] = list(resolve_names([name])[name])
        except Unresolved as exc:
            text = (exc.failed.get(name) or {}).get("text") or "no address"
            say(f"--allow-tcp {printable(name)}: does not resolve {exc.where} now ({printable(text)}): its addresses "
                "open once the run learns them (the agent's lookup, this computer's)")
    for name, port in names:
        given, left = f"{name}:{port}", []
        for address in found.get(name) or []:
            ip = ipaddress.ip_address(address)
            why = RUNTIME.follow_refusal(ip, True, own, open_=MODES.open_addresses(a)) or \
                (None if within_ceiling(a, network=address) else "outside the administrator's networks")
            if why:
                say(f"--allow-tcp {printable(given)}: {address} left out: {why}")
                continue
            left.append(address)
            target = f"[{address}]:{port}" if ip.version == 6 else f"{address}:{port}"
            if target not in a.allow_tcp:
                a.allow_tcp.append(target)
            a.implied_allows.setdefault(f"tcp:{target}", f"--allow-tcp {given}")
        if found.get(name) and not left:
            raise ValueError(f"--allow-tcp {printable(given)}: it points only to addresses never opened by name: "
                             f"{', '.join(found[name])}")
        if left:
            say(f"--allow-tcp {printable(given)} \u2192 {', '.join(left)}, followed (an address it points to later "
                "opens on that port too)")
        if name in pins:  # (what is left out is no port's: the same for each port of the name)
            pins[name] = left
    return pins


def own_networks(a):
    """The sandbox's own networks as the supervisor refuses them to a followed name (runtime.follow_refusal's OWN):
    --subnet/--subnet6 (slirp4netns' for Bubblewrap without them) and this computer's interface addresses and route
    gateways (runtime.own_routes: pasta gives the sandbox those; none where /proc has none, as on macOS) - review L6:
    the start checked --subnet alone."""
    found = []
    for key, version in (("subnet", 4), ("subnet6", 6)):
        value = getattr(a, key, None)
        if value is None and getattr(a, "backend", None) == "bwrap":
            value = SLIRP_SUBNETS[version == 6]
        with contextlib.suppress(ValueError, TypeError):
            if value:
                found.append(ipaddress.ip_network(str(value), strict=False))
    return [*found, *RUNTIME.own_routes()]


def follow_config(a):
    """config.json's "follow" (runtime NameFollow): {"explicit": the names the human gave by name - --allow-tcp
    NAME:PORT, an --allow-host NAME of the start's options or the project file, never a wildcard, a host set's, an
    approval's or what another option implies (those follow to public addresses only) -, "hosts": those of them given
    as --allow-host NAME (a revoke of its HTTPS leaves the --allow-tcp ones yours), "tcp": {name: [ports]},
    "own": the sandbox's own --subnet/--subnet6}."""
    tcp = {}
    for name, port in getattr(a, "allow_tcp_names", None) or []:
        tcp.setdefault(name, []).append(port)
    given = given_by(getattr(a, "start_tokens", None) or [])["hosts"] | \
        given_by((getattr(a, "project_document", None) or {}).get("options") or [])["hosts"]
    implied = getattr(a, "implied_allows", None) or {}
    remembered = set(getattr(a, "remembered_hosts", None) or [])
    explicit = [host for host in allowed_hosts(a) if host in given and not host.startswith("*.")
                and f"host:{host}" not in implied and host not in remembered]
    return {"explicit": sorted({*tcp, *explicit}), "hosts": sorted(set(explicit)),
            "tcp": {name: sorted(set(ports)) for name, ports in tcp.items()},
            "own": [str(v) for v in (getattr(a, "subnet", None), getattr(a, "subnet6", None)) if v],
            # (the mode open: any name follows into private, link-local and metadata addresses - runtime.follow_refusal)
            **({"open": True} if MODES.open_addresses(a) else {})}

def config_store():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "trusted.json"


def trusted_configs(note=None):
    """{path: sha256 hex digest} of the trusted project files (config_store). A damaged store (no JSON object, an
    entry that is no path with a 64-hex digest: edited by hand, cut short) trusts nothing it cannot read: such
    entries are left out, each told to NOTE(text) (default: stderr); never a crash in a caller."""
    note = note or (lambda line: print(f"agent-sandbox: {line}", file=sys.stderr))
    try:
        store = json.loads(config_store().read_text())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError):
        note(f"the trusted list {config_store()} cannot be read; nothing in it is trusted")
        return {}
    if not isinstance(store, dict):
        note(f"the trusted list {config_store()} is damaged (no JSON object); nothing in it is trusted")
        return {}
    found = {}
    for key, digest in store.items():
        if isinstance(key, str) and os.path.isabs(key) and isinstance(digest, str) and \
                re.fullmatch(r"[0-9a-f]{64}", digest):
            found[key] = digest
        else:
            note(f"skipped a damaged entry of the trusted list: {printable(key)[:200]}")
    return found


def printable(text):
    """TEXT safe for a terminal: control, bidi and other non-printable characters escaped."""
    return "".join(c if c in "\n\t" or c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256
                   else f"\\u{ord(c):04x}" for c in str(text))


def config_key(path):
    """Trust key: the real directory plus the file name itself (never a link target)."""
    path = Path(path).expanduser().absolute()
    return path.parent.resolve() / path.name


_filelock = None


def settings_lock(file):
    """The lock of a read-modify-write of the settings file FILE (filelock.py): the CLI, the app and the web interface
    may change it at the same time, and none may lose the other's change."""
    global _filelock
    if _filelock is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_filelock", HERE / "filelock.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _filelock = loaded
    return _filelock.locked(file)


def trust_config(path, digest=None):
    """Record a project configuration as trusted: the hash of the bytes reviewed, or of the file now. Under the
    trust store's lock: a `wizard forget` at the same time (the app and the web side by side) is never undone."""
    key = config_key(path)
    with settings_lock(config_store()):
        trusted = trusted_configs()
        trusted[str(key)] = digest or hashlib.sha256(read_config_bytes(key)).hexdigest()
        save_trusted(trusted)


def forget_config(path):
    """Remove a configuration from the trusted list (under the trust store's lock); True if it was there."""
    with settings_lock(config_store()):
        trusted = trusted_configs()
        if trusted.pop(str(config_key(path)), None) is None:
            return False
        save_trusted(trusted)
        return True


def save_trusted(trusted):
    store = config_store()
    store.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".trusted-", dir=store.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(trusted, stream, indent=2)
        os.replace(temporary, store)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


PROJECT_RECORD = "project-file.json"  # the project file as a start read it: in its run's and its kept start's folder


def project_file_path(a):
    """The project file a start with A reads (its --config, else the main workspace's), as its trust key."""
    return config_key(a.config or Path(a.workspaces[0] or ".") / CONFIG_NAME)


def kept_start_key(a):
    """The key of the kept start A starts (a session's, a kept task's), or None."""
    return getattr(a, "start_key", None) or getattr(a, "start_id", None)


def memory_scope(a):
    """The session whose own memory the start A keeps ("memory_scope" of its record: a duplicate that works in the
    same folder as its original has memory of its own, never the folder's), or None: the project's memory."""
    key = kept_start_key(a)
    if not key:
        return None
    try:
        scope = load_sessions_module().load(key).get("memory_scope")
    except (OSError, ValueError):
        return None
    return scope if isinstance(scope, str) and re.fullmatch(START_ID, scope) else None


def project_way_out(a, path):
    """The ways out of a refused project file PATH for the start A: a kept start started again (resume, a restart)
    takes no --no-config - it gets `resume NAME --last-config` (its file as its last start read it) where its last
    start kept that record; a new start gets --no-config."""
    trust = f"Review it, then run: sandbox-ai wizard trust {shlex.quote(str(path))}"
    key = kept_start_key(a)
    if not key or not getattr(a, "tmux_socket_dir", None) and not getattr(a, "foreground_start", False):
        return f"{trust} (or start with --no-config)"
    sessions = load_sessions_module()
    try:
        data = sessions.load(key)
        shown = printable(sessions.display(key, data))
    except (OSError, ValueError, KeyError, TypeError):
        return f"{trust} (or start anew with --no-config)"
    try:
        record = read_project_record(sessions.session_dir(key) / PROJECT_RECORD)
    except ValueError:
        record = None
    if record is None or record["path"] is not None and record["text"] is None:
        return f"{trust} - or put back the file you trusted (its last start kept no copy of it: an older sandbox-ai)"
    # (a check of a new start while it runs - resume --restart's, a mode's plan - names --restart; the start itself,
    # its supervisor, ends with this refusal: it is stopped then)
    restart = " --restart" if a.dry_run and sessions.status(key, data) in ("running", "paused") else ""
    return (f"{kept_in_record_said(record)}{trust} - or start {shown} with the project file as its last start read "
            f"it: sandbox-ai resume {shlex.quote(shown)}{restart} --last-config")


def kept_in_record_said(record):
    """"What you kept 'always' in it ... : host a, address b. " for the project file text RECORD kept of its last
    start (the bytes you trusted, never what its agent wrote since): a start refused for a file changed since it was
    trusted says which allowances it did not get; "" where there are none."""
    try:
        kept = load_kept_module()
        items = kept.items_of(canonical_options(json.loads(record["text"]).get("options", [])), tuple(PRESETS))
    except (ValueError, RecursionError, AttributeError, TypeError, KeyError, SystemExit):
        return ""
    if not items:
        return ""
    names = ", ".join(kept.shown(launcher_namespace(), item) for item in items[:8])
    return (f"What you kept 'always' in it, which this start does not get while it is refused: {names}"
            + (f" and {len(items) - 8} more" if len(items) > 8 else "") + ". ")


def last_project_config(a):
    """(path, document) of the project file as the last start of the kept start A read it (--last-config: resume
    NAME --last-config, a plan for its running sandbox): its record in the start's folder (project_record), checked
    as a start checks the file - bytes you trusted when that start read them - and only while that file is in your
    trusted list (wizard forget takes it out: then no longer)."""
    key = kept_start_key(a)
    if not key:
        raise ValueError("--last-config is for a kept start started again (sandbox-ai resume NAME --last-config)")
    record = read_project_record(load_sessions_module().session_dir(key) / PROJECT_RECORD)
    if record is None or record["path"] is not None and record["text"] is None:
        raise ValueError("--last-config: the last start of this start kept no copy of its project file (an older "
                         "sandbox-ai): review the file and trust it (sandbox-ai wizard trust FILE)")
    if record["path"] is None:
        a.project_sha256 = None
        return None, None
    path = Path(record["path"])
    if str(path) not in trusted_configs():
        # (with its fix: looked at and trusted right here - wizard trust shows it and asks; project_refusal)
        raise project_refusal(a, path, f"--last-config: the project file {printable(path)} is no longer in your "
                              f"trusted list (sandbox-ai wizard forget): review it and trust it (sandbox-ai wizard "
                              f"trust {shlex.quote(str(path))}), or start without it (a new start with --no-config)",
                              f"the project file {printable(path)} is no longer in your trusted list")
    a.project_sha256 = record["sha256"]
    return path, checked_project_document(a, path, record["text"].encode())


def read_project_record(file):
    """The record of a project file at FILE (project_record): {"path": str or None, "sha256", "text"}; None when
    there is none; ValueError when it is damaged (its text not the bytes of its hash)."""
    try:
        record = json.loads(read_config_bytes(file, CONFIG_LIMIT * 2 + 4096).decode())
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError(f"the record of the project file its start read ({printable(file)}) cannot be read: "
                         f"{printable(exc)}") from None
    path, digest, text = (record.get(key) for key in ("path", "sha256", "text")) if isinstance(record, dict) else \
        (0, 0, 0)
    if digest is None and text is None and (path is None or isinstance(path, str) and os.path.isabs(path)):
        return {"path": path, "sha256": None, "text": None}  # (no project file; or one whose bytes are not known)
    if not (isinstance(path, str) and os.path.isabs(path) and isinstance(digest, str) and isinstance(text, str)
            and hashlib.sha256(text.encode()).hexdigest() == digest):
        raise ValueError(f"the record of the project file its start read ({printable(file)}) is damaged")
    return {"path": path, "sha256": digest, "text": text}


def project_record(a):
    """What a start keeps of the project file it read (run.json "project_file" and PROJECT_RECORD): its path, the
    hash of its bytes and the bytes themselves as text - everything that acts on the running sandbox uses this,
    never the file as it is now (its agent can write /work/.sandbox-ai.json); resume --last-config starts with it."""
    path = getattr(a, "project_config", None)
    text = getattr(a, "project_text", None)
    if not path:
        return {"path": None, "sha256": None, "text": None}
    if text is None:  # (read, but its bytes not kept: its content is not known - never "no project file")
        return {"path": str(path), "sha256": None, "text": None}
    return {"path": str(path), "sha256": hashlib.sha256(text.encode()).hexdigest(), "text": text}


def keep_project_record(a, *directories):
    """Write the start's project_record into each of DIRECTORIES (its run's, its kept start's): private, atomic."""
    data = json.dumps(project_record(a))
    for directory in directories:
        if directory is None:
            continue
        fd, temporary = tempfile.mkstemp(prefix=".project-file-", dir=directory)
        try:
            with os.fdopen(fd, "w") as stream:
                stream.write(data)
            os.replace(temporary, Path(directory) / PROJECT_RECORD)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise


def project_refusal(a, path, message, missing):
    """The refusal MESSAGE of a start A for its project file PATH (not trusted, changed since, or trusted and gone:
    MISSING None), with what lifts it (fixes.py) - offered by the start itself, never only a line to copy: the file
    looked at and trusted (`wizard trust` shows it and asks: on a terminal only, also with --fix), or - yours to
    choose, never taken by --fix - the start without it; a trusted file that is gone: forgotten, or the start
    without it. A kept start (resume) takes no --no-config: it gets the trust alone, its other way is in MESSAGE."""
    new = not kept_start_key(a)
    without = FIXES.fix("option", "no-config", missing or f"the trusted project file {path} is missing",
                        "start without the project file", options={"add": ["--no-config"]},
                        choice=f"project:{path}", needed=missing is None)
    if missing is None:
        ways = [FIXES.fix("project", str(path), without["missing"], "forget it: later starts here read no project "
                          "file", [["sandbox-ai", "wizard", "forget", str(path)]], duration="seconds",
                          choice=f"project:{path}", security="what the file restricted (network, folders, the mode) "
                          "no longer applies to starts in this folder")]
    else:
        ways = [FIXES.fix("project", str(path), missing, "look at it and trust it (it is shown first)",
                          [["sandbox-ai", "wizard", "trust", str(path)]], terminal=True, duration="seconds",
                          security="a project file sets options of the start (folders, network, MCP servers): "
                                   "whoever can write that folder wrote it; it is shown before you trust it")]
    error = FIXES.Missing(message, [*ways, *([without] if new else [])])
    error.early = True  # (refused before the start's options were complete: nothing else is looked ahead for)
    return error


def without_project_refusal(a, path, message, missing):
    """The refusal MESSAGE of a new start A for a project file PATH it cannot take as it is (for another agent, or
    for none: MISSING, in words), with its way on: the start without that file (--no-config) - yours to choose,
    never taken by --fix. A kept start (resume) takes no --no-config: MESSAGE alone."""
    if kept_start_key(a):
        return ValueError(message)
    error = FIXES.Missing(message, [FIXES.fix("option", "no-config", missing, "start without the project file",
                                              options={"add": ["--no-config"]}, choice=f"project:{path}")])
    error.early = True  # (refused before the start's options were complete: as project_refusal's)
    return error


def load_project_config(a, offer=False):
    """(path, document) of the trusted project configuration, or (None, None). The bytes read are kept on A
    (a.project_text, a.project_sha256) for the start's record (project_record). OFFER (the start itself, which
    says it on A: a.offer_project): a file that is not trusted, or trusted and gone, is refused with what lifts it
    (project_refusal)."""
    offer = offer or bool(getattr(a, "offer_project", False))
    a.project_text = a.project_sha256 = None
    if a.no_config:
        return None, None
    if getattr(a, "last_config", False):
        found = last_project_config(a)
        if found[0] is not None:
            a.project_text = read_project_record(
                load_sessions_module().session_dir(kept_start_key(a)) / PROJECT_RECORD)["text"]
        return found
    path = project_file_path(a)
    # The agent must not be able to write what it would trust at its next start.
    check_host_source(a, config_store(), "The trust store (XDG_CONFIG_HOME)",
                      trees=[Path(w).expanduser().resolve() for w in a.workspaces if w])
    trusted = trusted_configs()
    if not path.is_symlink() and not path.exists():
        if a.config:
            raise ValueError(f"Configuration not found: {path}")
        if str(path) in trusted:
            # Deleting a restrictive file must not silently drop its restrictions.
            message = (f"The trusted project configuration {path} is missing; restore it, start with "
                       f"--no-config, or run: sandbox-ai wizard forget {shlex.quote(str(path))}")
            raise project_refusal(a, path, message, None) if offer else ValueError(message)
        return None, None
    # Hash and parse the very same bytes: no window to swap the file in between.
    data = read_config_bytes(path)
    known = trusted.get(str(path))
    if known != hashlib.sha256(data).hexdigest():
        state = "changed since it was trusted" if known else "not trusted"
        message = f"Project configuration {path} is {state}. {project_way_out(a, path)}"
        raise project_refusal(a, path, message, f"the project file {path} is {state}") if offer \
            else ValueError(message)
    document = checked_project_document(a, path, data)
    a.project_text, a.project_sha256 = data.decode(), known
    return path, document


def checked_project_document(a, path, data):
    """The project file PATH's bytes DATA as a document, checked as a start checks it (its keys, its agent, the
    options a project file may not set, absolute paths, rules, budget ...); ValueError otherwise."""
    try:
        document = json.loads(data.decode())
    except (ValueError, RecursionError):
        raise ValueError(f"{path}: invalid JSON") from None
    if not isinstance(document, dict) or document.get("version") != 1 or set(document) - CONFIG_KEYS:
        raise ValueError(f"{path}: expected version 1 with keys {sorted(CONFIG_KEYS)}")
    other = document.get("agent")
    member = other != a.agent and other in AGENT_PROGRAMS and bool(getattr(a, "team_member", None))
    if other != a.agent and not member:
        if other in AGENT_PROGRAMS:
            raise without_project_refusal(
                a, path, f"{path} is for {other} (the project file's \"agent\"), and this start runs "
                f"{a.agent}: it would not apply. What helps: start {other} (sandbox-ai {other}); or "
                f"start {a.agent} without the file (sandbox-ai {a.agent} --no-config: none of its "
                f"settings then); or add {a.agent} to a running start of {other} as a team member "
                f"(sandbox-ai team add-member TEAM {a.agent}), which takes the file's project settings",
                f"the project file {path} is for {other}, not {a.agent}")
        raise without_project_refusal(a, path, f"{path} names no agent (\"agent\": "
                                      f"{', '.join(sorted(AGENT_PROGRAMS))}); add one, or start with --no-config",
                                      f"the project file {path} names no agent")
    for key in ("options", "agent_args", "workspaces"):
        values = document.get(key, [])
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise ValueError(f"{path}: {key} must be a list of strings")
    # Short forms (-S/dir, -Dn) are checked as what they are.
    document["options"] = canonical_options(document.get("options", []))
    if member:
        document = member_document(path, document, a)
    for value in document.get("options", []):
        if any(value == flag or value.startswith(flag + "=") for flag in CONFIG_FORBIDDEN):
            hint = ' (the key "mode" chooses the security mode)' if value.split("=", 1)[0] == "--mode" else ""
            raise ValueError(f"{path}: option {value} is not allowed in a project configuration{hint}")
    options = document.get("options", [])
    for index, value in enumerate(options):
        if value == "--llm-traffic=all" or value == "--llm-traffic" and options[index + 1:index + 2] == ["all"]:
            raise ValueError(f"{path}: --llm-traffic all is not allowed in a project configuration: only your "
                             "command line or ~/.config/sandbox-ai/defaults.json records the cloud providers' traffic")
    if "mode" in document:
        MODES.check_name(document["mode"], f"{path}: mode")
    # Relative paths would resolve against wherever the launcher is started, not the file.
    relative = relative_paths(document.get("options", [])) + [
        w for w in document.get("workspaces", []) if not os.path.isabs(os.path.expanduser(w))]
    if relative:
        raise ValueError(f"{path}: use absolute paths (or ~/...), not: {', '.join(relative)}")
    if any("," in value for value in document.get("workspaces", [])):
        raise ValueError(f"{path}: workspaces cannot contain commas")
    if "rules" in document:
        try:
            RUNTIME.Ruleset.validated(document["rules"], f"{path}: rules")
        except RUNTIME.RuleError as exc:
            raise ValueError(str(exc)) from None
    if not isinstance(document.get("log_debug", False), bool):
        raise ValueError(f"{path}: log_debug is true or false")
    if "canaries" in document:
        if not (document["canaries"] is False or isinstance(document["canaries"], list)):
            raise ValueError(f"{path}: canaries is false or a list of categories (credentials, home, workspace)")
        load_canary_module().parse_categories(document["canaries"], f"{path}: canaries")
    if not isinstance(document.get("keep", True), bool):
        raise ValueError(f"{path}: keep is true or false")
    if "budget" in document:
        try:
            budget_usd(document["budget"], f"{path}: budget")
        except argparse.ArgumentTypeError as exc:
            raise ValueError(str(exc)) from None
    if "login" in document and login_setting_problem(document["login"]):
        raise ValueError(f"{path}: {login_setting_problem(document['login'])}")
    if "name" in document and not (isinstance(document["name"], str) and re.fullmatch(SESSION_NAME, document["name"])):
        raise ValueError(f"{path}: name (the PROJECT part of the automatic names) is 1-40 letters, digits, '_', '.' "
                         "or '-', starting with a letter or digit")
    return document


# What a project file made for another agent says about that AGENT, not about the project: left out for a team's
# member of another agent (member_document). Every other option of the file - the security mode, the rules, the
# privacy settings, the network, the VPN, the model server, kits and MCP servers - holds for the member as for the
# lead. Also every --AGENT-enable but the member's own agent's.
MEMBER_LEFT_OUT = ("--model", "--effort", "--show-thinking", "--local-config", "--copy-auth", "--auth-file",
                   "--import-codex-auth", "--binary", "--image", "--image-variant", "--llm-tools", "--with", "--helper",
                   "--cairn-workers")


def member_document(path, document, a):
    """DOCUMENT (the trusted project file PATH, made for another agent) as it holds for A, a team's member
    (--team-member, which the team gives every member's start): its project settings, without what is about the
    file's own agent (its agent_args, MEMBER_LEFT_OUT, another agent's --AGENT-enable). Said once, on standard error.
    Never more than the file gives its own agent: only options are left out, none is added."""
    actions = option_actions()
    own_enable = f"--{a.agent}-enable"
    options, kept, left, index = list(document.get("options", [])), [], [], 0
    while index < len(options):
        token = options[index]
        name = token.split("=", 1)[0]
        action = actions.get(name)
        words = options[index:index + (2 if action is not None and action.nargs != 0 and "=" not in token
                                        and index + 1 < len(options) else 1)]
        index += len(words)
        agent_only = name in MEMBER_LEFT_OUT or (name.endswith("-enable") and name != own_enable)
        (left if agent_only else kept).extend(words)
    if document.get("agent_args"):
        left.append("its agent arguments")
    other = document.get("agent")
    print(printable(f"agent-sandbox: note: team member {a.agent}: {path} is the project file of {other}; this member "
                    "takes its project settings (security mode, rules, privacy, network, VPN, model server, kits, MCP "
                    "servers)" + (f" and leaves out what is about {other} itself: {' '.join(left)}" if left else "")),
          file=sys.stderr)
    a.project_made_for = other
    return {**document, "agent": a.agent, "options": kept, "agent_args": []}


# Options with a host path; the function returns the path part of the value.
PATH_OPTIONS = {"--mount": lambda v: v.rsplit(":", 2)[0], "--copy": lambda v: v.rsplit(":", 1)[0],
                "--git-token-file": lambda v: v.partition("=")[2], "--local-config": str, "--auth-file": str,
                "--import-codex-auth": str, "--state-dir": str, "--log-dir": str, "--gui-vnc": str,
                "--git-credentials": str, "--runtime": str, "--workspace": str, "--workspace-read-only": str,
                "--kit-dir": str,
                "--privacy-rules": str, "--rules": lambda v: "" if v.startswith("builtin:") else v,
                # a library prompt's name is no path (prompts.looks_like_file)
                "--instructions": lambda v: v if "/" in v or v[:1] in ("~", ".") or v.lower().endswith((".md", ".txt"))
                else "",
                "--upstream-ca": lambda v: v.partition("=")[2],
                # (with bwrap a file of this machine; with podman a path in the image, which a copy's map leaves be;
                # a bare command name - "python3", an MCP server's or a login's start - is looked up, no path)
                "--binary": lambda v: v if v.startswith(("/", "~", "./", "../")) else ""}


def relative_paths(options):
    """Values of path options in OPTIONS (a list as on the command line) that are relative."""
    result, pending = [], None
    for value in options:
        if pending:
            name, value = pending, value
            pending = None
        elif value in PATH_OPTIONS:
            pending = value
            continue
        elif value.split("=", 1)[0] in PATH_OPTIONS and "=" in value:
            name, value = value.split("=", 1)
        else:
            continue
        path = PATH_OPTIONS[name](value)
        if path and not os.path.isabs(os.path.expanduser(path)):
            result.append(f"{name} {value}")
    return result


def copies_credential(value):
    """Whether a --copy SRC:DEST value brings a login in: a credential target, or a credential file as source."""
    if ":" not in value:
        return False
    source, dest = value.rsplit(":", 1)
    if os.path.normpath(dest) in set(AUTH_TARGETS.values()) | {".claude.json"}:
        return True
    path = Path(os.path.normpath(Path(source).expanduser().absolute()))
    if path.name in (".credentials.json", "auth.json"):
        return True
    # A symlink or another name for a login file is a login file too.
    candidates = {candidate for agent in AUTH_TARGETS for candidate in auth_source_candidates(agent)}
    return path in candidates or path.resolve() in candidates


def auth_choices(options):
    """Indices of the tokens in OPTIONS (canonical, as on the command line) that make an auth choice:
    an AUTH_OPTIONS option or a --copy of a credential file, each with a value given as the next token."""
    actions = option_actions()
    chosen, index = set(), 0
    while index < len(options):
        name, equals, value = options[index].partition("=")
        takes = name in actions and actions[name].nargs != 0 and not equals
        if takes:
            value = options[index + 1] if index + 1 < len(options) else ""
        if name in AUTH_OPTIONS or (name == "--copy" and copies_credential(value)):
            chosen.update(range(index, index + (2 if takes else 1)))
        index += 2 if takes else 1
    return chosen


def merge_config(argv, a, document):
    """Arguments with the project file applied; the command line wins."""
    options, agent_args = list(argv[1:]), None
    if "--" in options:
        position = options.index("--")
        options, agent_args = options[:position], options[position + 1:]
    kept, skip = [], False
    for value in options:
        if skip:
            skip = False
        elif value == "--workspace":
            skip = True
        elif not value.startswith("--workspace="):
            kept.append(value)
    # A folder the command line (or a preset) names already is not added again, in whatever spelling the file has
    # it (~/src/lib, /home/me/src/lib/): twice, it would be refused as overlapping itself.
    def same(value):
        try:
            return Path(os.path.expanduser(value)).resolve()
        except (OSError, RuntimeError):
            return value
    named = {same(w) for w in a.workspaces}
    workspaces = a.workspaces + [w for w in document.get("workspaces", []) if same(w) not in named]
    file_options = document.get("options", []) + (["--log-debug"] if document.get("log_debug") is True else []) + \
        (["--project-name", document["name"]] if isinstance(document.get("name"), str) else []) + \
        ({True: ["--keep"], False: ["--no-keep"]}.get(document.get("keep")) if "keep" in document else []) + \
        (["--budget", str(document["budget"])] if "budget" in document else []) + \
        (["--login", document["login"]] if isinstance(document.get("login"), str) else
         ["--login", document["login"][a.agent]] if isinstance(document.get("login"), dict)
         and isinstance(document["login"].get(a.agent), str) else [])
    if "canaries" in document:  # before the command line's options: --canaries/--no-canaries there win
        chosen = document["canaries"]
        file_options = (["--canaries", ",".join(chosen)] if chosen else ["--no-canaries"]) + file_options
    if auth_choices(kept):
        chosen = auth_choices(file_options)
        file_options = [value for index, value in enumerate(file_options) if index not in chosen]
    return [argv[0], *file_options, *kept, "--workspace", ",".join(workspaces),
            "--", *(document.get("agent_args", []) if agent_args is None else agent_args)]


# Every workspace after the first lies below WORKSPACES_DIR, a small tmpfs of the sandbox's own (the root file
# system is read-only): `sandbox-ai workspace add` makes the mount point of a workspace added during the run there.
WORKSPACES_DIR = "/workspaces"
# no nr_inodes: podman refuses it in --tmpfs ("unknown mount option"); size=1m keeps the entries few anyway
WORKSPACES_TMPFS = "rw,nosuid,nodev,noexec,size=1m,mode=0755"


# --workspace-name NAME=DIR: what /workspaces/NAME may be called (as sandbox-ai workspace add --name checks it).
WORKSPACE_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"


def workspace_names(a):
    """{resolved host path: NAME} of the --workspace-name NAME=DIR options (hidden: `sandbox-ai workspace add --name`
    keeps a workspace so in a session's options, so that a restart puts it at /workspaces/NAME again)."""
    found = {}
    for value in getattr(a, "workspace_name", None) or []:
        name, separator, path = value.partition("=")
        if not separator or not path or not re.fullmatch(WORKSPACE_NAME, name):
            raise ValueError(f"--workspace-name NAME=DIR: NAME 1-64 letters, digits, '_', '.' or '-', starting with "
                             f"a letter or digit: {printable(value)!r}")
        found[os.path.realpath(os.path.expanduser(path))] = name
    return found


_remotefs_module = None
# The mount points of remote folders (sshfs://) this launcher planned or mounted (resolved): sandbox-ai's own folders
# for this start, which check_given_path does not look into (a socket on the other machine is no way to anything
# here; a walk through it would read the remote tree over the network).
REMOTE_POINTS = set()
# [(run, [mount point])] planned by this process and not mounted yet: main() removes what is left of them (a start
# refused after its plan, a dry run, a session's terminal).
REMOTE_PLANNED = []


def load_remotefs_module():
    """remotefs.py: remote folders (sshfs://) mounted on this host for a workspace or a mount; loaded once."""
    global _remotefs_module
    if _remotefs_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_remotefs", HERE / "remotefs.py")
        with LOADING:
            if _remotefs_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _remotefs_module = loaded
    return _remotefs_module


def plan_remote_mounts(a):
    """The remote folders (sshfs://...) of --workspace, --workspace-name and --mount get a mount point each in
    sandbox-ai's own folder for this run (remotefs.plan: made, empty, nothing mounted yet), which takes their place
    in the options: from here on every check of a workspace or mount applies to it as to a local folder. The
    sources are kept (a.remote_given: {point: source}; a.remote_original: the options as given, for
    restore_remote_options). [entry] planned."""
    a.remote_mounts = getattr(a, "remote_mounts", None) or []
    a.remote_given = getattr(a, "remote_given", None) or {}
    named = [value.partition("=") for value in getattr(a, "workspace_name", None) or []]
    prefixes = ("sshfs://", "nfs://", "smb://")  # (remotefs.PREFIXES and is_remote's rule: tests/test_performance_core_r3.py)
    if not any(isinstance(value, str) and value[:16].lower().startswith(prefixes)
               for value in [*a.workspaces, *a.mount, *(path for _, _, path in named)]):
        return []  # (no remote folder: remotefs.py, 2 ms, is not loaded)
    remote = load_remotefs_module()
    if not (any(remote.is_remote(value) for value in a.workspaces) or
            any(remote.is_remote(value) for value in a.mount) or
            any(remote.is_remote(path) for _, _, path in named)):
        return []
    for value in [*a.workspaces, *(path for _, _, path in named if remote.is_remote(path))]:
        if remote.is_remote(value):
            remote.parse(value)  # every source checked before anything is made
    mounts = [(value, remote.split_mount(value)) for value in a.mount]
    for _, split in mounts:
        if split:
            remote.parse(split[0])
    a.run_id = getattr(a, "run_id", None) or (a.pod_name[len("agent-"):] if a.pod_name
                                              else f"{a.agent}-{os.urandom(4).hex()}")
    a.remote_original = (list(a.workspaces), list(a.mount), list(getattr(a, "workspace_name", None) or []))
    planned, by_source = [], {}

    def point_for(source, mode, sandbox):
        entry = remote.plan(a.run_id, source, mode, sandbox=sandbox)
        REMOTE_POINTS.add(str(Path(entry["point"]).resolve()))
        planned.append(entry)
        a.remote_given[entry["point"]] = entry["source"]
        return entry["point"]
    workspaces = []
    for index, value in enumerate(a.workspaces):
        if remote.is_remote(value):
            source = remote.parse(value)["source"]
            point = point_for(source, workspace_mode(a, index), "/work" if index == 0 else None)
            by_source[source] = point
            workspaces.append(point)
        else:
            workspaces.append(value)
    a.workspaces, a.workspace = workspaces, workspaces[0]
    a.workspace_name = [f"{name}={by_source.get(remote.parse(path)['source'], path)}" if remote.is_remote(path)
                        else f"{name}{separator}{path}" for name, separator, path in named]
    a.mount = [f"{point_for(remote.parse(split[0])['source'], split[2], split[1])}:{split[1]}:{split[2]}"
               if split else value for value, split in mounts]
    for point, dest in workspace_targets(a):
        for entry in planned:
            if entry["point"] == point and entry.get("sandbox") is None:
                entry["sandbox"] = dest
    a.remote_mounts = a.remote_mounts + planned
    REMOTE_PLANNED.append((a.run_id, [entry["point"] for entry in planned]))
    return planned


def restore_remote_options(a):
    """The options as given again (the remote sources in place of their mount points) and the planned mount points
    removed: before a session's supervisor, which plans and mounts them itself, and after a dry run. True if there
    were any."""
    original = getattr(a, "remote_original", None)
    if not original:
        return False
    a.workspaces, a.mount, a.workspace_name = list(original[0]), list(original[1]), list(original[2])
    a.workspace = a.workspaces[0]
    forget_planned_remote()
    a.remote_mounts, a.remote_given, a.remote_original = [], {}, None
    return True


def forget_planned_remote():
    """Remove the mount points this process planned and never mounted (rmdir only: nothing is mounted there)."""
    remote = load_remotefs_module() if REMOTE_PLANNED else None
    while REMOTE_PLANNED:
        run, points = REMOTE_PLANNED.pop()
        with contextlib.suppress(OSError, ValueError):
            remote.forget(run, points)


def mount_remote(a):
    """Mount the planned remote folders of this start (plan_remote_mounts) on this host, each said with its warning
    (remotefs.warning). The run's cleanup unmounts them (release_remote, after the pod, unless the sandbox outlives
    this launcher - then liveness.discard does once it has ended), the folders added during the run (`workspace add
    sshfs://...`) with them. A password or passphrase is asked only in a terminal. [point]."""
    planned = [entry for entry in getattr(a, "remote_mounts", None) or [] if entry.get("state") == "planned"]
    if not planned:
        return []
    remote = load_remotefs_module()
    interactive = sys.stdin is not None and sys.stdin.isatty() and a.session is None and not a.tmux_socket_dir
    done = []
    for entry in planned:
        print(f"agent-sandbox: mounting {printable(entry['source'])} on this host", file=sys.stderr)
        remote.mount(entry, interactive=interactive)
        entry["state"] = "mounted"
        remote.update(a.run_id, entry["point"], state="mounted", via=entry.get("via"))
        done.append(entry["point"])
        print(f"agent-sandbox: warning: {printable(remote.warning(entry, entry.get('sandbox') or entry['point']))}",
              file=sys.stderr)
    for run, points in REMOTE_PLANNED:
        if run == a.run_id:
            points[:] = [point for point in points if point not in done]
    return done


def release_remote(a):
    """Unmount every remote folder of this run (the start's and those added during it); what stays mounted is said.
    True if the run had any."""
    if not (load_remotefs_module().root() / str(a.run_id)).is_dir():
        return False
    # (sudo, for a kernel's NFS or SMB mount, may ask in the terminal of a start in the foreground)
    interactive = sys.stdin is not None and sys.stdin.isatty() and a.session is None and not a.tmux_socket_dir
    for source, point, why in load_remotefs_module().release(a.run_id, interactive=interactive):
        if why:
            print(f"agent-sandbox: warning: {printable(source or point)} could not be unmounted ({printable(why)}); "
                  f"sandbox-ai gc tries again (or by hand: fusermount3 -u {printable(point)}, for NFS or SMB: sudo "
                  f"umount {printable(point)})", file=sys.stderr)
    return True


def open_remote_connections(a):
    """A session started in a terminal: the connections to its remote folders' hosts opened here, where ssh may ask
    for a password or a passphrase (its supervisor runs in the background and never asks); kept open for a while
    for the supervisor's sshfs. [source] opened."""
    remote = load_remotefs_module()
    sources = [value for value in [*a.workspaces, *(remote.split_mount(m)[0] for m in a.mount if remote.is_remote(m))]
               if remote.is_remote(value)]
    if not sources or not (sys.stdin is not None and sys.stdin.isatty()):
        return []
    opened = []
    for source in dict.fromkeys(sources):
        if remote.open_shared(source):
            opened.append(source)
    return opened


def workspace_targets(a):
    """[(host path, sandbox path)]: the first workspace is always /work; one named by --workspace-name is at
    /workspaces/NAME, the others at their directory's name (-2, -3 ... after the names taken)."""
    names = workspace_names(a)
    targets, used = [(a.workspaces[0], "/work")], set(names.values())
    for value in a.workspaces[1:]:
        named = names.get(os.path.realpath(os.path.expanduser(value)))
        if named is not None:
            targets.append((value, f"/workspaces/{named}"))
            continue
        base = PurePosixPath(value).name or "root"
        name, suffix = base, 2
        while name in used:
            name, suffix = f"{base}-{suffix}", suffix + 1
        used.add(name)
        targets.append((value, f"/workspaces/{name}"))
    return targets


def gui_config(a):
    if not a.gui:
        return None
    # --nested-containers: the agent has an IPC namespace of its own (runtime.nested_ipc), so its X clients cannot
    # attach Xvfb's System V shared memory; the display offers no MIT-SHM then (they draw through the socket).
    return {"display": GUI_DISPLAY, "screen": a.gui_screen, "vnc": bool(a.gui_vnc),
            **({"no_shm": True} if nested(a) else {})}


def wayland_socket():
    display = os.environ.get("WAYLAND_DISPLAY")
    if not display:
        raise ValueError("--gui-wayland requires WAYLAND_DISPLAY on the host")
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or (f"/run/user/{os.getuid()}"))
    path = Path(display) if display.startswith("/") else runtime / display
    if not path.is_socket():
        raise ValueError(f"Wayland socket not found: {path}")
    if any(c in str(path) for c in (",", "\n", "\r")):
        raise ValueError("Wayland socket path cannot contain commas or control characters")
    return path


# What the agent can do with a folder of the launcher's own that a workspace, mount or --state-dir you chose shows it
# (check_private_dir), by the option that names that folder.
PRIVATE_DIR_RISKS = {
    "--tmux-socket-dir": "connect to the tmux server of your sessions and type into them: commands as you on the host",
    "--mcp-socket-dir": "connect to the MCP servers' sockets of other sandboxes",
    "--mcp-approvals-dir": "answer its own MCP tool calls' questions (approve what it asks for)",
    "--log-dir": "read and rewrite this run's connection log",
    "--gui-vnc": "reach the VNC socket of the sandbox's display (and so its screen and keyboard)",
    "The default log directory (set --log-dir)": "read and rewrite this run's connection log",
    "--browser-profile": "read and change the browser's profile (its logins and cookies)",
}
