# Part 1 of 9 of sandbox/agent_sandbox.py: not a module. agent_sandbox.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of agent_sandbox.py.
def load_helpstyle():
    """helpstyle.py: the layout of every --help of sandbox-ai (loaded only for a help or an error message)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded.install_colour()  # (its pages coloured as they are printed to a terminal; main.py's copy did it)
        loaded = sys.modules.setdefault("sandbox_ai_helpstyle", loaded)
    return loaded


class HelpFormatter:
    """Each option on one line with its short form and its value once ("-w, --workspace DIR[,DIR...]"), under its
    topic, laid out as every --help of sandbox-ai: helpstyle.Formatter, loaded when a help or an error is shown."""

    def __new__(cls, prog):
        return load_helpstyle().Formatter(prog, max_help_position=38)


def group_help(p, agent=None):
    """Sort the options into HELP_GROUPS for --help (parsing is unchanged); options not listed come last. With
    AGENT (its own --help) the features of the other agents follow in a group of their own."""
    listed = {name for _, names in HELP_GROUPS for name in names}
    others = [option for name, option in AGENT_FEATURES.items() if agent and name != agent]
    by_name = {action.option_strings[-1]: action for action in p._actions if action.option_strings}
    general = p._optionals
    for title, names in [*HELP_GROUPS, (OTHER_FEATURES, others)]:
        group = p.add_argument_group(title)
        for name in names:
            if title != OTHER_FEATURES and name in others:
                continue
            action = by_name.get(name)
            if action is not None and action in general._group_actions:
                general._group_actions.remove(action)
                group._group_actions.append(action)
    general.title = "Other options" if any(a.option_strings and a.option_strings[-1] not in listed and
                                           a.help != argparse.SUPPRESS for a in general._group_actions) else None
    p._action_groups.remove(general)
    p._action_groups.append(general)


# Options whose value may name several items, separated by commas and/or whitespace ("pypi.org, *.example.com",
# 10.0.0.5:22,10.0.0.6:22): none of their items can hold a comma or a space (names, addresses, networks, ports).
# Options whose values hold either by meaning stay one value each: --api-key HOST=NAME=SECRET, --allow-http rules
# ('HOST METHODS PATH'), paths and mounts, NAME=VALUE pairs, --profile (a choice; repeat it). One value per option
# everywhere: a second word after it is never another item (it would be the run of `net allow -A x RUN`, and every
# reader of saved option lists - project files, presets, MCP definitions, kept starts, the app, older hosts - takes
# one word per value); quoted, "a b" is the list.
LIST_OPTIONS = ("--allow", "--allow-host", "--allow-domain", "--allow-shared-wildcard", "--allow-tcp", "--allow-udp",
                "--allow-host-port",
                "--no-inspect", "--nameserver", "--vpn-bypass-tcp", "--dns-lists")
LIST_HELP = "one or more, separated by commas or spaces; repeatable"


def list_items(value):
    """The items of one VALUE of a LIST_OPTIONS option: split at commas and whitespace, empty ones (",,") left out,
    each once (the first kept), in their order. [] for a value without any."""
    return list(dict.fromkeys(item for item in re.split(r"[\s,]+", str(value)) if item))


class ScopeOption(argparse.Action):
    """argparse action of --pentest-scope: given more than once, the patterns add up (a preset's target and its domain,
    each its own value); "none" (every host) goes with no pattern."""

    def __call__(self, parser, namespace, values, option_string=None):
        current = getattr(namespace, self.dest, None)
        if current is not None and "none" in (current, values) and current != values:
            raise argparse.ArgumentError(self, "--pentest-scope none (every host) goes with no pattern")
        setattr(namespace, self.dest, values if current in (None, values) else
                ",".join(dict.fromkeys([*current.split(","), *values.split(",")])))


class ListOption(argparse._AppendAction):
    """argparse action of a LIST_OPTIONS option: each item of the value (list_items) appended once, ITEM_TYPE applied
    to each (a bad one names itself); a value without any item is refused."""

    def __init__(self, *args, item_type=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.item_type = item_type

    def __call__(self, parser, namespace, values, option_string=None):
        items = list_items(values)
        if not items:
            raise argparse.ArgumentError(self, "no value (one or more, separated by commas or spaces)")
        current = list(getattr(namespace, self.dest, None) or [])  # (a copy: never the default list itself)
        for item in items:
            if self.item_type is not None:
                try:
                    item = self.item_type(item)
                except (ValueError, TypeError, argparse.ArgumentTypeError) as exc:
                    raise argparse.ArgumentError(self, f"{item!r}: {exc}") from None
            if item not in current:
                current.append(item)
        setattr(namespace, self.dest, current)


class LazyHelpAppend(argparse._AppendAction):
    """action="append" whose help (a function giving the text) is read where it is shown or asked for: an agent's
    --AGENT-enable says its features, from the agent's own module - eleven modules every start loaded for its parser
    (11 ms, 2 MiB held while it ran: performance round 0.2.92 start p2). The same text whenever it is read."""

    @property
    def help(self):
        found = self.__dict__.get("_help_text")
        if callable(found):
            found = self.__dict__["_help_text"] = found()
        return found

    @help.setter
    def help(self, value):
        self.__dict__["_help_text"] = value


class StartParser(argparse.ArgumentParser):
    """The launcher's ArgumentParser: Python 3.14's add_argument formats each help to check it (_check_help) - a
    LazyHelpAppend's is checked where it is shown instead (argparse formats it there)."""

    def _check_help(self, action):
        if not isinstance(action, LazyHelpAppend):
            super()._check_help(action)


def spread_lists(tokens):
    """TOKENS (canonical: long option names, as canonical_options writes them) with each value of a LIST_OPTIONS
    option given as its items, one option each (--allow-host a,b: --allow-host a --allow-host b; --allow-tcp=X,Y:
    --allow-tcp=X --allow-tcp=Y). A value without any item stays as given (the parser refuses it); what follows --
    is the agent's, untouched."""
    actions = option_actions()
    result, index = [], 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if token == "--":
            result += tokens[index - 1:]
            break
        name, equals, value = token.partition("=")
        action = actions.get(name) if token.startswith("--") else None
        if action is None or action.nargs == 0:
            result.append(token)
        elif equals:
            items = list_items(value) if name in LIST_OPTIONS else []
            result += [f"{name}={item}" for item in items] if items else [token]
        elif index < len(tokens):
            value = tokens[index]
            index += 1
            items = list_items(value) if name in LIST_OPTIONS else []
            result += [word for item in items for word in (name, item)] if items else [token, value]
        else:
            result.append(token)
    return result


_OPTION_ACTIONS = None
_SHARED_PARSER = None
_EXPLICIT_PARSER = None
PARSER_LOCK = threading.RLock()


def shared_parser(agent=None):
    """The launcher's one parser for reading a start's options (built once per process: each build took 10 ms, and a
    start built three), its usage line (what an error prints) naming AGENT as build_parser(AGENT)'s does. Parsing is
    the same for every agent; only --help differs (its option groups), which parse_args reads with a parser of its own.
    Whoever reads with it holds PARSER_LOCK and takes no default from it that it then changes (parse_args copies)."""
    global _SHARED_PARSER
    with PARSER_LOCK:
        if _SHARED_PARSER is None:
            _SHARED_PARSER = build_parser()
        _SHARED_PARSER.usage = f"sandbox-ai {agent if agent in AUTH_TARGETS else 'AGENT'} [OPTIONS] [-- AGENT ARGS]"
        return _SHARED_PARSER


def option_actions():
    """{option string: argparse action} of build_parser(), built once: what the code that looks options up by name
    (canonical_options, project files, merging, the modes) reads, never changes (each build took 4 ms, and a start
    looked several times)."""
    global _OPTION_ACTIONS
    if _OPTION_ACTIONS is None:
        _OPTION_ACTIONS = shared_parser()._option_string_actions
    return _OPTION_ACTIONS


def explicit_destinations(argv):
    """The destinations (argparse dest) of the options ARGV (as on the command line, the agent first) gives: a parser
    without defaults, built once, tells the options given from the ones left to their defaults."""
    global _EXPLICIT_PARSER
    with PARSER_LOCK:
        if _EXPLICIT_PARSER is None:
            _EXPLICIT_PARSER = build_parser()
            for action in _EXPLICIT_PARSER._actions:
                action.default = argparse.SUPPRESS
        options = list(argv)
        if "--" in options:
            options = options[:options.index("--")]
        return set(vars(_EXPLICIT_PARSER.parse_args(options)))


def asks_for_help(argv):
    """Whether ARGV holds -h or --help (also joined to other one-letter options: -vh)."""
    return any(word == "--help" or (word.startswith("-") and not word.startswith("--") and "h" in word[1:])
               for word in argv)


def build_parser(agent=None):
    """The launcher's option parser (also used by the wizard to split option lists); AGENT: the one its usage line and
    --help name (parsing is the same)."""
    # No prefix matching: abbreviations must not reach internal or forbidden options.
    agent = agent if agent in AUTH_TARGETS else None
    p = StartParser(prog="sandbox-ai", usage=f"sandbox-ai {agent or 'AGENT'} [OPTIONS] [-- AGENT ARGS]",
                                description=(f"Start {AGENT_TITLES.get(agent, agent)} in a sandbox: " if agent else
                                             "Start a coding agent in a sandbox: ") +
                                "rootless Podman (or Bubblewrap) and Firejail, behind a firewall and a connection "
                                "proxy that asks you before anything new leaves." +
                                ("" if agent else f" AGENT is one of {', '.join(AUTH_TARGETS)}."),
                                epilog=HELP_EPILOG.replace("sandbox-ai AGENT", f"sandbox-ai {agent or 'claude'}"),
                                formatter_class=argparse.HelpFormatter, allow_abbrev=False)
    # (argparse makes a formatter for every add_argument, only to check the metavar against nargs: argparse's own does
    # that as ours would, and helpstyle.py - and what it loads - waits for the help or the error that lays one out)
    add = p.add_argument

    def add_with_short_form(*names, **kwargs):
        return add(*[SHORT_OPTIONS[name] for name in names if name in SHORT_OPTIONS], *names, **kwargs)
    p.add_argument = add_with_short_form
    p.add_argument("agent", choices=AUTH_TARGETS, help=argparse.SUPPRESS)  # named in the usage line
    p.add_argument("--version", action="version", version=f"sandbox-ai {__version__}")
    p.add_argument("--mode-at-least", choices=MODES.NAMES, metavar="MODE",
                   help="A floor for the security mode: MODE where the project file and your defaults choose a laxer "
                        "one, never lower than they (a preset's --mode is one; the app passes it so)")
    p.add_argument("--mode", choices=MODES.NAMES, metavar="MODE",
                   help="Security mode, a preset of the options below; options may only narrow it, in high and "
                        "paranoid one that widens it is refused (default: the project file's \"mode\", else "
                        "\"mode\" in ~/.config/sandbox-ai/defaults.json, else medium; never below the "
                        "administrator's min_mode). " + "; ".join(MODES.summaries()))
    p.add_argument("--backend", choices=list(BACKENDS), default="podman",
                   help="podman (default): a rootless pod from a prebuilt image; bwrap: Bubblewrap with the agent "
                        "installed on the host")
    p.add_argument("--workspace", action="append", metavar="DIR[,DIR...]",
                   help="Host directory at /work (default: current directory); further entries, repeated or "
                        "comma-separated, appear at /workspaces/<name>. A folder of another machine: "
                        "sshfs://[USER@]HOST[:PORT]/PATH, nfs://SERVER/EXPORT[/PATH] or "
                        "smb://[USER@]SERVER/SHARE[/PATH][?secret=NAME], mounted on this host for the run")
    p.add_argument("--workspace-ro", action="store_true", help="Mount every workspace read-only")
    p.add_argument("--hide", action="append", default=[], type=hide_glob, metavar="GLOB",
                   help="Keep the workspace files GLOB matches out of the agent's sight: an empty read-only file "
                        "(or folder) is mounted over each one found at the start (.env, .env.*, *.pem, id_*, "
                        "config/secrets/**; without '/' a name anywhere); a symlink is never hidden, a file Git "
                        "tracks stays in its objects (both said); repeatable")
    # NAME=DIR: the further workspace DIR (a --workspace) at /workspaces/NAME; what `workspace add --name` keeps.
    p.add_argument("--workspace-name", action="append", default=[], metavar="NAME=DIR", help=argparse.SUPPRESS)
    # DIR, a further --workspace, read-only (the others as they are): what a restart for `workspace add --ro` names
    # and a session keeps, so that a restart never mounts it writable (dead-end audit r8, C8-1).
    p.add_argument("--workspace-read-only", action="append", default=[], metavar="DIR", help=argparse.SUPPRESS)
    # The workspaces are exactly as given: a project configuration in the working directory does not take over.
    # Starts the app, the web interface and `resume` build pass it (their working directory is not the project).
    p.add_argument("--workspaces-as-given", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--mount", action="append", default=[], metavar="SRC:DEST:ro|rw",
                   help="Repeatable; DEST under /work, /mnt or /opt; SRC may be a folder of another machine "
                        "(sshfs://..., nfs://..., smb://..., mounted on this host)")
    p.add_argument("--no-checkpoint", action="store_true",
                   help="No checkpoint of the workspaces when this start begins (default: one is taken on the host "
                        "before the agent runs, unless checkpoint_start is false in ~/.config/sandbox-ai/defaults.json;"
                        " sandbox-ai checkpoint restore NAME undoes what the agent did)")
    p.add_argument("--checkpoint-every", type=checkpoint_minutes, default=None, metavar="MINUTES",
                   help="Also a checkpoint every MINUTES while it runs, when something changed (default: "
                        "checkpoint_every of defaults.json, else none; 0: none)")
    p.add_argument("--checkpoint-mounts", action="store_true", default=None,
                   help="The checkpoints hold the rw --mount folders too, not only the workspaces (default: "
                        "checkpoint_mounts of defaults.json)")
    p.add_argument("--device", action="append", default=[], metavar="PATH|usb:VID:PID[:SERIAL]",
                   help="Hand a host device to the agent: a character device under /dev (symlinks such as "
                        "/dev/serial/by-id/... are resolved), one of the directories "
                        + ", ".join("/dev/" + d for d in DEVICE_DIRS) + " (devices plugged in later appear "
                        "there too), or a USB device by its IDs, usb:VENDOR:PRODUCT[:SERIAL] (its nodes, found "
                        "through sysfs; attached again when it is replugged under another node). Device rules of "
                        "the rulesets (--rules) allow, ask about or deny each. Its driver runs in your host's "
                        "kernel, so this weakens isolation; a service on the host reached over the network is "
                        "safer (see below). The agent can "
                        "open it only if your user may without supplementary groups; repeatable")
    p.add_argument("--gpu", choices=GPU_KINDS,
                   help="Hand the GPU to the agent: nvidia (Podman: through CDI, after `sudo nvidia-ctk cdi "
                        "generate --output=/etc/cdi/nvidia.yaml`; bwrap: /dev/nvidia*), dri (Intel/AMD render "
                        "nodes in /dev/dri; Mesa, Vulkan or VA-API come from your own image) or rocm (dri plus "
                        "/dev/kfd). Weakens isolation like --device")
    p.add_argument("--memory", default="8g", metavar="SIZE",
                   help="Memory limit of the sandbox, e.g. 4g or 512m (default: 8g; none: no limit)")
    p.add_argument("--swap", default=None, metavar="SIZE",
                   help="Swap the sandbox may use beside its memory limit, e.g. 2g (default: as much as --memory; 0: "
                        "no swap; none: no limit)")
    p.add_argument("--cpus", default=None, metavar="N",
                   help="CPU limit, e.g. 2 or 1.5 (default: half of this host's CPUs; none: no limit)")
    p.add_argument("--pids", default="4096", metavar="N",
                   help="Limit on processes and threads (default: 4096; none: no limit)")
    p.add_argument("--tmp-size", metavar="SIZE",
                   help="Podman: the size of /tmp and of /var/tmp each, e.g. 6g (default: half the memory limit; files "
                        "there are memory, so each at most half of it)")
    p.add_argument("--preset", metavar="NAME",
                   help="Start from the preset NAME (sandbox-ai presets list): its options, MCP servers, ruleset and "
                        "first task; the command line wins over it. A bridge it proposes is asked about once the "
                        "start runs (said as a command without a terminal)")
    p.add_argument("--preset-value", action="append", default=[], metavar="KEY=VALUE",
                   help="A value the preset asks for (sandbox-ai presets show NAME); repeatable")
    p.add_argument("--profile", action="append", default=[], choices=PROFILES, metavar="NAME",
                   help="Network profile: " + "; ".join(f"{name}: {value['help']}" for name, value in PROFILES.items())
                        + "; repeatable")
    # --allow-net: the documented name (2026-11-24); --allow, its older name, stays an alias everywhere (the last name:
    # option_strings[-1] and canonical_options keep --allow, what every reader of saved options and older hosts know).
    p.add_argument("--allow-net", "--allow", dest="allow", action=ListOption, default=[], metavar="IP_OR_CIDR",
                   help="Every port and protocol of an address or network (IP or CIDR), e.g. a machine of your LAN; "
                        f"--allow is the same (its older name); {LIST_HELP}")
    # Lower case: host names are case-insensitive, EXAMPLE.org and example.org are one host (one pin, one entry).
    p.add_argument("--allow-host", action=ListOption, default=[], metavar="HOST", type=str.lower,
                   help=f"Pin hostname and allow TCP/443; {LIST_HELP}")
    # Exactly --allow-host DOMAIN --allow-host '*.DOMAIN' (expand_domains), with the same checks.
    p.add_argument("--allow-domain", action=ListOption, default=[], metavar="DOMAIN", type=str.lower,
                   help="DOMAIN and every name below it on TCP/443: --allow-host DOMAIN --allow-host '*.DOMAIN' in "
                        "one (*.DOMAIN, .DOMAIN and DOMAIN. name DOMAIN too); refused for a public suffix (co.uk) "
                        f"or a hosting service (github.io); {LIST_HELP}")
    # --allow-host '*.DOMAIN' below a shared service (expand_shared_wildcards), its risk confirmed by giving it so.
    p.add_argument("--allow-shared-wildcard", action=ListOption, default=[], metavar="'*.DOMAIN'", type=str.lower,
                   help="A host wildcard below a shared service where anyone can rent a name (*.blob.core.windows.net, "
                        "*.github.io): the agent could open any server anyone rents there and send data there. Giving "
                        "it here is your confirmation of that risk (--allow-host '*.DOMAIN' asks on a terminal and is "
                        "refused elsewhere). Refused in the modes high and paranoid and where the administrator's "
                        "policy forbids it; a top-level domain (*.com) and a country's public suffix (*.co.uk) are "
                        f"refused always; {LIST_HELP}")
    p.add_argument("--yes", action="store_true",
                   help="Answer the start's own risk question with yes, for scripts: a wildcard below a shared "
                        "service given with --allow-host (as --allow-shared-wildcard)")
    for preset, hosts in PRESETS.items():
        p.add_argument(f"--allow-{preset}", action="append_const", const=preset, dest="presets", default=[],
                       help=f"Host set: allow {', '.join(hosts)} (TCP/443)")
    p.add_argument("--allow-tcp", action=ListOption, default=[], metavar="HOST:PORT",
                   help="Allow one TCP port on one address or name, e.g. a local LLM server; IPv6 as [ADDR]:PORT; a "
                        "NAME:PORT opens every address the name points to, now and later (a private one too: you named "
                        f"it; never loopback or link-local); {LIST_HELP}")
    p.add_argument("--allow-udp", action=ListOption, default=[], metavar="IP:PORT",
                   help="Allow UDP to one port on one address (IP:FIRST-LAST: up to 64 ports), e.g. a target's SNMP "
                        "(161) or nameserver (53): the datagrams go through the connection proxy's UDP relay, which "
                        "records each one (the Connections view); not with Tor or --no-proxy; IPv6 as [ADDR]:PORT; "
                        f"{LIST_HELP}")
    p.add_argument("--allow-host-port", action=ListOption, default=[], metavar="PORT",
                   help="Podman: forward 127.0.0.1:PORT in the sandbox to the same TCP port on the host's loopback, "
                        f"e.g. a local Git server; {LIST_HELP}")
    p.add_argument("--git-token-env", action="append", default=[], metavar="URL=NAME",
                   help="Host variable NAME with an access token for Git over HTTP(S) at URL, e.g. "
                        "https://git.example.org=GITEA_TOKEN or https://github.com=GH_PAT (user as "
                        "http://USER@HOST:PORT); loopback URLs imply --allow-host-port, github.com --allow-github "
                        "and sets GH_TOKEN, other URLs --allow-host; repeatable")
    p.add_argument("--git-token-file", action="append", default=[], metavar="URL=FILE",
                   help="Like --git-token-env, but the token is read from FILE (yours, mode 0600, outside every "
                        "workspace); repeatable")
    p.add_argument("--git-token-secret", action="append", default=[], metavar="URL=SECRET",
                   help="Like --git-token-env, but the token is the secret SECRET of sandbox-ai secrets (your "
                        "keyring); repeatable")
    p.add_argument("--identity", metavar="NAME",
                   help="Work as the identity NAME of sandbox-ai identities: its commit name and address, its Git "
                        "logins instead of sandbox-ai git-logins' and, with --publish, its publish logins; the tokens "
                        "stay in the connection proxy (default: the identity default, your git-logins and "
                        "publish-logins)")
    p.add_argument("--git-logins", choices=("on", "off"), default="on",
                   help="sandbox-ai git-logins in the connection proxy (on, the default): your Git servers' logins are "
                        "added on the wire to Git's requests to them, never handed to the agent; off: without them")
    p.add_argument("--token-proxy", action="store_true",
                   help="Keep the --git-token-* tokens out of the sandbox: the connection proxy adds them to Git "
                        "requests to their HTTPS server; the agent can clone and push but never reads a token")
    p.add_argument("--git-credentials", type=Path, metavar="FILE",
                   help="Logins for Git over HTTP(S) from FILE in git's credential-store format, e.g. "
                        "~/.git-credentials (yours, mode 0600, outside every workspace); each server is reached "
                        "as with --git-token-env, a --git-token-* option for the same server wins; the agent "
                        "can read every login it is given")
    p.add_argument("--git-identity", action="store_true",
                   help="Commit in the sandbox as the host's git user.name and user.email")
    p.add_argument("--privacy-check", choices=["public", "always", "off"], default="public",
                   help="After the run, show what the next push of each writable Git workspace would publish "
                        "that should stay private: of workspaces with a public remote (public, the default), "
                        "of every one (always) or never (off); unless off, the agent's pre-commit hook warns, "
                        "its pre-push hook refuses such a push to a public remote, and the proxy checks what the "
                        "agent publishes through an API (issues, comments, releases, files, packages) the same way")
    p.add_argument("--privacy-rules", type=Path, metavar="DIR",
                   help="Your own rules for the privacy check: DIR/global.rules.toml and DIR/PROJECT.rules.toml "
                        "(or .json), PROJECT being the workspace's directory name; outside every workspace, never "
                        "shown to the agent (default: privacy_rules of your defaults - sandbox-ai defaults set "
                        "privacy_rules DIR -, else ~/.config/sandbox-ai/privacy if it exists)")
    p.add_argument("--privacy-writes", choices=list(PRIVACY_WRITES), default=None,
                   help="Which of the agent's writes (POST, PUT, PATCH, DELETE with a body to a host a push to "
                        "would be checked for) ask you about the privacy check's warnings: every one (every, the "
                        "default: privacy_writes of your defaults, else every) or only those to a forge's or "
                        "registry's publishing endpoints (publish); blocking findings are refused in both; the modes "
                        "high and paranoid hold every")
    p.add_argument("--address-by-name", choices=list(ADDRESS_BY_NAME), default=None,
                   help="A connection to an address nobody released, for a host name released for its port "
                        "(--allow-host, --allow-tcp NAME:PORT, a host set, a wildcard, the provider, a name allowed "
                        "during the run): follow (the default: address_by_name of your defaults, else follow) opens "
                        "every address the name points to - at the start, in the sandbox's DNS answers, in this "
                        "host's lookups - on the ports it was allowed for (a private address only for a name you "
                        "gave yourself), and else as verified; verified lets it pass without a question once the "
                        "name is proven - the server's certificate for that name and the same name as every "
                        "request's Host, or, where TLS stays unopened, the host's own resolver giving the name "
                        "that address; never a private address - ; ask asks about each such address")
    p.add_argument("--no-proxy", action="store_true",
                   help="No connection proxy: connections are neither logged nor opened, Git pushes are checked "
                        "only by the agent's hooks. By default every TCP connection of the agent passes a proxy "
                        "that opens TLS with a CA made for the run, logs each HTTP request with headers and "
                        "bodies (redacted, 64 KiB each) to connections-*.jsonl in the log directory, refuses "
                        "pushes the privacy check stops and SSH except to destinations allowed with --allow or "
                        "--allow-tcp")
    p.add_argument("--ask", choices=["on", "off", "allow"], default="on",
                   help="With the proxy, ask (sandbox-ai approvals, the app, a desktop notification) before a "
                        "connection to a destination the options do not allow, a lookup of a name they do not pin, "
                        "a push with privacy warnings, a request or tool call an ask rule holds, or opening a URL in "
                        "your browser; a request waits up to --ask-timeout for the answer, then fails while its "
                        "question stays open: answered later, it counts for the next try (default: on). off: refuse "
                        "all "
                        "of them without asking. allow: ask nothing and allow every question at once, for the run, "
                        "each recorded (sandbox-ai approvals history, the connection log); what rules deny, the "
                        "privacy check's blocking findings and a canary's alarm are no questions and stay as they "
                        "are")
    p.add_argument("--ask-timeout", type=ask_seconds, default=None, metavar="SECONDS",
                   help=f"How long a request waits for the answer to its question (default: ask_timeout of "
                        f"~/.config/sandbox-ai/defaults.json, else {ASK_TIMEOUT_DEFAULT}; "
                        f"{ASK_TIMEOUT_RANGE[0]}-{ASK_TIMEOUT_RANGE[1]}). Unanswered by then, that try fails and the "
                        "question stays open: answered later, the answer counts for the next try")
    p.add_argument("--allow-http", action="append", default=[], metavar="'HOST METHODS PATH'",
                   help="Allow only matching requests to HOST (or *.DOMAIN): METHODS such as GET,HEAD or *, PATH a "
                        "pattern where * matches within one path segment and ** across them, e.g. "
                        "'api.github.com GET,HEAD /repos/**'; once a host has rules, every other request to it is "
                        "refused; repeatable")
    p.add_argument("--rules", action="append", default=[], type=rules_file, metavar="FILE",
                   help="Allow, ask or deny per HTTP request (host, method, path, query, headers, JSON body) and per "
                        "MCP tool call (tool, arguments): a JSON ruleset outside every workspace, applied with "
                        f"~/.config/sandbox-ai/{RULES_NAME} and the administrator's and the project's rules; each can "
                        "only narrow what the others allow; builtin:NAME is one of sandbox-ai's own (github-persistence, "
                        "destructive, mcp-no-credentials, secret-files: sandbox-ai rules builtin); a ruleset with "
                        "\"mode\": \"audit\" only records what it would decide; repeatable")
    p.add_argument("--canaries", metavar="CATEGORIES",
                   help="Decoy files with tokens made for the run, which no service accepts: credentials (fake "
                        "~/.aws/credentials, gcloud, SSH key, gh, ~/.netrc, ~/.git-credentials) and home "
                        "(a password list, ~/.kube/config), the default; workspace (a .env in each workspace, kept out of Git and "
                        "removed at the end); comma-separated, or all. A read is reported, a token leaving "
                        "(proxy, DNS, push) is refused and stops the sandbox; rulesets' \"canary\" section decides "
                        "(sandbox-ai canaries list RUN); --decide canaries=report reports a token leaving through the "
                        "proxy instead (the pentest presets)")
    p.add_argument("--no-canaries", action="store_const", const="none", dest="canaries",
                   help="Start without canary files (decoy credentials that raise an alarm when the agent opens or "
                        "sends one)")
    p.add_argument("--allow-package", action="append", default=[], metavar="ECOSYSTEM:NAME[@VERSION]",
                   help="The package guard passes this package in this run without asking about its age or a new "
                        "name: npm:left-pad, pypi:requests@2.32.0, crates:serde, go:github.com/x/y@v1.2.3, "
                        "rubygems:rake, nuget:Newtonsoft.Json, maven:GROUP:ARTIFACT, packagist:VENDOR/NAME; "
                        "repeatable. Never a version on the list of known malicious packages. For every run of the "
                        "project: sandbox-ai packages allow")
    p.add_argument("--package-registry", action="append", default=[], metavar="HOST[/PREFIX]=ECOSYSTEM",
                   help="A mirror or a registry of your own the package guard reads as that ecosystem's (npm, pypi, "
                        "crates, go, rubygems, nuget, maven, packagist): nexus.example.org/repository/npm-all=npm - "
                        "below the prefix where the host serves more than packages; repeatable; defaults: "
                        "package_registries. The public registries and their common mirrors are known without it. "
                        "It opens no host (--allow-host does), and the host's TLS has to be inspected (not "
                        "--no-inspect)")
    p.add_argument("--decide", action="append", default=[], type=decide_option, metavar="CATEGORY=VALUE",
                   help="One decision for every question of a kind in this run instead of one answer each: "
                        "CATEGORY is young-packages (a package version younger than the minimum age), new-packages "
                        "(a package whose first release is new, where new names are asked about) or pushes (a push "
                        "or a publishing write the privacy check has warnings about; pushes@HOST: only those to HOST and "
                        "the names below it, such as pushes@github.com, and it wins over pushes for its host); "
                        "VALUE is ask (the default: you "
                        "are asked), allow (passes without a question) or deny (refused without one) - each one "
                        "recorded, with this setting named; repeatable: --decide young-packages=allow --decide "
                        "pushes=deny --decide pushes@github.com=allow; your defaults' \"decide\" is the base. A "
                        "known malicious package is never "
                        "covered; the administrator's policy, rulesets and modes that are stricter stay "
                        "stricter, and the start says so. One question's \"all of this kind\" button or sandbox-ai "
                        "approvals allow|deny ID --all-of-kind sets it during the run. The URL guard's kinds take "
                        "KIND or KIND@HOST (the host the request goes to, or the service) and their own values: "
                        "proxy-requests (a request through a proxy: absolute URL, CONNECT) deny (the default), ask, "
                        "allow-inner (only where the inner host is reachable anyway), allow; embedded-urls (a URL in "
                        "a request) report, ask, block, allow (the default by the mode: reported where its host is "
                        "reachable, asked where not, blocked there in high and paranoid); relays (services that "
                        "fetch any URL) deny, ask, allow; exfil (paste sites, request catchers, tunnels, mining "
                        "pools) deny, ask, allow, allow-oob (the callback services only: interactsh, Burp "
                        "Collaborator); address-names (a new server name or Host header on an address you opened, "
                        "such as --allow-tcp IP:PORT; KIND@ADDRESS) ask (the default), allow (any name passes, "
                        "recorded); parse-safety (a request the proxy cannot read one way only: ambiguous framing, a "
                        "second Host, a fragment ...) on (the default: refused, said why), off (passed on as it came, "
                        "byte for byte: the secret guard, canaries and push check can no longer be sure to see it); "
                        "canaries (a canary token, or a body the proxy cannot search for one, on its way out) block, "
                        "report (passes, reported; the pentest presets) - without it the run's canary decision holds; "
                        "the security test patterns xss, sqli, path-traversal, command-injection, "
                        "destructive-http (DELETE, PUT, PATCH ...) and destructive-sql (DROP, DELETE FROM, UPDATE ...) "
                        "are looked for in a request's content only where a decision names them, and take allow (not "
                        "looked for), report, ask, block, then optionally +except=SUBRULE[:ask] (sqli: destructive-sql; "
                        "command-injection: destructive-commands) and +allow=LABEL,...: --decide "
                        "'sqli@HOST=allow+except=destructive-sql' is SQL injection allowed but no DROP or DELETE; "
                        "test-actions all, none or ssrf,proxy-requests,relays,oob-callback,exfil,xss,sqli,... sets a set "
                        "at once (all: xss, sqli, path-traversal and command-injection as report; not exfil, "
                        "destructive-http, destructive-sql). A security test is never left "
                        "without a way on: every refusal names its decision; sandbox-ai approvals kinds RUN "
                        "KIND@HOST=VALUE changes it in a running sandbox, the app's Security test allowances too")
    p.add_argument("--pentest-profile", metavar="NAME", default=None,
                   help="A pentest profile for the run: a named set of decisions per category with their sub-rules (the "
                        "URL guard's kinds and the attack patterns), a scope, a rate limit per target host and an "
                        "engagement window - the built-in ones (recon-passive, web-app-standard, web-app-aggressive, "
                        "lab-everything, pentest-everything) and your own (sandbox-ai approvals profiles list). It sits "
                        "under your own --decide (those are more specific and win). Everything stays adjustable while it "
                        "runs: sandbox-ai approvals profile RUN, the app's Security test allowances. Also in a project "
                        "file, a preset and your defaults (pentest_profile)")
    p.add_argument("--pentest-all", action="store_true",
                   help="Pentest: everything allowed, no request filtering - the pentest profile pentest-everything "
                        "(every decision allowed) with every restriction of the connection proxy lifted: its rules for "
                        "what a request holds, the secret guard (it reports, never holds), its questions about a request, "
                        "a protocol it cannot read on 80/443 (relayed raw). Which targets the run reaches stays as it is "
                        "(the allow-list, the questions for a new destination). Everything still goes through the proxy "
                        "and its log, each pass recorded (pentest_all). On and off while it runs: sandbox-ai approvals all "
                        "RUN on|off, the app's Security test allowances. Only the administrator's policy holds it back "
                        "(forbid_decide pentest-all)")
    p.add_argument("--pentest-scope", metavar="PATTERNS", default=None, type=pentest_option("scope"), action=ScopeOption,
                   help="The hosts the --pentest-profile applies to, instead of its own: names (example.org: it and the "
                        "names below it), *.example.org (the names below it), addresses, networks (192.0.2.0/24, "
                        "2001:db8::/32), address ranges (192.0.2.5-192.0.2.9), separated by commas, the option given "
                        "more than once adds up; none: every host. Outside it the strict defaults stay")
    p.add_argument("--pentest-rate", metavar="N", default=None, type=pentest_option("rate"),
                   help="At most N requests a second to each target host of the --pentest-profile's scope (a request over "
                        "it is delayed, never dropped silently; the log says so); none: no limit")
    p.add_argument("--pentest-window", metavar="FROM,UNTIL", default=None, type=pentest_option("window"),
                   help="The engagement window of the --pentest-profile: date and time with a timezone, "
                        "2026-12-12T09:00:00+01:00,2026-12-14T18:00:00+01:00 (either may be left empty); outside it the "
                        "profile's allowances are off by themselves, recorded and shown; none: no window")
    p.add_argument("--no-package-guard", action="store_true",
                   help="Without the package guard: the proxy does not judge what npm, pip, cargo and go download "
                        "(known malicious versions refused, versions younger than 14 days and brand-new names asked "
                        "about; sandbox-ai packages). Refused in the modes high and paranoid")
    p.add_argument("--dns-lists", action=ListOption, default=None, metavar="ID",
                   help="The DNS blocklists this run enforces, instead of the ones you ticked (sandbox-ai dns-lists "
                        "catalog): a name on one - or below one - gets no address and no connection, whatever else "
                        f"allows it, and every refusal is recorded and shown; {LIST_HELP}")
    # Internal: the start's own exceptions (`sandbox-ai dns-lists allow`), handed on to its MCP servers (mcp.py)
    p.add_argument("--dns-lists-allow", action="append", default=[], metavar="NAME", type=str.lower,
                   help=argparse.SUPPRESS)
    p.add_argument("--no-dns-lists", action="store_true",
                   help="Without DNS blocklists in this run, whatever you ticked (sandbox-ai dns-lists)")
    p.add_argument("--allow-send", action="append", default=[], metavar="WHAT@HOST",
                   help="The secret guard lets this pass in this run: WHAT - a kind of secret it finds in requests (a "
                        "token shape such as github-token or google-api-key, a value the run was given such as "
                        "env:NAME or git-token:HOST, or * for any) - on its way to HOST (a name, *.DOMAIN, or * for "
                        "any host): github-token@api.example.com, env:API_TOKEN@*.example.com; repeatable. Without "
                        "it such a request is reported (asked about or refused in the modes high and paranoid, which "
                        "refuse a * here). For every run of the project: sandbox-ai secret-guard allow")
    p.add_argument("--telemetry", choices=TelemetryChoices(TELEMETRY_LEVELS), action=TelemetryOption,
                   help="The agents' telemetry is always off, for every agent: no usage statistics, error reports, "
                        "feedback uploads, session sharing, OpenTelemetry exports or update checks (off, the "
                        "default); strict: also no other call that is not the model's (plugin downloads, model "
                        "lists, language servers; the default of --mode paranoid); \"telemetry\" in "
                        "~/.config/sandbox-ai/defaults.json. The former on is ignored, with a note")
    p.add_argument("--no-inspect", action=ListOption, default=[], metavar="HOST",
                   help="Pass TLS to HOST (or *.DOMAIN) through unopened, for programs that do not accept the "
                        f"session CA; only the name is logged, and pushes there are not checked; {LIST_HELP}")
    p.add_argument("--upstream-ca", action="append", default=[], metavar="HOST=FILE",
                   help="Check the certificate of HOST (or *.DOMAIN) against the CA in FILE (a PEM file of yours) as well as "
                        "the system's CAs: for a server with a private CA, so that it is verified for real. The file is "
                        "copied into the proxy's directory, never into the sandbox. Without it a server whose certificate "
                        "the system does not trust is shown to programs with a certificate nothing trusts (curl fails "
                        "like on the server itself, curl -k works) - lift it for a host with --decide "
                        "untrusted-certs@HOST=allow; repeatable; during the run: sandbox-ai net allow RUN --upstream-ca "
                        "HOST=FILE; defaults: upstream_ca")
    p.add_argument("--no-provider-defaults", action="store_true",
                   help="Do not open the agent's own provider hosts; only what other options allow")
    p.add_argument("--frontier", action="store_true", help="Also allow OpenAI and Anthropic API/auth hosts (TCP/443); everything else stays denied")
    p.add_argument("--dangerously-skip-permissions", action="store_true",
                   help="Start the agent without approval prompts; the outer sandbox and egress firewall stay in force")
    p.add_argument("--llm", metavar="NAME[:MODEL[,MODEL...]]",
                   help="Use the LLM server NAME of sandbox-ai llm (Ollama, LM Studio, llama.cpp, vLLM or another "
                        "OpenAI-compatible one, local or remote) with MODEL (default: the endpoint's model): opens "
                        "exactly its address and port and configures the agent for it; its key is added by the "
                        "connection proxy, the agent sees only a placeholder. With --no-provider-defaults the agent "
                        "reaches nothing else. The server's other models can be chosen in the agent (--llm-models). "
                        "NAME:MODEL,MODEL...: exactly these models, the first the agent's")
    p.add_argument("--llm-via", type=int, metavar="PORT",
                   help="--llm's server is reached at 127.0.0.1:PORT of this host instead of its own address: a "
                        "tunnel the machine that started this one made (hosts run HOST --llm-tunnel yes, the app; "
                        "sandbox-ai llm tunnel). The sandbox reaches it as any port of the host's loopback "
                        "(--allow-host-port PORT is added), so its firewall and proxy see it; plain http servers "
                        "only. The administrator's policy can forbid it")
    p.add_argument("--llm-models", metavar="all|MODEL[,MODEL...]",
                   help="The models of --llm's server the agent offers besides its own (OpenCode /models, Qwen Code "
                        "/model, Hermes /model, Goose /model, DSH's web UI, Claude Code /model ID, Codex a profile per "
                        "model): all (the default) every model the server lists at the start, or these; the "
                        "connection proxy refuses requests for the others")
    p.add_argument("--llm-param", action="append", default=[], metavar="KEY=VALUE",
                   help="A sampling parameter of --llm's model for this start, in place of the agent's own value and "
                        "the endpoint's (sandbox-ai llm params lists them: temperature=0.7, top_k=40, "
                        "repeat_penalty=1.1, max_tokens=8192, num_ctx=32768 ...); loop_guard=on|off|N the loop "
                        "guard; applied by the connection proxy to that server's requests only; repeatable")
    p.add_argument("--llm-tools", metavar="all|core|TOOL[,TOOL...]",
                   help="Claude Code's own tools the connection proxy keeps in its requests to --llm's server: core "
                        "(the default) Bash, Read, Edit, Write, Glob, Grep and TodoWrite - the others are what local "
                        "models never used, ~10k tokens per request -, all every tool, core,TOOL,... adds some, "
                        "TOOL,TOOL,... names them exactly; every MCP tool stays. A model profile may set it; this "
                        "wins. A call of a tool left out gets a clear error")
    p.add_argument("--llm-translate", choices=("auto", "always", "never"), metavar="auto|always|never",
                   help="Whether the connection proxy translates the agent's API to --llm's server (this start; the "
                        "endpoint's own setting otherwise: llm add|set --translate): Claude Code's Anthropic Messages "
                        "API and Codex's OpenAI Responses API become Chat Completions, and the answers (streamed too) "
                        "the agent's own again. auto (the default): where the server has no such API of its own "
                        "(Mistral, a plain OpenAI-compatible server), never where it has; always: also where it has "
                        "(its own API works badly); never: the agent speaks the server's own API only")
    p.add_argument("--use-case", metavar="NAME",
                   help="The use case of this start (sandbox-ai llm recommend lists them: coding, sandbox, "
                        "untrusted-input, web-research, code-review, small-jobs, vision ...): with --llm NAME it picks "
                        "the server's model the local-model research found best for it in this agent (what is loaded, "
                        "what fits), and its settings for that model go over the model profile, under yours; a model "
                        "--llm names stays. A model the use case marks unsafe (one that ran a planted command where "
                        "the input is untrusted) is never picked on its own; named by you it starts with a warning. "
                        "Said at the start, with why")
    p.add_argument("--llm-for", action="append", default=[], metavar="AGENT=MODEL|provider",
                   help="In a run with --llm, for an agent --with or --helper: MODEL, the model it uses on the run's "
                        "LLM server (default: the run's own), or provider: that helper uses its own provider instead, "
                        "with its login - asked first on a terminal (without one, or with --yes, it is said and taken: "
                        "your choice); behind Tor or a VPN your account names "
                        "you to that provider. Repeatable")
    p.add_argument("--no-llm-profile", action="store_true",
                   help="Do not apply the model x harness profile of --llm's model in this agent (sandbox-ai llm "
                        "profiles: the local-model research's sampling, context window, turn limit and the "
                        "harness's switches, applied under your own values and said at the start)")
    p.add_argument("--local-config", type=Path, help="OpenCode local-only config: copy privately and disable default cloud access")
    p.add_argument("--offline", action="store_true", help="No outside network, including provider defaults")
    p.add_argument("--egress-all-allow", action="store_true",
                   help="Allow all outbound traffic (implies --dns); inbound stays closed")
    p.add_argument("--dns", action="store_true",
                   help=f"Real DNS via {' and '.join(DEFAULT_NAMESERVERS)} (UDP/TCP 53 to them only)")
    p.add_argument("--nameserver", action=ListOption, default=[], metavar="IP",
                   help=f"Use this resolver instead of the defaults, implies --dns; {LIST_HELP}")
    p.add_argument("--subnet", metavar="CIDR",
                   help="IPv4 network of the default sandbox network (pasta, slirp4netns), a private /8 to /25 such "
                        "as 10.20.0.0/24: the sandbox gets .100, the gateway .2 (default: ~/.config/sandbox-ai/"
                        "defaults.json, the policy, else the host's address with Podman - 10.231.0.0/24 or another "
                        "free one where the run allows an address of this computer, which the sandbox would else "
                        "carry itself -, 10.0.2.0/24 with bwrap)")
    p.add_argument("--subnet6", metavar="CIDR",
                   help="Podman: IPv6 /64 of the default network in fc00::/7, such as fd20::/64: the sandbox gets "
                        "::100, the gateway ::2 (bwrap: slirp4netns always uses fd00::/64)")
    p.add_argument("--network", help="Existing Podman network (default: private rootless pasta)")
    p.add_argument("--ip", help="Static IPv4 address in --network")
    p.add_argument("--ip6", help="Static IPv6 address in --network")
    p.add_argument("--vpn", metavar="PROFILE",
                   help="Podman: put the VPN profile PROFILE in front (sandbox-ai vpn add ...): everything the sandbox "
                        "sends leaves through the tunnel, a kill switch blocks the rest (IPv4 and IPv6), and the "
                        "addresses and DNS seen from outside are checked before the agent starts")
    p.add_argument("--vpn-check", choices=["stop", "warn"], default="stop",
                   help="What a failed VPN check does: stop the start (default) or only warn")
    p.add_argument("--vpn-bypass-host-ports", action="store_true",
                   help="With a Tor profile: let the sandbox reach the host's loopback ports it names (--allow-host-port, "
                        "an --llm server or a Git server on this host) past Tor; whatever listens there reaches the "
                        "internet from your own address. Without it a Tor start refuses them")
    p.add_argument("--vpn-bypass-tcp", action=ListOption, default=[], metavar="ADDRESS:PORT",
                   help="With a Tor profile: reach exactly this IPv4 address and TCP port of your local network past "
                        "Tor (a model server on another machine, --llm); the rest of your network stays closed and "
                        "everything else goes through Tor. The connection proxy still checks it; whatever listens there "
                        f"could reach the internet from your own address; {LIST_HELP}")
    p.add_argument("--image", help="Prebuilt Podman image (default: localhost/<agent>-sandbox:latest); never pulled implicitly")
    p.add_argument("--image-variant", metavar="NAME",
                   help="Your image variant NAME of this agent (sandbox-ai images new NAME --from AGENT): "
                        "localhost/<agent>-sandbox-NAME:latest; a variant only another agent has is made for this "
                        "one too and built at the start")
    p.add_argument("--service", action="append", default=[], metavar="NAME[:KEY=VALUE,...]",
                   help="Podman: run one of your images (sandbox-ai images pull|build-image) as a service beside the "
                        "agent, e.g. db:image=postgres,port=5432,env=POSTGRES_PASSWORD=dev,data=/var/lib/postgresql/data"
                        ": a container in the sandbox's pod, reached at localhost:PORT, started before the agent and "
                        "removed with the run, behind the same firewall, connection proxy, allow-list and kill switch, "
                        "with no capabilities, a read-only root and its own limits. Its image is unchecked (nobody "
                        "reviewed it). Keys: image port ready ready-timeout env secret data keep user read-only memory "
                        "cpus pids device (device=: a device of this host for the service alone, never for the agent; "
                        "sandbox-ai images --help) cap=CAP[+CAP...] (capabilities for the service alone, e.g. NET_RAW; "
                        "the start names what each allows) files=PATH (its files in a folder of the run: sandbox-ai "
                        "service files) cmd=... entrypoint=... (its command, words as a shell splits them, no shell "
                        "runs). sandbox-ai's own, built once with sandbox-ai images build-image "
                        "NAME --builtin NAME and started with their keys by --service NAME: android-emulator (the "
                        "Android emulator with /dev/kvm for itself: adb connect android-emulator:5555), adb (an adb "
                        "server for a USB device: adb:device=usb:VENDOR:PRODUCT), pcap (tcpdump with NET_RAW alone: "
                        "every packet of the sandbox in rotating pcap files, pcap:filter=BPF; the setting pcap_limit). "
                        "Repeatable")
    p.add_argument("--nested-containers", action="store_true",
                   help="Podman: the agent may run containers itself (podman, buildah, unshare -rn): it becomes root "
                        "of a user namespace of its own, with the subordinate IDs of the sandbox but the proxy's and "
                        "Tor's, /dev/fuse and /dev/net/tun, and fewer system calls blocked. What its containers send "
                        "leaves through the sandbox's firewall and connection proxy like its own connections. Weakens "
                        "the isolation: more of your host's kernel is reachable (not in the modes high and paranoid, "
                        "not behind Tor)")
    p.add_argument("--podman-url", metavar="URL", help="Podman service URL, e.g. unix:///example/podman.sock")
    p.add_argument("--binary", metavar="PATH", help="Agent executable (host path with bwrap; image path with podman)")
    p.add_argument("--runtime", action="append", default=[], metavar="DIR", help="bwrap: expose runtime directory read-only at same path")
    p.add_argument("--toolchain", action="append", default=[], metavar="NAME[@VERSION]",
                   help="Mount a build toolchain of your store (sandbox-ai toolchain add NAME: Go, Rust, a JDK, Node, "
                        "Python ... from the signed catalog) read-only at /opt/toolchains/NAME, its commands on the "
                        "agent's PATH, and open the registries it names (as --allow-host; not in the modes high and "
                        "paranoid, which mount it and keep them closed). NAME is the newest in the store, "
                        "NAME@VERSION that version or the newest it starts (jdk@17, python@3.12); one version of a "
                        "toolchain per sandbox. android-sdk (the Android SDK; android-sdk@36, @35) is built on this "
                        "machine from Google's downloads once you accepted their license (sandbox-ai toolchain add "
                        "android-sdk). Repeatable. Into a running sandbox: sandbox-ai toolchain attach RUN NAME")
    p.add_argument("--toolchain-offline", action="store_true",
                   help="Mount the toolchains but keep their package registries (crates.io, Maven Central ...) "
                        "closed: a build uses only the packages the project already has")
    p.add_argument("--copy-auth", action="store_true",
                   help="Copy this agent's JSON credential files; they must exist on the host. A login already "
                        "in a reused sandbox HOME (session, --state-dir) is kept. Without any auth option, the "
                        "host's files are copied automatically when present and the sandbox has none yet")
    p.add_argument("--no-auth", action="store_true", help="Disable automatic copying of host credentials")
    p.add_argument("--claude-connectors", action="store_true",
                   help="Claude Code: its claude.ai connectors (Gmail, Drive, Calendar, Claude Docs, artifacts) on. "
                        "Off by default: their calls bypass sandbox-ai's MCP rules and approvals. While it runs: "
                        "sandbox-ai kits connectors START on")
    p.add_argument("--auth-file", type=Path, help="Copy this JSON file to agent's standard auth path")
    p.add_argument("--auth-from-session", metavar="NAME",
                   help="Copy the login of the session NAME (sandbox-ai list; the same agent, running or with its "
                        "HOME kept) into this sandbox. Subscription logins rotate their refresh tokens: two sandboxes "
                        "refreshing one login outside the central store can log each other out (safer: sandbox-ai "
                        "login AGENT --from-session NAME). A refresh goes back into NAME's kept HOME at the end only "
                        "when NAME does not run then; a running session's HOME is never written")
    p.add_argument("--auth-setup-token", action="store_true",
                   help="Claude Code: log in with the setup token kept by sandbox-ai login claude --setup-token "
                        "(claude setup-token's long-lived OAuth token). The sandbox gets a placeholder as "
                        "CLAUDE_CODE_OAUTH_TOKEN (in its managed settings), the connection proxy puts the token in "
                        "for api.anthropic.com. Claude Code takes it before its login file; a running session: "
                        "sandbox-ai login give NAME claude --setup-token")
    p.add_argument("--login", type=login_name, metavar="NAME",
                   help="Use the named login NAME of the agent (kept with sandbox-ai login AGENT --name NAME; "
                        "default: the unnamed one); its refreshes go back into it. Also \"login\" in the project "
                        "file and the defaults")
    p.add_argument("--import-codex-auth", type=Path, metavar="FILE", help="OpenCode only: import a Codex ChatGPT auth.json as a private OAuth copy")
    p.add_argument("--copy", action="append", default=[], metavar="SRC:HOME_RELATIVE_DEST", help="Copy individual config/credential file; repeatable")
    p.add_argument("--state-dir", type=Path, metavar="DIR", help="Private persistent sandbox home in DIR; default: a HOME kept per start (sandbox-ai resume NAME), with --no-keep deleted after exit")
    p.add_argument("--kit", action="append", default=[], metavar="NAME",
                   help="Also use the kit ~/.local/share/sandbox-ai/kits/NAME/AGENT (skills, agents, commands, "
                        "prompts, memory template, marketplaces.json), else sandbox-ai's built-in kit NAME "
                        "(egm: Claude only); repeatable")
    p.add_argument("--kit-dir", action="append", default=[], metavar="DIR",
                   help="Also use the kit in DIR/AGENT; repeatable")
    p.add_argument("--skip-kit", action="append", default=[], metavar="NAME",
                   help="Leave out one of the kits every start gets: superpowers, security-audit or hallmark; "
                        "repeatable")
    p.add_argument("--no-default-kit", action="store_true",
                   help="Leave out the default kit ~/.local/share/sandbox-ai/home/AGENT, the built-in skill "
                        "sandbox-ai and the kits every start gets (superpowers, security-audit, hallmark)")
    p.add_argument("--no-memory", action="store_true",
                   help="No project memory: the agent's memory file and Claude's auto memory are neither "
                        "loaded nor kept")
    p.add_argument("--no-plugins", action="store_true",
                   help="No plugins from sandbox-ai's plugin store (Claude) or the kits (OpenCode)")
    p.add_argument("--intro", action="store_const", const=True, default=None,
                   help="Tell the agent what its sandbox has (the default): /sandbox/session/INTRO.md lists each "
                        "folder, toolchain, MCP server, service and device with where it is and how to use it - no "
                        "secret, no host path -, and one line where the agent reads its instructions names the file "
                        "(never a file of your repository). Rewritten when something is attached while it runs")
    p.add_argument("--no-intro", action="store_const", const=False, dest="intro",
                   help="Start without the intro: no INTRO.md, no line in the agent's instructions (your default: "
                        "sandbox-ai defaults set agent_intro false; an environment's: SANDBOX_AI_INTRO=0)")
    p.add_argument("--instructions", metavar="NAME|FILE", default=None,
                   help="Instructions the agent is told for every turn: a prompt of your library (sandbox-ai prompts "
                        "list: built-in templates and your own) or a .md/.txt FILE. They are appended to the agent's "
                        "built-in prompt, beside sandbox-ai's own note; a library prompt with replace: true replaces "
                        "the built-in prompt instead where the agent can (Claude Code, Codex, OpenCode, Qwen Code, "
                        "Pi, oh-my-pi, Letta Code for a new agent, DeepSeek Harness its persona; sandbox-ai prompts "
                        "agents) and is appended where it cannot - said at the start. sandbox-ai's own note is "
                        "always added. Also in a project file, a preset and your defaults (instructions)")
    p.add_argument("--prompt", metavar="NAME|TEXT", default=None,
                   help="The first prompt of this start, in the agent's own form (where it is a task it works on "
                        "and, for most agents, stays interactive): a task prompt of your library (sandbox-ai prompts "
                        "list) where NAME names one, else TEXT as it is. Agent arguments after -- win. Not repeated "
                        "when a stopped session resumes. Also in a project file and a preset")
    p.add_argument("--redact-activity", action="store_const", const=True, default=None,
                   help="Redact the records of this start (the connection log, the LLM traffic log, the MCP calls, the "
                        "processes, the Activity timeline): token shapes, values under key names such as api_key or "
                        "session_id, login headers, and the credentials the proxy adds, the secrets of the start and the "
                        "canary tokens, wherever a record holds them. Your default redact_activity; off without it (then "
                        "NO record masks anything: not the connection log, the LLM traffic, the MCP calls, the hooks' record, "
                        "the processes nor the Activity timeline). Questions, safeguard warnings, notifications and what "
                        "the agent is told are redacted either way. Turning "
                        "it on hides more from then on; records already written stay as they were. The recordings of an SSH "
                        "proxy (a key of mode proxy) are never redacted, with it on too")
    p.add_argument("--no-redact-activity", action="store_const", const=False, dest="redact_activity",
                   help="Keep what the agent sent and received in the records of this start (the default; for a "
                        "start of a host whose default redact_activity is true). No record masks anything - the connection log, the LLM "
                        "traffic, the MCP calls, the hooks' record, the processes and the Activity timeline hold the proxy's own "
                        "keys, the start's secrets and the canary tokens as they were; a question, a safeguard warning and what "
                        "the agent is told stay redacted")
    p.add_argument("--env", action="append", default=[], metavar="NAME", help="Pass named host variable to agent only; values never printed")
    p.add_argument("--secret-env", action="append", default=[], metavar="NAME[=SECRET]",
                   help="Give the agent the environment variable NAME with the value of the secret SECRET (default: "
                        "NAME) from sandbox-ai secrets; values never printed; repeatable")
    p.add_argument("--model", metavar="MODEL",
                   help="The agent's model: Claude Code's alias (fable, opus, sonnet, haiku) or full name, Codex's "
                        "model name, OpenCode's provider/model; each agent's known ones: sandbox-ai models (any "
                        "other is passed on as it is; default: the agent's own; with --llm the model comes from --llm "
                        "NAME:MODEL)")
    p.add_argument("--effort", metavar="LEVEL",
                   help="How hard the agent thinks: Claude Code low, medium, high, xhigh, max; Codex none, minimal "
                        "to xhigh, max, ultra (model_reasoning_effort); Hermes none to max; Qwen Code none, low to "
                        "max; Goose off, low to max; OpenHands none, low to xhigh; nanobot none, low to max; Pi and "
                        "oh-my-pi off, minimal to max (their --thinking); Mistral Vibe off, low to max (its --thinking); a known model takes only its own levels (sandbox-ai "
                        "models); OpenCode, OpenCode 2, DSH and Letta Code set it per model in their own "
                        "configuration (refused)")
    p.add_argument("--show-thinking", choices=("on", "off"),
                   help="Show the model's thinking (reasoning) in the agent's terminal: on or off, through the agent's "
                        "own switch (Claude Code showThinkingSummaries, Codex hide_agent_reasoning and "
                        "show_raw_agent_reasoning, OpenCode thinking_mode, OpenCode 2 session.thinking, Hermes "
                        "display.show_reasoning, DSH sandbox-ai's chat, Goose GOOSE_CLI_SHOW_THINKING, Pi "
                        "hideThinkingBlock, oh-my-pi --hide-thinking, Mistral Vibe show_thinking_nodes, nanobot showReasoning); default: the agent's own. Refused for Qwen Code "
                        "(Ctrl+O unfolds its thinking), OpenHands (a click unfolds it), Letta Code (Ctrl+T "
                        "unfolds it) and ZCode (its client shows or folds it itself), which have no such setting")
    p.add_argument("--api-key", action="append", default=[], metavar="HOST=NAME[=SECRET]",
                   help="An API key that stays out of the sandbox: the agent gets the variable NAME with a "
                        "placeholder, the connection proxy puts the secret SECRET (default: NAME) of sandbox-ai "
                        "secrets in its place on the wire, only in a credential header (Authorization, X-API-Key, "
                        "API-Key, PRIVATE-TOKEN, xi-api-key) of an HTTPS request to HOST. Opens HOST (TCP/443); repeatable")
    p.add_argument("--publish", action="append", default=[], metavar="KIND[,KIND]",
                   help="Publish with your logins of sandbox-ai publish-logins (npm, pypi, testpypi, crates, gitlab, "
                        "github): opens that kind's upload and API hosts, gives the agent's tools their usual variables "
                        "with a placeholder, the proxy adds the token on the wire, and every request that publishes is "
                        "asked first; repeatable")
    p.add_argument("--log-dir", type=Path,
                   help="Write egress-denied.jsonl, files.jsonl and the proxy's connections-*.jsonl here (outside "
                        "workspaces; hidden from the agent). Without it the connection log goes to "
                        "~/.local/state/sandbox-ai/logs/PROJECT-HASH and file access is not logged")
    p.add_argument("--log-debug", action="store_true",
                   help="Log more of what is refused: the bodies of refused requests, the TLS ClientHello's "
                        "versions, ciphers and extensions, and the whole process tree and open sockets of the "
                        "process behind a connection (credentials redacted with redact_activity on)")
    p.add_argument("--llm-traffic", choices=RUNTIME.LLM_TRAFFIC_MODES,
                   help="What the LLM traffic log (llm-traffic-*.jsonl in the log directory; sandbox-ai llm traffic) "
                        "records: llm (the default) the requests to --llm's server, all also the agent's cloud "
                        "provider (Anthropic, OpenAI: the whole conversation, after TLS inspection), off nothing; "
                        "credentials redacted with redact_activity on; \"llm_traffic\" in ~/.config/sandbox-ai/defaults.json")
    p.add_argument("--budget", type=budget_usd, metavar="USD",
                   help="The most this run's model requests may cost (priced per token by the connection proxy: "
                        "sandbox-ai spend; not with --no-proxy); at 80 %% you are told, at 100 %% its next request to a "
                        "provider is refused (raise it: sandbox-ai spend raise RUN USD); \"budget\" in the defaults "
                        "file or the project's .sandbox-ai.json")
    p.add_argument("--llm-traffic-limit", type=int, metavar="MIB",
                   help=f"The most one request's record of the LLM traffic log holds, {LLM_TRAFFIC_LIMIT_MIB[0]} to "
                        f"{LLM_TRAFFIC_LIMIT_MIB[1]} MiB (default {RUNTIME.LLM_TRAFFIC_RECORD >> 20}; a larger one is "
                        "shortened and marked truncated); \"llm_traffic_limit\" in the defaults file")
    p.add_argument("--gui", action="store_true", help=f"Virtual X display {GUI_DISPLAY} (Xvfb) for GUI apps and headed browsers")
    p.add_argument("--gui-screen", default="1920x1080x24", metavar="WxHxDEPTH", help="Virtual screen size (default: 1920x1080x24)")
    p.add_argument("--gui-vnc", type=Path, metavar="DIR",
                   help="Implies --gui; serve the display over VNC on the Unix socket DIR/vnc.sock (outside workspaces)")
    p.add_argument("--audio", choices=("virtual",),
                   help="Sound inside the sandbox: virtual starts PulseAudio with a null sink (record what is played: "
                        "text to speech, screen videos with sound); nothing reaches your sound card or microphones. "
                        "Needs PulseAudio in the image (sandbox-ai images recipe media)")
    p.add_argument("--gui-wayland", action="store_true",
                   help="Expose the host's Wayland socket: windows appear on your desktop (weakens isolation)")
    p.add_argument("--browser", nargs="?", const="chromium", choices=("chromium", "firefox", "torbrowser"),
                   metavar="KIND",
                   help="Podman: a browser in its own container beside the agent, on the agent's network (its "
                        "firewall, proxy, approvals, kill switch, VPN or Tor), with a display only the desktop app's "
                        "Browser button shows (VNC on a Unix socket, no TCP): chromium (the default) or firefox; "
                        "build its image once: sandbox-ai build browser. torbrowser: the Tor Project's Tor Browser, "
                        "only with a Tor profile (--vpn), for you alone; it goes straight to Tor's SocksPort, past "
                        "the connection proxy (not inspected); build it once: sandbox-ai build torbrowser")
    p.add_argument("--browser-control", choices=("human", "agent", "both"),
                   help="Who drives --browser: human (the default: you, in the app; the agent cannot reach it), "
                        "agent (the agent, on 127.0.0.1:9222 in the pod: Chromium's DevTools Protocol, Firefox's "
                        "and Tor Browser's WebDriver BiDi with the MCP server sandbox-browser) or both. Tor Browser "
                        "driven by the agent: said what it means (not inspected, settings, recognisable)")
    p.add_argument("--browser-profile", metavar="fresh|session|DIR",
                   help="The --browser's profile: fresh (the default: new at every start, gone with the run), "
                        "session (kept with the session, outside its HOME) or an absolute folder DIR of yours "
                        "(outside workspaces)")
    p.add_argument("--browser-tor-security", choices=("standard", "safer", "safest"),
                   help="Tor Browser's security level (--browser torbrowser): standard, safer (the default: no "
                        "JavaScript JIT, JavaScript only on HTTPS sites, no remote fonts or math) or safest "
                        "(no JavaScript at all); set again at each start of it")
    p.add_argument("--cairn", action="store_true",
                   help="Podman: Cairn's board (a blackboard of facts, intents and hints for several agents) in its "
                        "own container beside the agent, on the agent's network, at http://127.0.0.1:8000 in the pod; "
                        "the sandbox's browser starts on it, and the session's agents are its workers. "
                        "Build its image once: sandbox-ai build cairn")
    p.add_argument("--cairn-workers", dest="cairn_workers_text", metavar="AGENT[=MODEL],...",
                   help="Which of the session's agents work for --cairn: any harness, the lead or --with (default: "
                        "each of them the session has, the best supported first), each with a model of its own if "
                        "given; how far each is supported: sandbox-ai cairn workers")
    p.add_argument("--cairn-origin", metavar="TEXT",
                   help="Cairn's project: what is given, the target and the scope (with --cairn-goal the project is "
                        "made at the start)")
    p.add_argument("--cairn-goal", metavar="TEXT", help="Cairn's project: what counts as done")
    p.add_argument("--cairn-hint", metavar="TEXT", help="Cairn's project: the first hint for its workers")
    p.add_argument("--cairn-board", choices=("fresh", "session"),
                   help="Cairn's database: fresh (the default: new at every start) or session (kept with the session)")
    p.add_argument("--artex", action="store_true",
                   help="Podman: ARTEX (an AI penetration-testing platform, AGPL-3.0) in its own container beside the "
                        "agent, on the agent's network: its targets only what the allow-list opens; its console "
                        "forwarded to this computer's 127.0.0.1 (sandbox-ai artex console: address and password). "
                        "Build its image once: sandbox-ai build artex")
    p.add_argument("--artex-data", choices=("fresh", "session"),
                   help="ARTEX's data (its findings, database, skills): session (the default: kept with the session "
                        "in its Podman volume; deleting the session asks whether it goes too) or fresh (new at every start; the default of a start "
                        "that keeps nothing)")
    p.add_argument("--artex-port", metavar="PORT",
                   help="The port of this computer's 127.0.0.1 that --artex's console is forwarded to (default: 8787, "
                        "or the next free one after it)")
    p.add_argument("--tmux", action="store_const", const=True, default=None,
                   help="Run in tmux inside the sandbox: window 'agent' plus window 'shell' (bash). The default "
                        "whenever stdin and stdout are a terminal and the agent runs interactively; --tmux insists "
                        "(and fails without a terminal)")
    p.add_argument("--no-tmux", action="store_const", const=False, dest="tmux", help="Run the agent without tmux")
    p.add_argument("--mcp", action="append", default=[], metavar="NAME",
                   help="Connect a local MCP server running in its own sandbox; started if not running "
                        "(see sandbox-ai mcp list; built in: demo)")
    p.add_argument("--mcp-limits", action="append", default=[], metavar="NAME:memory=SIZE,cpus=N,pids=N,tmp=SIZE",
                   help="Other limits for the --mcp server NAME in this start (each key optional, KEY=default: the server's own again; the server's own "
                        "are the default, sandbox-ai mcp list): it gets an instance of its own with them, shared with "
                        "the starts that ask for the same; repeatable")
    p.add_argument("--mcp-mount", action="append", default=[], metavar="NAME:TARGET=HOST[:ro|rw]",
                   help="Another host folder for the --mcp image server NAME in this start, at a TARGET its "
                        "definition mounts already (sandbox-ai mcp list), e.g. engram:/data=~/brains/app:rw - one "
                        "memory per project. Never a target it has not, never a read-only one writable; a writable "
                        "folder that is not there is created; none inside a workspace. It gets an instance of its own, "
                        "shared with the starts that give the same folders; HOST default: the definition's folder "
                        "again (/work: an exchange folder of the session, which you have as /mcp/NAME); /work also "
                        "takes exchange, empty (a folder only the server sees) and workspace (this start's project, read-only unless :rw); "
                        "NAME * is every --mcp server whose definition has TARGET (the others are left out; a "
                        "NAME's own word wins; *:TARGET=default takes it back), e.g. *:/work=workspace; repeatable")
    p.add_argument("--mcp-env", action="append", default=[], metavar="NAME:VAR=VALUE|NAME:VAR@SECRET",
                   help="A variable of the --mcp image server NAME for this start: VAR=VALUE a value that is no secret "
                        "(e.g. whatweb:ALLOW_PRIVATE_TARGETS=1; nothing of a secret's shape or name), VAR@SECRET the "
                        "secret SECRET of sandbox-ai secrets; in place of what its definition says of VAR (sandbox-ai "
                        "mcp list). It gets an instance of its own, shared with the starts that give the same; "
                        "repeatable")
    p.add_argument("--mcp-service", action="append", default=[], metavar="NAME:VAR=SERVICE:PORT",
                   help="Link the --mcp image server NAME to the port PORT of the --service SERVICE of this start, and "
                        "nothing else of it: VAR=127.0.0.1:PORT in its container (e.g. "
                        "frida:FRIDA_ADB_SERVER=android-emulator:5039). One link per server, in an instance of this "
                        "run alone; beside it only its released targets (in the mode high the link alone); not in "
                        "the mode paranoid, not behind a VPN; a VAR you set wins")
    p.add_argument("--helper", action="append", default=[], choices=sorted(AUTH_TARGETS), metavar="AGENT",
                   help="Another agent (claude, codex, opencode, opencode2, hermes, dsh, qwen, goose, openhands, nanobot, letta, pi, omp, vibe) as this agent's helper: it runs as an "
                        "MCP server in "
                        "a sandbox of its own (its login, its provider's hosts, kits, rules and hooks) on this run's "
                        "main workspace, and this agent gives it tasks with its tool ask")
    p.add_argument("--ssh-key", action="append", default=[], metavar="NAME",
                   help="An SSH key the agent never sees (sandbox-ai ssh-keys add NAME --secret SECRET --for TARGET): "
                        "by default (mode proxy) an SSH proxy - a container beside the agent that holds the key - and the "
                        "agent's plain ssh, scp, sftp and git reach the key's targets through it, every session recorded "
                        "(typed input and output, commands, files, forwards; not redacted) and open to your watching, typing "
                        "and ending (sandbox-ai ssh-keys sessions); the key's --mode mcp: an MCP server with the tools "
                        "ssh_exec, ssh_upload, ssh_download, ssh_list, ssh_targets and ssh_pin_host (what only reads runs at "
                        "once, the rest is asked); --mode agent: an SSH agent socket. "
                        "Build its image once: sandbox-ai build ssh; repeatable")
    p.add_argument("--session", metavar="NAME",
                   help="A kept, named session (the older form of --name NAME): a stopped one of that name comes back; manage "
                        "with sandbox-ai list|attach|pause|resume|stop|delete")
    p.add_argument("--name", metavar="NAME",
                   help="Name of this start (default: a codename such as brisk-otter-lantern, see --name-style); "
                        "sandbox-ai list shows it, rename changes it, and the other commands take it")
    p.add_argument("--name-style", choices=NAME_STYLES, metavar="STYLE",
                   help="How a start without --name is named: codename (three words such as brisk-otter-lantern) or "
                        "project (AGENT-PROJECT-xxxx); default: \"name_style\" in "
                        "~/.config/sandbox-ai/defaults.json, else codename")
    p.add_argument("--project-name", metavar="NAME",
                   help="The PROJECT part of the names of --name-style project, AGENT-PROJECT-xxxx (default: the "
                        "main workspace's folder name; the project file's \"name\")")
    p.add_argument("--keep", action="store_const", const=True, default=None,
                   help="Keep the sandbox HOME, the options and logs when the start ends, so that sandbox-ai resume "
                        "NAME can bring it back (the default)")
    p.add_argument("--no-keep", action="store_const", const=False, dest="keep",
                   help="Discard the HOME when the start ends: nothing carries over to a next start (suits scripts)")
    # Internal: set by the session supervisor, not meant for direct use.
    p.add_argument("--start-id", help=argparse.SUPPRESS)
    # a stopped session's resume or restart: --prompt (the first prompt, the project file's too) is not given again
    p.add_argument("--no-first-prompt", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--tmux-socket-dir", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--pod-name", help=argparse.SUPPRESS)
    p.add_argument("--mcp-socket-dir", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--helper-of", metavar="NAME", help=argparse.SUPPRESS)  # this MCP server sandbox is helper NAME
    # This start is a member of the team TEAM (team.py gives it every member): a trusted project file made for another
    # agent holds for it all the same, without what is about that agent (member_document).
    p.add_argument("--team-member", metavar="TEAM", help=argparse.SUPPRESS)
    # This MCP server's (or helper's) sandbox reaches the network through the tunnel the run RUN lends it (its start's
    # --vpn: vpn.lends), with no tunnel of its own (mcp.server_network gives it).
    p.add_argument("--vpn-lent-by", metavar="RUN", help=argparse.SUPPRESS)
    # Every agent: the team image holds Claude Code, Codex and OpenCode, the others as its layers (team_image.py).
    p.add_argument("--with", dest="companions", action="extend", default=[], type=companion_list,
                   metavar="AGENT[,AGENT...]",
                   help="Other agents in the same sandbox (any of them; a comma list or repeated), for this agent to call from "
                        "the shell in its one-shot mode (claude -p, codex exec, opencode run, hermes --oneshot, qwen "
                        "--prompt, goose run, ...; the sandbox-ai skill names each): its login, its provider's "
                        "hosts, its managed configuration (MCP servers, telemetry off) and its rules join this run's; "
                        "needs the team image with it (sandbox-ai build team [--with AGENT,...]), which the start "
                        "builds when it is missing. Each also gets a terminal of its own, where you use it "
                        "interactively (sandbox-ai attach NAME --agent AGENT; a tab of its own in the app), unless "
                        "--no-companion-tabs")
    # The user 2026-11-29: "mehrere unterschiedliche agents ... in einer session ... alle separat im terminal
    # bedienen": every agent --with in a terminal of its own (companion_tab_agents) - this switch keeps them to the
    # lead's one-shot calls, as before 0.2.53.
    p.add_argument("--no-companion-tabs", action="store_true",
                   help="The agents --with get no terminal of their own: only the agent calls them, in their one-shot "
                        "mode (as before 0.2.53)")
    p.add_argument("--mcp-approvals-dir", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--hermes-enable", action=LazyHelpAppend, default=[], metavar="FEATURE[,FEATURE...]",
                   help=lambda: load_hermes_module().help_text())
    p.add_argument("--qwen-enable", action=LazyHelpAppend, default=[], metavar="FEATURE[,FEATURE...]",
                   help=lambda: load_qwen_module().help_text())
    p.add_argument("--goose-enable", action=LazyHelpAppend, default=[], metavar="FEATURE[,FEATURE...]",
                   help=lambda: load_goose_module().help_text())
    p.add_argument("--openhands-enable", action=LazyHelpAppend, default=[], metavar="FEATURE[,FEATURE...]",
                   help=lambda: load_openhands_module().help_text())
    p.add_argument("--nanobot-enable", action=LazyHelpAppend, default=[], metavar="FEATURE[,FEATURE...]",
                   help=lambda: load_nanobot_module().help_text())
    p.add_argument("--letta-enable", action=LazyHelpAppend, default=[], metavar="FEATURE[,FEATURE...]",
                   help=lambda: load_letta_module().help_text())
    p.add_argument("--opencode2-enable", action=LazyHelpAppend, default=[], metavar="FEATURE[,FEATURE...]",
                   help=lambda: load_opencode2_module().help_text())
    p.add_argument("--pi-enable", action=LazyHelpAppend, default=[], metavar="FEATURE[,FEATURE...]",
                   help=lambda: load_pi_module().help_text())
    p.add_argument("--omp-enable", action=LazyHelpAppend, default=[], metavar="FEATURE[,FEATURE...]",
                   help=lambda: load_omp_module().help_text())
    p.add_argument("--vibe-enable", action=LazyHelpAppend, default=[], metavar="FEATURE[,FEATURE...]",
                   help=lambda: load_vibe_module().help_text())
    p.add_argument("--zcode-enable", action=LazyHelpAppend, default=[], metavar="FEATURE[,FEATURE...]",
                   help=lambda: load_zcode_module().help_text())
    p.add_argument("--config", type=Path, metavar="FILE",
                   help=f"Project configuration (default: {CONFIG_NAME} in the main workspace, if trusted)")
    p.add_argument("--no-config", action="store_true", help=f"Ignore {CONFIG_NAME}")
    p.add_argument("--take-kept", action="store_true",
                   help="A start that does not read the project file (--no-config, another --config, --last-config) "
                        "takes in what you kept 'always' for the project in it (net allow --keep, Allow always): "
                        "for this start. Without it the start says what is lacking and the options that add it")
    p.add_argument("--no-take-kept", action="store_true",
                   help="Start without what you kept 'always' in the project file this start does not read, "
                        "without saying so (for scripts)")
    # Internal (sandbox-ai resume NAME --last-config): the project file as the kept start's last start read it.
    p.add_argument("--last-config", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--dry-run", action="store_true", help="Print plan; no DNS, auth reads, copies, pods or processes")
    p.add_argument("--fix", action="store_true",
                   help="What this start lacks and sandbox-ai can provide - its image not built, an MCP server not "
                        "added, a toolchain not in the store, an identity - is done first, without asking, then it "
                        "starts (for scripts; on a terminal a start asks: your default fix_questions, all or each). "
                        "Never what the security mode refuses (in high and paranoid nothing unsigned), never a "
                        "command that needs root. Not kept by a session, not allowed in a project configuration")
    p.add_argument("--fix-only", action=ListOption, default=[], metavar="ID",
                   help="As --fix, but exactly these fixes (their ids as --fix-plan names them, image:claude, "
                        f"mcp:jadx); what else the start lacks is refused; {LIST_HELP}")
    p.add_argument("--fix-plan", action="store_true",
                   help="Print as JSON what this start lacks and what would fix each (its commands, how long, "
                        "unsigned or security-relevant, what the security mode does not take); nothing is made or "
                        "started. What the app and the web interface ask about before a start")
    p.add_argument("--probe", action="store_true", help="Verify both sandbox layers and firewall, then exit without agent")
    p.formatter_class = HelpFormatter
    # (--help calls this parser's print_help: helpstyle first, which colours print_help (install_colour), then that -
    # argparse's own, looked up before helpstyle was loaded, printed it without colour: test_cli_colour)
    p.print_help = lambda file=None: (load_helpstyle(), argparse.ArgumentParser.print_help(p, file))[1]
    group_help(p, agent)
    return p


# Options that have a documented name and an older one: {documented: the name every reader of saved options knows}.
# canonical_options writes the older one, so project files, presets, kept starts, MCP definitions, board bundles and
# older hosts read them as before; both are accepted everywhere (argparse: one action, two names).
OPTION_ALIASES = {"--allow-net": "--allow"}


def long_option(action):
    """The long name of an argparse action (its first --option; an alias's: the name OPTION_ALIASES keeps)."""
    name = next((name for name in action.option_strings if name.startswith("--")), action.option_strings[0])
    return OPTION_ALIASES.get(name, name)


def bare_optional(action, tokens, index):
    """Whether ACTION, an option with an optional value (--browser [KIND]), is given without one: TOKENS[INDEX] (the
    next word) is none, an option or "--". Such an option is written --NAME=CONST by canonical_options, so that
    the code that walks options (project files, modes, the app) never takes the next option for its value."""
    return action.nargs == "?" and (index >= len(tokens) or str(tokens[index]).startswith("-"))


def canonical_options(tokens):
    """TOKENS (options as on the command line, up to an optional --) with every short form written as its
    long option, a value attached to a one-letter form (-w/path) split off and bundled flags (-Dn) taken
    apart. Code that looks for options by name (project files, MCP definitions, merging) sees only
    long names; argparse reads both forms the same way."""
    actions = option_actions()
    result, index, value_next = [], 0, False
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if value_next or token == "--":
            result += [token] if value_next else tokens[index - 1:]
            if not value_next:
                break
            value_next = False
            continue
        if token.startswith("--") or not token.startswith("-") or token == "-":
            name = token.split("=", 1)[0]
            if name in OPTION_ALIASES:  # --allow-net X: --allow X (its older name, which every reader knows)
                token = OPTION_ALIASES[name] + token[len(name):]
                name = OPTION_ALIASES[name]
            if name in actions and "=" not in token and bare_optional(actions[name], tokens, index):
                result.append(f"{name}={actions[name].const}")  # --browser alone: --browser=chromium
                continue
            result.append(token)
            value_next = name in actions and actions[name].nargs != 0 and "=" not in token
            continue
        action = actions.get(token)
        if action is not None:  # an exact short form: -w, -gl
            if bare_optional(action, tokens, index):
                result.append(f"{long_option(action)}={action.const}")
                continue
            result.append(long_option(action))
            value_next = action.nargs != 0
            continue
        name, equals, value = token.partition("=")
        if equals and name in actions and actions[name].nargs != 0:  # -w=/dir, -pr=/rules (as argparse reads them)
            result += [long_option(actions[name]), value]
            continue
        expanded, rest = [], token[1:]
        while rest:
            action = actions.get("-" + rest[0])
            if action is None:
                expanded = None
                break
            if action.nargs == 0:
                expanded.append(long_option(action))
                rest = rest[1:]
            elif rest[1:]:
                expanded += [long_option(action), rest[1:]]
                rest = ""
            else:  # -Dw DIR: the bundle's last option takes the next word
                expanded.append(long_option(action))
                value_next, rest = True, ""
        result += [token] if expanded is None else expanded
    return spread_lists(result)


def logical_cwd():
    """The working directory as the shell names it ($PWD, symlinks kept), so that a symlink on the way is seen."""
    pwd = os.environ.get("PWD", "")
    cwd = os.getcwd()
    try:
        if os.path.isabs(pwd) and os.path.samefile(pwd, cwd):
            return os.path.normpath(pwd)
    except OSError:
        pass
    return cwd


BACKENDS = ("podman", "bwrap")
POLICY_FILE = CONFIGIO.POLICY_FILE
DECIDE_FORBIDDABLE = ("proxy-requests", "embedded-urls", "relays", "exfil", "untrusted-certs", "revocation",
                      "address-names", "parse-safety", "canaries", *RUNTIME.ATTACK_CATEGORIES, "test-actions",
                      RUNTIME.PENTEST_ALL)  # policy forbid_decide (pentest-all: --pentest-all, a profile's "all")
POLICY_KEYS = {"version", "forbid", "backends", "max_approval_scope", "allow_within", "allow_hosts", "mcp_network",
               "subnet", "subnet6", "subnet_within", "require_vpn", "require_signed_updates", "message", "rules",
               "min_mode", "require_canaries", "forbid_keep", "lsm", "forbid_shared_wildcards", "mcp_auto_update",
               "forbid_decide"}
APPROVAL_SCOPES = ("once", "run", "always")


def load_policy(path=None):
    """The administrator's policy ({} without one): options nobody may use, allowed backends, the widest
    approval scope. Only a file root owns and only root can change counts: a policy the user could edit
    would not be one. A broken or unsafe policy file stops every start (fail closed)."""
    path = Path(path or POLICY_FILE)
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise ValueError(f"Policy {path}: {exc.strerror}") from None
    for item, label in ((info, str(path)), (os.stat(path.parent), str(path.parent))):
        if item.st_uid != 0 or item.st_mode & 0o022:
            raise ValueError(f"Policy {label} must be owned by root and writable by root only")
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"Policy {path} must be a regular file")
    try:
        policy = json.loads(path.read_text())
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError(f"Policy {path} is not valid JSON: {exc}") from None
    if not isinstance(policy, dict) or policy.get("version") != 1 or set(policy) - POLICY_KEYS:
        raise ValueError(f"Policy {path}: version 1 with the keys {sorted(POLICY_KEYS)}")
    forbid, backends = policy.get("forbid", []), policy.get("backends", list(BACKENDS))
    if not isinstance(forbid, list) or not all(isinstance(v, str) and v.startswith("--") for v in forbid):
        raise ValueError(f"Policy {path}: forbid is a list of options such as \"--no-proxy\" or \"--ask=off\"")
    if not isinstance(backends, list) or not backends or set(backends) - set(BACKENDS):
        raise ValueError(f"Policy {path}: backends is a non-empty list of {list(BACKENDS)}")
    if policy.get("max_approval_scope", "always") not in APPROVAL_SCOPES:
        raise ValueError(f"Policy {path}: max_approval_scope is one of {list(APPROVAL_SCOPES)}")
    if "min_mode" in policy:
        MODES.check_name(policy["min_mode"], f"Policy {path}: min_mode")
    names = policy.get("allow_hosts", [])
    if not isinstance(names, list) or not all(isinstance(n, str) and re.fullmatch(r"(\*\.)?[a-z0-9.-]{1,253}", n)
                                              for n in names):
        raise ValueError(f"Policy {path}: allow_hosts is a list of host names or *.DOMAIN")
    # (offline and egress-all: the MCP networks' names now; none and full, their older ones, are what is stored)
    network = policy.get("mcp_network", "full")
    network = {"offline": "none", "egress-all": "full"}.get(network, network) if isinstance(network, str) else network
    if network not in ("none", "full"):
        raise ValueError(f"Policy {path}: mcp_network is offline or egress-all (none and full are their older names)")
    if "mcp_network" in policy:
        policy["mcp_network"] = network
    if not load_vpn_module().policy_value_ok(policy.get("require_vpn", False)):
        raise ValueError(f"Policy {path}: require_vpn is true, false or a list of VPN profile names")
    if not load_canary_module().check_policy_value(policy.get("require_canaries", False)):
        raise ValueError(f"Policy {path}: require_canaries is true, false or a list of canary categories "
                         "(credentials, home, workspace)")
    if not isinstance(policy.get("forbid_shared_wildcards", False), bool):
        raise ValueError(f"Policy {path}: forbid_shared_wildcards is true or false (no host wildcard below a shared "
                         "service such as *.blob.core.windows.net, confirmed or not)")
    if not isinstance(policy.get("mcp_auto_update", True), bool):
        raise ValueError(f"Policy {path}: mcp_auto_update is true or false (false: a start never updates an MCP server "
                         "to the image its catalog pins; sandbox-ai mcp update does, asked)")
    if not isinstance(policy.get("forbid_keep", False), bool):
        raise ValueError(f"Policy {path}: forbid_keep is true or false (every start discards its HOME at the end)")
    if "forbid_decide" in policy and not (isinstance(policy["forbid_decide"], list) and all(
            isinstance(kind, str) and kind in DECIDE_FORBIDDABLE for kind in policy["forbid_decide"])):
        raise ValueError(f"Policy {path}: forbid_decide is a list of {', '.join(DECIDE_FORBIDDABLE)}: the kinds of "
                         "decision (--decide) nobody may loosen - no allowing of proxy requests, URLs in requests, "
                         "relay services or exfiltration services (test-actions: no test-actions setting at all)")
    if "lsm" in policy and not lsm_value_ok(policy["lsm"]):
        raise ValueError(f"Policy {path}: lsm is {{\"apparmor\": \"PROFILE\"}} or {{\"selinux\": \"TYPE\"}}: the "
                         "confinement every sandbox's container is started in (a profile loaded on this host, a type "
                         "of its SELinux policy)")
    if not isinstance(policy.get("require_signed_updates", False), bool):
        raise ValueError(f"Policy {path}: require_signed_updates is true or false (install.sh, sandbox-ai update)")
    within = policy.get("allow_within")
    if within is not None:
        try:
            if not isinstance(within, list):
                raise TypeError
            [ipaddress.ip_network(n, strict=False) for n in within]
        except (TypeError, ValueError):
            raise ValueError(f"Policy {path}: allow_within is a list of networks such as \"10.0.0.0/8\"") from None
    for key, version in (("subnet", 4), ("subnet6", 6)):
        if key in policy:
            try:
                parse_subnet(policy[key], version, key)
            except ValueError as exc:
                raise ValueError(f"Policy {path}: {exc}") from None
    ceiling = policy.get("subnet_within")
    if ceiling is not None:
        try:
            if not isinstance(ceiling, list) or not ceiling or not all(isinstance(n, str) for n in ceiling):
                raise TypeError
            ceiling = [ipaddress.ip_network(n, strict=False) for n in ceiling]
        except (TypeError, ValueError):
            raise ValueError(f"Policy {path}: subnet_within is a list of networks such as \"10.200.0.0/16\"") from None
        for key, version in (("subnet", 4), ("subnet6", 6)):
            limits = [n for n in ceiling if n.version == version]
            # Without a default inside, Podman would take the host's address, which no ceiling holds.
            if limits and key not in policy:
                raise ValueError(f"Policy {path}: subnet_within with IPv{version} networks needs {key}, the "
                                 "default inside them")
            if limits and not any(ipaddress.ip_network(policy[key]).subnet_of(n) for n in limits):
                raise ValueError(f"Policy {path}: {key} {policy[key]} lies outside subnet_within")
    known = option_actions()
    for value in forbid:
        if value.split("=", 1)[0] not in known:
            raise ValueError(f"Policy {path}: unknown option {value}")
    if "rules" in policy:
        try:
            RUNTIME.Ruleset.validated(policy["rules"], f"Policy {path}: rules")
        except RUNTIME.RuleError as exc:
            raise ValueError(str(exc)) from None
    return policy


def check_policy(a, policy, path=None):
    """Refuse what the policy forbids, however it was chosen: on the command line, in a trusted project file,
    through a profile (--profile sets --egress-all-allow, for example) or a short form."""
    a.max_approval_scope = policy.get("max_approval_scope", "always")
    a.policy_approval_scope = a.max_approval_scope  # (the policy's own: max_approval_scope also holds the mode's)
    a.policy = {}
    a.policy_rules = policy.get("rules")  # the first ruleset of every run (see load_rulesets)
    a.require_canaries = policy.get("require_canaries")  # canary.categories() applies it
    a.forbid_keep = policy.get("forbid_keep") is True
    a.policy_mcp_auto_update = policy.get("mcp_auto_update")  # mcp_auto_update_on(): false turns the start's update off
    a.policy_lsm = policy.get("lsm")  # lsm_options, isolation_config: the supervisor refuses to run without it
    if not policy:
        return
    note = f" ({policy['message']})" if isinstance(policy.get("message"), str) else ""
    where = path or POLICY_FILE
    if a.forbid_keep and a.session is not None and not (a.tmux_socket_dir or a.mcp_socket_dir):
        raise ValueError(f"--session keeps the sandbox HOME, which the administrator's policy forbids (forbid_keep in "
                         f"{where}){note}; start without --session (--name NAME names the start): its HOME is "
                         "discarded at the end")
    # A HOME of your own outlives the run just as well (sandbox-ai's own sandboxes, a session's supervisor and
    # an MCP server, get theirs from it: not chosen by anyone).
    if a.forbid_keep and a.state_dir and not (a.tmux_socket_dir or a.mcp_socket_dir):
        raise ValueError(f"--state-dir keeps the sandbox HOME beyond the run, which the administrator's policy forbids "
                         f"(forbid_keep in {where}){note}; start without it: the HOME is discarded at the end")
    actions = option_actions()
    for entry in policy.get("forbid", []):
        option, _, wanted = entry.partition("=")
        action = actions[option]
        value = getattr(a, action.dest, None)
        if wanted:
            used = (wanted in [str(v) for v in value]) if isinstance(value, list) else str(value) == wanted
        elif option == "--dns":
            # --nameserver and --egress-all-allow imply it: DNS leaves either way.
            used = bool(a.dns or a.nameserver or a.egress_all_allow)
        elif option == "--image":
            # parse_args fills in the default image (the team image with --with); only another one counts (a
            # variant is another one).
            held = team_image_agents(value) if companions(a) else None
            used = value != f"localhost/{a.agent}-sandbox:latest" and not (held and set(team(a)) <= set(held))
        elif option == "--mcp":
            used = bool(a.mcp or a.helper or a.ssh_key)  # a helper is an MCP server with its agent's network, an SSH key's too
        elif action.nargs == 0 and isinstance(value, list):
            # --allow-pypi, --allow-github ...: one shared list, each option adds its own value.
            used = action.const in value
        elif action.nargs == 0:
            # store_true, and store_const such as --no-tmux (False, against the default None).
            used = value == action.const and value != action.default
        else:
            used = value not in (None, [], action.default)
        if used:
            origin = getattr(a, "vpn_origin", None) if action.dest == "vpn" else None  # --llm's VPN (llm.py)
            # Not chosen by the options, while the security mode added some: the mode's (modes.py).
            by_mode = bool(getattr(a, "mode_options", [])) and action.dest not in getattr(a, "mode_given", [])
            raise ValueError(f"{entry} is not allowed by the administrator's policy ({where}){note}"
                             + (f"; {origin} is reached through it" if origin else "")
                             + (f"; the security mode {a.mode} ({a.mode_origin}) sets it, choose a stricter one "
                                "with --mode" if by_mode else ""))
    if a.backend not in policy.get("backends", list(BACKENDS)):
        raise ValueError(f"The backend {a.backend} is not allowed by the administrator's policy ({where}){note}")
    if policy.get("require_vpn"):
        load_vpn_module().check_policy(a, policy, f" ({where}){note}")
    a.policy = {key: policy[key] for key in ("forbid", "allow_within", "allow_hosts", "forbid_decide") if key in policy}
    for key, value in (getattr(a, "decide_settings", None) or {}).items():  # --decide that loosens what the policy holds
        held = RUNTIME.decide_forbidden(policy.get("forbid_decide", []), key, value)
        if held:
            raise ValueError(f"--decide {key}={value} is not allowed by the administrator's policy ({where}){note}: "
                             f"forbid_decide holds back loosening {held} (a stricter value is still yours)")
    profile = getattr(a, "pentest_profile_doc", None)  # a pentest profile that loosens what the policy holds
    if profile and profile.get("all") and RUNTIME.PENTEST_ALL in policy.get("forbid_decide", []):
        raise ValueError(f"--pentest-profile {profile['name']} (--pentest-all) lifts every restriction of the connection "
                         f"proxy, which the administrator's policy forbids ({where}){note}: forbid_decide holds back "
                         "pentest-all (a profile without it is still yours: web-app-aggressive, your own)")
    for key, value in (profile["decide"] if profile else {}).items():
        held = RUNTIME.decide_forbidden(policy.get("forbid_decide", []), key, value)
        if held:
            raise ValueError(f"--pentest-profile {profile['name']} sets {key}={value}, which is not allowed by the "
                             f"administrator's policy ({where}){note}: forbid_decide holds back loosening {held} (a "
                             "stricter profile is still yours)")
    if policy.get("forbid_shared_wildcards") is True or "--allow-shared-wildcard" in policy.get("forbid", []):
        # Every way to one: --allow-shared-wildcard, --allow-host '*.DOMAIN' with its question or --yes, a project
        # file, and `sandbox-ai net allow` (the supervisor holds it as the forbidden --allow-shared-wildcard).
        for host in dict.fromkeys(h for h in a.allow_host if h.startswith("*.")):
            try:
                shared = RUNTIME.shared_wildcard(host)
            except ValueError:
                continue  # validate() says why
            if shared:
                raise ValueError(f"--allow-host {host} reaches {shared}, a shared service where anyone can rent a "
                                 "name, which the administrator's policy forbids (forbid_shared_wildcards in "
                                 f"{where}){note}; give the hosts by name instead")
        a.policy["forbid"] = sorted({*a.policy.get("forbid", []), "--allow-shared-wildcard"})
    check_ceiling(a, f" ({where}){note}")
    # After the forbid check: the policy's own default is no choice of the user's.
    apply_subnet_defaults(a, policy, f"the administrator's policy {where}")
    check_subnet_ceiling(a, policy, f" ({where}){note}")


def check_subnet_ceiling(a, policy, where=""):
    """The sandbox's own network lies inside the policy's subnet_within, for each IP version it names: a chosen
    --subnet/--subnet6, else what the backend uses (slirp4netns: 10.0.2.0/24 and always fd00::/64; pasta: the
    host's address, which is refused). --network leaves it to the Podman network (forbid --network for that)."""
    ceiling = policy.get("subnet_within")
    if ceiling is None or a.offline or a.network:
        return
    limits = [ipaddress.ip_network(n, strict=False) for n in ceiling]
    for key, version in (("subnet", 4), ("subnet6", 6)):
        mine = [n for n in limits if n.version == version]
        if not mine:
            continue
        bwrap = SLIRP_SUBNETS[version == 6] if a.backend == "bwrap" else None
        value = bwrap if version == 6 and bwrap else getattr(a, key) or bwrap
        if value is None:
            raise ValueError(f"The administrator's policy keeps the sandbox's own IPv{version} network inside "
                             f"{', '.join(map(str, mine))}; choose one with --{key}{where}")
        label = subnet_label(a, key) if value == getattr(a, key) else f"slirp4netns's {value}"
        net = parse_subnet(value, version, label)
        if not any(net.subnet_of(n) for n in mine):
            raise ValueError(f"{label} lies outside the networks the administrator's policy allows for the "
                             f"sandbox's own network (subnet_within: {', '.join(map(str, mine))}){where}")


def within_ceiling(a, network=None, host=None):
    """NETWORK (an address or CIDR) or HOST (a name) lies inside the administrator's ceiling (allow_within for
    addresses, allow_hosts for names), or there is no ceiling."""
    policy = getattr(a, "policy", {}) or {}
    if policy.get("allow_within") is None:
        return True
    if host is not None:
        return any(host == name or (name.startswith("*.") and host.endswith(name[1:])) for name in
                   policy.get("allow_hosts", []))
    network = ipaddress.ip_network(network, strict=False)
    return any(network.version == limit.version and network.subnet_of(limit)
               for limit in map(lambda n: ipaddress.ip_network(n, strict=False), policy["allow_within"]))


def check_ceiling(a, where=""):
    """Every way of widening at the start stays inside the ceiling: --allow, --allow-tcp, named hosts (--allow-host,
    presets, --frontier; the agent's own provider is always reachable), DNS to outside resolvers (data leaves
    through any of them), host ports (127.0.0.1), and --egress-all-allow."""
    if (getattr(a, "policy", {}) or {}).get("allow_within") is None:
        return
    if a.egress_all_allow:
        raise ValueError(f"--egress-all-allow reaches beyond the administrator's networks{where}")
    wanted = [str(ipaddress.ip_network(n, strict=False)) for n in a.allow]
    wanted += [address for address, _ in tcp_targets(a)]
    wanted += ["127.0.0.1"] if a.allow_host_port else []
    wanted += nameservers(a)
    for network in wanted:
        if not within_ceiling(a, network=network):
            raise ValueError(f"{network} lies outside the networks the administrator's policy allows{where}")
    own = set(PROVIDERS.get(a.agent, []))
    names = list(a.allow_host) + [h for preset in a.presets for h in PRESETS[preset]] + (FRONTIER if a.frontier else [])
    for host in dict.fromkeys(names):
        if host not in own and not within_ceiling(a, host=host):
            raise ValueError(f"{host} is not among the hosts the administrator's policy allows (allow_hosts){where}")


OBSOLETE_TOR_VARIANT = "tor"  # the variant of the gone recipe tor: not needed, Tor is the VPN


def check_image_variant(a):
    """--image-variant names a variant of this agent from sandbox-ai images (it fixes the image's name only:
    nothing is read from the variant at the start), for Podman, and replaces --image."""
    if not a.image_variant:
        return
    spec = importlib.util.spec_from_file_location("images_for_launcher", Path(__file__).resolve().parent / "images.py")
    images = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(images)
    own = f"localhost/{a.agent}-sandbox:latest"
    named = f"localhost/{a.agent}-sandbox-{a.image_variant}:latest"
    if a.image_variant == OBSOLETE_TOR_VARIANT and (a.image_variant, a.agent) not in images.variants():
        # The recipe tor (Tor Browser, torsocks in the agent's image) is gone since 0.1.95: Tor is the VPN beside the
        # agent. A preset or board made with another agent's variant tor starts this agent's own image.
        print(f"agent-sandbox: --image-variant tor: no variant tor of {a.agent}; not needed - Tor is the VPN (--vpn), "
              f"so this start uses the agent's own image {own}", file=sys.stderr)
        a.image_variant = None
        if a.image == named:
            a.image = own
        return
    before = {name for name, agent in images.variants() if agent == a.agent}
    try:
        wanted = images.variant_image(a.agent, a.image_variant, adopt=True)
    except ValueError as exc:
        if not images.valid_name(a.image_variant) or a.backend != "podman":
            raise
        # A variant that is not there: one sandbox-ai has a recipe for is made from it and built (offered); another
        # is yours to define (what goes into it is your choice).
        name, lacking = a.image_variant, f"the image variant {a.image_variant} of {a.agent} is not there"
        target = images.shown_target(name, a.agent, images.variants() + [(name, a.agent)])
        if name in images.all_recipes():
            item = FIXES.fix("variant", name, lacking, "make it from its recipe and build it",
                             [["sandbox-ai", "images", "recipe", name, "--from", a.agent],
                              images.build_command(target).split()], duration="some minutes")
        else:
            item = FIXES.fix("variant", name, lacking, "define it, then build it",
                             [["sandbox-ai", "images", "new", name, "--from", a.agent],
                              images.build_command(target).split()],
                             manual="sandbox-ai has no recipe of that name: what goes into the variant is yours to "
                                    "say (sandbox-ai images --help)")
        raise FIXES.Missing(str(exc), [item]) from None
    if a.image_variant not in before:
        print(f"agent-sandbox: made the variant {a.image_variant} of {a.agent} from "
              f"{images.adopted_from(a.image_variant, a.agent)}'s (the same packages and files; its image is built "
              "at the start)", file=sys.stderr)
    if a.image != wanted:
        raise ValueError("--image and --image-variant exclude each other")
    if a.backend != "podman":
        raise ValueError("--image-variant applies only to the Podman backend")
    # A variant on a base image of yours (sandbox-ai images new NAME --base IMAGE): said at every start, unchecked.
    a.image_base = images.base_summary(f"{a.image_variant}@{a.agent}")


def variant_base(a):
    """The name of your image (sandbox-ai images pull|build-image) that --image-variant's variant is built on, or None
    (no variant, or one on the agent's own base). Read from the variant's file only: nothing is checked here."""
    name = getattr(a, "image_variant", None)
    if not name or not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,29}", str(name)):
        return None
    root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "images"
    # The agent's own variant of that name (images.variant_dir); one of before 0.1.95's fixes where it was left.
    path = root / "variants" / str(a.agent) / name / "image.json"
    if not path.exists() and not path.is_symlink():
        path = root / name / "image.json"
    try:
        document = json.loads(read_config_bytes(path, CONFIG_LIMIT))
    except (OSError, ValueError, RecursionError):
        return None
    base = document.get("base") if isinstance(document, dict) else None
    return base if isinstance(base, str) and base else None


def load_services_module():
    """services.py: your images from registries and Containerfiles, and the services (--service) of a start."""
    def load():
        spec = importlib.util.spec_from_file_location("sandbox_services", HERE / "services.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return once_per_run("services", load)  # (once per run: a start asked for it four times)


def load_browser_module():
    """browser.py: the sandbox's own browser (--browser), a container of sandbox-ai's browser image in the pod."""
    def load():
        spec = importlib.util.spec_from_file_location("sandbox_browser", HERE / "browser.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return once_per_run("browser", load)  # (once per run: a start asked for it four times)


_toolchains_module = None


def load_toolchains_module():
    """toolchains.py: build toolchains mounted read-only at /opt/toolchains/NAME (--toolchain, sandbox-ai toolchain)."""
    global _toolchains_module
    if _toolchains_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_toolchains", HERE / "toolchains.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _toolchains_module = module
    return _toolchains_module


def own_image(a):
    """The run's image is one of sandbox-ai's own (Debian bookworm, what a toolchain's needs are checked against): not
    an image you named (--image) and not a variant built on a base image of yours."""
    image = str(getattr(a, "image", "") or "")
    return bool(re.fullmatch(r"localhost/[a-z0-9-]+-sandbox(?:-[a-z0-9_.-]+)?:latest", image)) and \
        not variant_base(a)


def plan_toolchains(a):
    """--toolchain: a.toolchain_plan (toolchains.start_plan: the installed entries, checked against what this backend
    runs them on), and the registries they name join --allow-host and the --allow-PRESET options - not in the modes
    high and paranoid, which refuse every option that opens a host (the toolchains are mounted, their registries stay
    closed, said in a note), and not with --toolchain-offline or --offline. The notes to say."""
    a.toolchain_plan = None
    if not getattr(a, "toolchain", None):
        return []
    if a.podman_url:
        # (the two ways, one question - this host's Podman, or the start without its toolchains; dead-end R24: it was
        # only refused)
        said = ("--toolchain mounts a folder of this host's store, which another Podman service (--podman-url) does "
                "not have")
        raise FIXES.Missing(said, [
            without_options_fix(a, {"--podman-url": 1}, said, "toolchain-podman-url",
                                title="start it on this host's Podman instead (without --podman-url)"),
            without_options_fix(a, {"--toolchain": None}, said, "toolchain-podman-url",
                                title="start it on that Podman service without the toolchains")])
    try:
        plan = load_toolchains_module().start_plan(
            a.toolchain, a.backend, own_image=own_image(a), strict=strict_mode(a),
            offline=bool(getattr(a, "toolchain_offline", False) or a.offline), mode=getattr(a, "mode", None),
            presets=tuple(PRESETS), policy_refuses=lambda kind, value: policy_refuses_registry(a, kind, value),
            probe=toolchain_image_probe(a))
    except ValueError as exc:
        # What the agent's image or this host lacks for it: offered - the image extended with the Debian packages
        # that bring the libraries, then built; Podman instead of Bubblewrap - never only refused (dead-end R05).
        if getattr(exc, "libraries", ()):
            fixes = toolchain_image_fixes(a, exc.libraries)
            if fixes:
                raise FIXES.Missing(str(exc), fixes) from None
        if getattr(exc, "podman", False) and not getattr(a, "probe", False) and (
                shutil.which("podman") or sys.platform.startswith("linux")):
            # (Podman not installed here: installed first, then the start with it - dead-end R14, it was only
            # "use Podman")
            raise FIXES.Missing(str(exc), [*([] if shutil.which("podman") else [FIXES.tool_fix(
                ["podman"], "Podman, which runs it in sandbox-ai's own image, is not installed on this host")]),
                FIXES.fix("option", "backend-podman", str(exc), "start it with Podman instead: its image has what it "
                          "needs", options={"add": ["--backend", "podman"], "remove": ["--backend"]})]) from None
        # One that is not in the store: offered to be added from the signed catalog (fixes.py), not only refused.
        toolchains = load_toolchains_module()
        lacking = toolchains.missing(a.toolchain)
        if not lacking:
            raise
        # One the signed catalog has not for this machine (pyside6 on an arm64 Mac, a name it does not have): said
        # as that, never an add that can only fail (audit 3 G17, audit 5 F3). Offline: offered, the add says it.
        offline = bool(getattr(a, "toolchain_offline", False) or a.offline)
        refused = {} if offline else dict(toolchains.catalog_refuses(lacking))
        raise FIXES.Missing(str(exc), [toolchain_fix(value, refused.get(value, "")) for value in lacking]) from None
    a.allow_host = list(dict.fromkeys([*a.allow_host, *plan["hosts"]]))
    a.presets = list(dict.fromkeys([*a.presets, *plan["presets"]]))
    a.toolchain_plan = plan
    mounted = ", ".join(f"{entry['name']} {entry['version']} ({entry['sha256'][:12]})" for entry in plan["entries"])
    opened = ", ".join([*plan["hosts"], *(f"--allow-{preset}" for preset in plan["presets"])])
    LOG.info("toolchains", f"mounted read-only: {mounted}; registries opened: {opened or 'none'}"
                           + (f"; left closed: {', '.join(plan['closed'])}" if plan["closed"] else ""))
    return plan["notes"]


def toolchain_image_probe(a):
    """toolchains.needs_problem's PROBE for a Podman start with the agent's own image: the libraries its image (with
    its extension) really lacks, read in a throwaway container of it; None where nothing is looked at."""
    if a.backend != "podman" or getattr(a, "probe", False) or not shutil.which("podman") or not own_image(a):
        return None
    return lambda libraries: toolchain_image_lacks(a, libraries)


def toolchain_image_lacks(a, libraries):
    return load_toolchains_module().image_lacks(podman_command(a), str(a.image), libraries)


def toolchain_image_fixes(a, libraries):
    """The fix for LIBRARIES the agent's image (or its variant) lacks for a toolchain: its extension gets the Debian
    packages that bring them (toolchains.debian_package), then the image is built - the start goes on with it. []
    when a library's package is not known (the refusal says what it needs)."""
    toolchains = load_toolchains_module()
    packages = list(dict.fromkeys(toolchains.debian_package(library) for library in libraries))
    if not packages or None in packages:
        return []
    build = str(image_fix(a, a.agent, str(a.image)) or "").split()
    if build[:2] != ["sandbox-ai", "build"]:
        return []
    target = build[-1]  # (the agent, or the variant as its build names it: NAME or NAME@AGENT)
    return [FIXES.fix("image", target, f"the image of {target} lacks {', '.join(libraries)}",
                      f"add the Debian package{'s' if len(packages) > 1 else ''} {', '.join(packages)} to the image "
                      "and build it",
                      [["sandbox-ai", "images", "extend", target, *(word for package in packages
                                                                    for word in ("--add-os", package))], build],
                      duration="minutes", network=True, ident=f"image-libraries:{target}")]


def policy_refuses_registry(a, kind, value):
    """Whether the administrator's policy (a.policy, as check_policy kept it) does not take a toolchain's registry:
    KIND "host" (a name) or "preset" (NAME of --allow-NAME). The toolchains are planned after check_policy, so what
    their manifests open is held to the same rules as the options it checked: the forbidden --allow-host (or one
    value of it), --allow-PRESET, --allow-shared-wildcard, and the ceiling of names (allow_hosts)."""
    forbid = set((getattr(a, "policy", {}) or {}).get("forbid", []))
    if kind == "preset":
        return f"--allow-{value}" in forbid or not all(within_ceiling(a, host=host) for host in PRESETS.get(value, ()))
    if "--allow-host" in forbid or f"--allow-host={value}" in forbid or not within_ceiling(a, host=value):
        return True
    if value.startswith("*.") and "--allow-shared-wildcard" in forbid:
        try:
            return bool(RUNTIME.shared_wildcard(value))
        except ValueError:
            return True
    return False


def toolchain_fix(value, refused=""):
    """The fix for the toolchain VALUE (NAME[@VERSION]) that is not in the store: added from the signed catalog (its
    archive downloaded, its hash and signature checked - `toolchain add` refuses anything else). REFUSED: why the
    catalog has it not for this machine (toolchains.catalog_refuses) - then no add is offered, only that said."""
    if refused:
        return FIXES.fix("toolchain", value, f"the toolchain {value} is not in the store",
                         "not available for this machine", refused=f"it cannot be added here: {refused}")
    recipes = load_toolchains_module().module("toolchain_recipes")
    terms = recipes.TERMS.get(recipes.LICENSED.get(str(value).partition("@")[0]))
    if terms:
        # Built on this machine from its publisher's downloads, under a license: yours to accept - a question of
        # its own (No first), never done by --fix, refused in high and paranoid; its yes is the acceptance.
        return FIXES.fix("toolchain", value, f"the toolchain {value} is not in the store",
                         f"accept the {terms['title']} and build it here from {terms['by']}'s downloads (the signed "
                         "catalog's recipe)", [["sandbox-ai", "toolchain", "add", value, terms["option"]]],
                         duration="a download of about 1 GB",
                         security=f"by this you accept the {terms['title']} ({terms['url']}): {terms['says']}",
                         choice=f"license:toolchain:{value}", terms=recipes.LICENSED[str(value).partition("@")[0]])
    return FIXES.fix("toolchain", value, f"the toolchain {value} is not in the store",
                     "add it from the signed catalog", [["sandbox-ai", "toolchain", "add", value]],
                     duration="a download")


def toolchain_entries(a):
    plan = getattr(a, "toolchain_plan", None)
    return plan["entries"] if plan else []


def load_cairn_module():
    """cairn.py: Cairn's board (--cairn), a container of sandbox-ai's Cairn image in the pod; its workers the
    session's agents through cairn_relay.py."""
    def load():
        spec = importlib.util.spec_from_file_location("sandbox_cairn", HERE / "cairn.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return once_per_run("cairn", load)  # (once per run: every start asks for it twice)


def load_artex_module():
    """artex.py: ARTEX (--artex), a container of sandbox-ai's ARTEX image in the pod; its console forwarded to this
    computer's loopback."""
    spec = importlib.util.spec_from_file_location("sandbox_artex", HERE / "artex.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_artex(a):
    """--artex and its options (artex.check: the Podman backend, this machine's engine, its ports free, its data);
    a.artex_container gets its container, None without one."""
    a.artex_container = None
    return load_artex_module().check(a, launcher_namespace())


def load_ssh_proxy_module():
    """ssh_proxy.py: the SSH proxy of a key of mode proxy (--ssh-key), a container beside the agent; its host side."""
    spec = importlib.util.spec_from_file_location("sandbox_ssh_proxy", HERE / "ssh_proxy.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_ssh_proxy(a):
    """The keys of mode proxy of --ssh-key (ssh_proxy.check: the Podman backend, this machine's engine, one port of the sandbox's
    loopback per target); a.ssh_proxy_members gets their containers (services.members), [] without one."""
    a.ssh_proxy_members = []
    if not getattr(a, "ssh_key", None):
        return []
    return load_ssh_proxy_module().check(a, launcher_namespace())


def check_cairn(a):
    """--cairn and its options (cairn.check: the Podman backend, this machine's engine, workers of the session's
    agents, the project's texts, its port free); a.cairn_container gets its container, None without one. Before the
    browser's check: --cairn brings the browser its board opens in."""
    a.cairn_container = None
    return load_cairn_module().check(a, launcher_namespace())


def check_browser(a):
    """--browser, --browser-control and --browser-profile (browser.check: the Podman backend, this machine's engine,
    Chromium for the agent's control, the live view on Linux, a profile folder outside the agent's reach);
    a.browser_container gets its container, None without one."""
    a.browser_container = None
    if not (getattr(a, "browser", None) or getattr(a, "browser_control", None) or
            getattr(a, "browser_profile", None) or getattr(a, "browser_tor_security", None)):
        return None
    return load_browser_module().check(a, launcher_namespace())


def check_services(a):
    """--service: each service checked (services.check: the Podman backend, no remote engine, not behind Tor, its
    image recorded, a user and ports the firewall's checks hold for); a.services gets them."""
    a.services = []
    if not getattr(a, "service", None):
        return []
    return load_services_module().check(a, launcher_namespace())


def check_mcp_services(a):
    """--mcp-service: each link's service and port checked against this start's services (a.services, check_services)
    - what the servers' definitions decide is mcp.link_problems' (check_mcp_names). a.mcp_links gets them; each is
    said: what the server reaches of this start."""
    a.mcp_links = {}
    if not getattr(a, "mcp_service", None):
        return {}
    if a.probe or a.mcp_socket_dir:
        raise ValueError("--mcp-service is for an agent's start with --mcp, not for a probe or an MCP server's sandbox")
    mcp = load_mcp_module()
    links = mcp.start_links(a)
    services = {service["name"]: service for service in getattr(a, "services", None) or []}
    for name, link in links.items():
        where = f"--mcp-service {name}:{link['variable']}={link['service']}:{link['port']}"
        if name not in a.mcp:
            raise ValueError(f"{where}: this start does not use the MCP server {name} (--mcp {name})")
        service = services.get(link["service"])
        if service is None:
            raise ValueError(f"{where}: {link['service']} is not a service of this start (--service "
                             f"{link['service']}; its services: {', '.join(sorted(services)) or 'none'})")
        if link["port"] not in service.get("ports", []):
            raise ValueError(f"{where}: {link['port']} is none of its ports ("
                             + (", ".join(map(str, service.get("ports", []))) or "it names none") + ")")
        try:
            definition = mcp.start_definition(name, a)[1]
            made = definition.get("service_link")
            own = mcp.link_network_text(name, mcp.start_servers(a).get(name) or definition, getattr(a, "mode", None))
        except ValueError:
            made, own = link, None  # (a server that is not defined: its own check refuses the start)
        if not made:
            continue  # (the variable is yours: your value wins, said by the MCP servers' check)
        print(f"agent-sandbox: MCP server {name} reaches {link['service']}:{link['port']} of this start "
              f"({link['variable']}={mcp.link_address(link['port'])} in its container) and nothing else of it"
              + (f"; {own}" if own else ""), file=sys.stderr)
        a.mcp_links[name] = link
    return a.mcp_links


def exposed_registry():
    """Host trees sandboxes could write in earlier runs (see remember_exposed)."""
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return state / "sandbox-ai" / "exposed.json"


def exposed_before():
    """The registry's trees; on first use it is seeded with what earlier versions exposed (see seed_exposed)."""
    path = exposed_registry()
    if not path.exists() and not path.is_symlink():
        return seed_exposed()
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError, RecursionError):
        return []
    return [Path(p) for p in data if isinstance(p, str) and os.path.isabs(p)] if isinstance(data, list) else []


def seed_exposed():
    """Workspaces known from before the registry existed: projects with approvals or a trusted configuration,
    sessions and MCP servers. Their symlinks may have been planted by a sandbox of an older version."""
    found = []
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai"
    for name, project in (("approved.json", lambda key: key), ("trusted.json", lambda key: os.path.dirname(key))):
        try:
            data = json.loads((config / name).read_text())
        except (OSError, ValueError, RecursionError):
            continue
        found += [project(key) for key in data if isinstance(key, str)] if isinstance(data, dict) else []
    found += session_workspaces()
    try:
        servers = json.loads((config / "mcp.json").read_text())
    except (OSError, ValueError, RecursionError):
        servers = {}
    for definition in (servers.get("servers", servers) if isinstance(servers, dict) else {}).values():
        if not isinstance(definition, dict):
            continue
        found += [definition["workspace"]] if isinstance(definition.get("workspace"), str) else []
        found += [m["host"] for m in definition.get("mounts", []) if isinstance(m, dict) and isinstance(m.get("host"), str)
                  and m.get("mode") == "rw"]
    found = [os.path.expanduser(p) for p in found]
    return [Path(p) for p in dict.fromkeys(found) if os.path.isabs(p)]


def session_workspaces():
    """The workspaces of the kept sessions (session.json: the main one and those of its -w options), as recorded."""
    found = []
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"
    for record in state.glob("sessions/*/session.json"):
        try:
            data = json.loads(record.read_text())
        except (OSError, ValueError, RecursionError):
            continue
        if isinstance(data, dict) and isinstance(data.get("workspace"), str):
            found.append(data["workspace"])
        options = data.get("options", []) if isinstance(data, dict) else []
        for flag, value in zip(options, options[1:]) if isinstance(options, list) else []:
            if flag in ("-w", "--workspace") and isinstance(value, str):
                found += value.split(",")  # a session's other workspaces
    return found


def sandbox_writable(a=None):
    """[(tree, why)] of the host folders a sandbox can or could write, resolved: this run's (A: exposed_trees), those
    of earlier runs (exposed_before), the workspaces of the sandboxes running now (also those added during their run)
    and of the kept sessions. A symlink in one of them may have been planted by an agent."""
    found = {}

    def add(path, why):
        with contextlib.suppress(OSError, RuntimeError, ValueError, TypeError):
            path = Path(os.path.expanduser(str(path)))
            if path.is_absolute():
                found.setdefault(path.resolve(), why)
    for tree in exposed_trees(a) if a is not None else []:
        add(tree, "a folder this sandbox can write")
    for tree in exposed_before():
        add(tree, "a folder a sandbox could write in an earlier run")
    for record in sorted(runs_dir().glob("*/run.json")):
        try:
            data = json.loads(record.read_text())
            added = json.loads((record.parent / "workspaces.json").read_text()) \
                if (record.parent / "workspaces.json").is_file() else {}
        except (OSError, ValueError, RecursionError):
            continue
        name = printable(str(data.get("name") or data.get("run") or record.parent.name)) if isinstance(data, dict) \
            else record.parent.name
        if isinstance(data, dict) and isinstance(data.get("workspace"), str):
            add(data["workspace"], f"the workspace of the sandbox {name}")
        entries = added.get("workspaces") if isinstance(added, dict) else None
        for entry in entries if isinstance(entries, list) else []:
            if isinstance(entry, dict) and entry.get("mode") == "rw" and isinstance(entry.get("host"), str):
                add(entry["host"], f"a workspace added to the sandbox {name}")
    for workspace in session_workspaces():
        add(workspace, "the workspace of a kept session")
    return list(found.items())


def kit_check(a=None):
    """CHECK(path, label) for the kits' host files (kits.stage, memory_prepare, declarations: called for the path as
    given, every symlink on its way and its target): refuses a path inside this run's agent-writable trees
    (check_host_source, with A) and a symlink that lies in a folder a sandbox can or could write (sandbox_writable).
    The user may link a kit entry to a skill in a Git checkout; an agent working in that checkout could replace the
    skill's folder with a link to ~/.ssh, and the next start would copy the keys."""
    trees = exposed_trees(a) if a is not None else []
    writable = sandbox_writable(a)

    def check(path, label):
        if a is not None:
            check_host_source(a, path, f"Kit file ({label})", trees)  # (each said once)
        path = Path(path)
        if not path.is_symlink():
            return
        with contextlib.suppress(OSError, RuntimeError):
            holder = path.parent.resolve()
            for tree, why in writable:
                if holder == tree or tree in holder.parents:
                    raise ValueError(
                        f"Kit file ({label}): {path} -> {os.readlink(path)} is a symlink inside {tree} ({why}); an "
                        "agent may have planted it to get another host folder (~/.ssh, say) copied into a sandbox. "
                        "Check it, then let the kit point at the real folder, or copy the files into the kit "
                        "(sandbox-ai kits add-skill KIT FOLDER)")
    return check


def kit_source_notes(plan, a=None):
    """Notes on the kit entries of PLAN (kits.scan) that come from a folder a sandbox can or could write: what an agent
    writes there reaches every sandbox the kit is given to."""
    writable, notes = sandbox_writable(a), []
    for items in plan["entries"].values():
        for label, source in items.values():
            with contextlib.suppress(OSError, RuntimeError):
                real = source.resolve()
                tree, why = next(((tree, why) for tree, why in writable if real == tree or tree in real.parents),
                                 (None, None))
                if tree is not None:
                    notes.append(f"{label}: {source} comes from {tree} ({why}): what an agent writes there reaches "
                                 "every sandbox this kit is given to")
    return notes


def remember_exposed(a, trees=None):
    """Add this run's agent-writable trees (or TREES) to the registry: a symlink found in one of them later may
    have been planted by an agent, to get another host directory mounted at a later start."""
    path = exposed_registry()
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(path.with_name(".exposed.lock"), "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # two launches at once must not drop each other's trees
            new = [str(t) for t in (exposed_trees(a) if trees is None else trees)]
            known = list(dict.fromkeys(new + [str(t) for t in exposed_before()]))[:2000]
            temporary = path.with_name(f".exposed.{os.getpid()}.json")
            temporary.write_text(json.dumps(known))
            os.replace(temporary, path)
    except OSError as exc:
        print(f"agent-sandbox: warning: cannot record exposed directories in {path}: {exc}", file=sys.stderr)


def image_mount_hosts(project_document=None):
    """Resolved host folders of the MCP image servers in your mcp.json and in the trusted project file."""
    path = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "mcp.json"
    try:
        servers = json.loads(path.read_text())
    except (OSError, ValueError, RecursionError):
        servers = {}
    servers = dict(servers) if isinstance(servers, dict) else {}
    project = (project_document or {}).get("mcp_servers") if isinstance(project_document, dict) else None
    if isinstance(project, dict):
        servers.update({f"project:{name}": value for name, value in project.items()})
    hosts = []
    for definition in servers.values():
        for mount in definition.get("mounts", []) if isinstance(definition, dict) else []:
            # (an absolute folder only: "@workspace", the start's workspace, is bound at each start - never a path
            # resolved against the folder the launcher runs in)
            if isinstance(mount, dict) and isinstance(mount.get("host"), str) and \
                    os.path.isabs(os.path.expanduser(mount["host"])):
                with contextlib.suppress(OSError, RuntimeError):
                    hosts.append(Path(os.path.expanduser(mount["host"])).resolve())
    return hosts


def planted_symlink(source, trees):
    """The first symlink on the way to SOURCE that lies in one of TREES, where a sandbox could have created it; None.
    The way is followed one link at a time (kits.link_hops): SOURCE itself, its folders, and every link their targets
    go through, so a link of yours (~/kit/skill -> ~/src/proj/skill) whose target an agent re-pointed is seen too.
    Links elsewhere (~/src -> /data/src, /home -> /var/home) are yours."""
    try:
        _, hops = load_kits_module().link_hops(source)
    except ValueError:
        return Path(source)  # a loop: nobody's own link
    for path, _ in hops:
        try:
            holder = path.parent.resolve()
        except (OSError, RuntimeError):
            continue
        if any(holder == tree or tree in holder.parents for tree in trees):
            return path
    return None


def check_planted(value, option, trees):
    """Refuse the host path VALUE (as given) if it goes through a symlink a sandbox may have planted."""
    source = Path(os.path.normpath(Path(value).expanduser().absolute()))
    link = planted_symlink(source, trees)
    if link is not None:
        raise ValueError(f"{option} {source} goes through the symlink {link} -> {os.readlink(link)}, inside a "
                         f"directory a sandbox could write; it may have been planted to get another host directory "
                         f"mounted. Check it, then give the real path: {shlex.quote(str(source.resolve()))}")


def project_tool_dir(directory, workspace):
    """DIRECTORY (on PATH, inside WORKSPACE) is the project's own tool directory: an activated virtualenv or
    node_modules/.bin. Any other PATH directory inside a workspace (~/.cargo/bin in ~/.cargo) is refused."""
    virtual_env = os.environ.get("VIRTUAL_ENV")
    if virtual_env and Path(virtual_env).expanduser().resolve() / "bin" == directory:
        return True
    return directory.name in ("bin", ".bin") and directory.parent.name in (".venv", "venv", "node_modules")


def tool_dirs_state(a):
    """{directory: {name: (size, mtime, inode)}} of the PATH directories inside the workspaces (a project's own
    .venv/bin or node_modules/.bin, which project_tool_dir lets through): what you run there next comes from the
    agent. Compared after the run by tool_dirs_changed."""
    workspaces = [Path(os.path.normpath(Path(w).absolute())) for w in a.workspaces]
    workspaces += [w.resolve() for w in workspaces]
    state = {}
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not os.path.isabs(entry):
            continue
        literal = Path(os.path.normpath(entry))
        try:
            directory = literal.resolve()
        except (OSError, RuntimeError):  # RuntimeError: a symlink loop (Python before 3.13)
            continue
        # As written (a link in the workspace may lead out of it: the agent can swap that link) or where it leads.
        if not any(path == w or w in path.parents for w in workspaces for path in (literal, directory)):
            continue
        # "" is no file name: it keeps where the entry led at the start, to see a link swapped meanwhile.
        files = {"": ("target", str(directory))}
        with contextlib.suppress(OSError):
            for item in os.scandir(directory):
                with contextlib.suppress(OSError):
                    info = item.stat(follow_symlinks=False)
                    # ctime too: an agent can write the same size in place and reset the mtime, not the ctime.
                    files[item.name] = (info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino)
        state[str(literal)] = files
    return state


def tool_dirs_changed(before):
    """Notes on files added or changed during the run in the PATH directories recorded by tool_dirs_state."""
    notes = []
    for directory, files in before.items():
        # Where the entry led at the start: leading elsewhere now (the directory or a link on the way swapped by
        # the agent) would send the comparison to another folder, so it is named instead.
        target = files.get("", (None, None))[1]
        try:
            moved = not os.path.isdir(directory) or (target is not None and str(Path(directory).resolve()) != target)
        except (OSError, RuntimeError):  # a symlink loop the agent made there: replaced, as said below
            moved = True
        if moved:
            notes.append(f"the agent replaced {directory}, which is on your PATH, (by a link or something else); "
                         "check it before running anything from this shell")
            continue
        now = tool_dirs_state(argparse.Namespace(workspaces=[directory]))
        current = {k: v for k, v in now.get(directory, {}).items() if k}
        files = {k: v for k, v in files.items() if k}
        added = sorted(set(current) - set(files))
        changed = sorted(name for name in set(current) & set(files) if current[name] != files[name])
        if added or changed:
            names = ", ".join((added + changed)[:10]) + (" ..." if len(added + changed) > 10 else "")
            notes.append(f"the agent added or changed programs in {directory}, which is on your PATH: {names}; "
                         "check them before running anything from this shell")
    return notes


def private_locations():
    """([fixed], [path]): host directories whose contents run on the host or hold its keys (also the packages'
    copies in ~/.cache/sandbox-ai). A workspace may not
    be, contain or lie in a fixed one, nor be or lie in a PATH directory (~/.cargo/bin, ~/go/bin ...; a project
    may contain its own activated .venv/bin)."""
    home = Path.home().resolve()
    fixed = {Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config"),
             Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share"),
             Path(os.environ.get("XDG_STATE_HOME") or home / ".local/state"),
             home / ".local", home / ".ssh", home / ".gnupg", home / ".bin", home / "bin", home / ".mozilla",
             # The copies sandbox-ai.pyz and the AppImage run from (scripts/dist_boot.py).
             Path(os.environ.get("XDG_CACHE_HOME") or home / ".cache") / "sandbox-ai"}
    if sys.platform == "darwin":
        # macOS: login items and agents (run at the next login), the Keychains, and the settings and data of the
        # Mac's own programs.
        fixed |= {home / "Library" / name for name in ("LaunchAgents", "Keychains", "Application Support",
                                                       "Preferences")}
    path = {Path(entry) for entry in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(entry)}

    def resolved(paths):
        result = set()
        for item in paths:
            try:
                result.add(item.expanduser().resolve())
            except OSError:
                continue
        return sorted(item for item in result if item != Path("/"))
    return resolved(fixed), resolved(path)


# Files directly in HOME by what they are (any other file there: settings read or run as you).
HOME_FILES = {**dict.fromkeys((".bashrc", ".bash_profile", ".bash_login", ".bash_logout", ".profile", ".zshrc",
                               ".zshenv", ".zprofile", ".zlogin", ".zlogout", ".kshrc", ".cshrc", ".tcshrc", ".login",
                               ".xprofile", ".xinitrc", ".xsession"),
                              "a shell or session start file: what is written there runs as you at your next login"),
              **dict.fromkeys((".gitconfig",), "your Git configuration: its hooks, aliases and credential helpers "
                                               "run as you"),
              **dict.fromkeys((".netrc", ".git-credentials", ".pgpass", ".npmrc", ".pypirc", ".my.cnf", ".s3cfg"),
                              "a credentials file: the agent reads the passwords and tokens in it"),
              **dict.fromkeys((".claude.json",), "Claude Code's settings: its MCP servers are commands that run as "
                                                 "you, its projects your history")}


def login_locations():
    """[(path, label)]: the agents' login and configuration folders on the host (~/.claude, ~/.codex, OpenCode's,
    and where CLAUDE_CONFIG_DIR and CODEX_HOME point), and other folders of credentials (~/.aws, ~/.kube, ~/.docker):
    given with a warning that names them (check_private_location)."""
    home = Path.home()
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    found = [(home / ".claude", "Claude Code's folder (its login, settings and hooks)"),
             (home / ".codex", "Codex's folder (its login and settings)"),
             (data / "opencode", "OpenCode's folder (its login)"), (config / "opencode", "OpenCode's settings"),
             (home / ".aws", "your AWS credentials"), (home / ".kube", "your Kubernetes credentials"),
             (home / ".docker", "your container registry logins"), (config / "gh", "the GitHub CLI's login")]
    for variable, label in (("CLAUDE_CONFIG_DIR", "Claude Code's folder (CLAUDE_CONFIG_DIR: its login and settings)"),
                            ("CODEX_HOME", "Codex's folder (CODEX_HOME: its login and settings)")):
        if os.path.isabs(os.environ.get(variable) or ""):
            found.insert(0, (Path(os.environ[variable]), label))
    result = []
    for path, label in found:
        try:
            result.append((Path(os.path.normpath(path.expanduser().absolute())).resolve(), label))
        except (OSError, RuntimeError):
            continue
    return [(path, label) for path, label in result if path != Path("/")]


def plugin_store_run(a):
    """A is the plugin installer's own start (sandbox-ai plugins claude): Claude with --no-plugins on the plugin
    store itself as its HOME. Its HOME holds the store's index (known_marketplaces.json, installed_plugins.json,
    extraKnownMarketplaces), which that run writes: --no-plugins must not clear it there."""
    if getattr(a, "agent", None) != "claude" or not getattr(a, "no_plugins", False) or not getattr(a, "state_dir", None):
        return False
    try:
        home = Path(os.path.normpath(Path(a.state_dir).expanduser().absolute())).resolve()
        data = Path(os.path.normpath((Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
                                      / "sandbox-ai").absolute())).resolve()
    except (OSError, RuntimeError, TypeError):
        return False
    return home == data / "plugins" / "claude"


def own_folders(a):
    """[path] (resolved): the folders inside sandbox-ai's own (sandbox_ai_folders) that this start A is sandbox-ai's
    own internal start of, and so may be given: a session's or a kept start's own HOME (its --state-dir is its
    start directory's home/), an MCP server's (or helper's) own home/ and work/ beside the socket directory it serves
    on (--mcp-socket-dir), a team board's board/ for that server, a login's staging home/ and work/ (sandbox-ai login
    gives both, of one staging folder), the plugin installer's store and its work folder (sandbox-ai plugins), and
    the wizard's persistent HOME of this start's project. Every other start gets none: another session's HOME, an
    MCP server's or a login's are sandbox-ai's own folders like the rest."""
    def real(path):
        try:
            return Path(os.path.normpath(Path(path).expanduser().absolute())).resolve()
        except (OSError, RuntimeError, TypeError):
            return None
    state = real(Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai")
    data = real(Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai")
    home = real(a.state_dir) if getattr(a, "state_dir", None) else None
    workspaces = [real(w) for w in getattr(a, "workspaces", None) or []]
    work = workspaces[0] if workspaces else None
    found = []
    with contextlib.suppress(OSError, ValueError, RuntimeError):
        kept = kept_start_dir(a)
        if kept is not None:
            found.append(real(kept / "home"))
    if getattr(a, "mcp_socket_dir", None) and state is not None:
        server = real(a.mcp_socket_dir).parent
        if server.parent == state / "mcp" and real(a.mcp_socket_dir).name == "sock":
            found += [server / "home", server / "work"]
            if server.name.startswith("team-"):
                found.append(real(Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
                                  / "sandbox-ai" / "teams" / server.name[len("team-"):] / "board"))
    if home is not None and work is not None and data is not None and home.parent == work.parent and \
            home.name == "home" and work.name == "work" and home.parent.parent == data / "auth" and \
            home.parent.name.startswith(".login-"):
        found += [home, work]
    if home is not None and data is not None and plugin_store_run(a):
        found.append(home)
        if work is not None and work.parent == data / "plugins" and work.name.startswith(".work-"):
            found.append(work)
    if home is not None and state is not None and home.parent == state / "home":
        given = {str(w) for w in getattr(a, "workspaces", None) or []} | {str(w) for w in workspaces if w}
        digests = {hashlib.sha256(os.fsencode(value)).hexdigest()[:12] for value in given}
        if any(home.name.endswith(f"-{digest}") for digest in digests):
            found.append(home)
    # The mount points of this start's remote folders (sshfs://, plan_remote_mounts): sandbox-ai's own, for it.
    found += [real(point) for point in getattr(a, "remote_given", None) or {}]
    return list(dict.fromkeys(path for path in found if path is not None))


def own_home(path, folders=()):
    """PATH (resolved) is or lies in one of FOLDERS (own_folders of the start): a HOME or work folder sandbox-ai
    keeps inside its own folders for exactly that start. Nothing is one for any other start: their siblings
    (session.json, logs, the registry) never are."""
    return any(path == Path(folder) or Path(folder) in path.parents for folder in folders)


def package_paths(environ=None):
    """[(path, label)]: the ready-made package this launcher runs from (sandbox-ai.pyz, the AppImage, sandbox-ai.app)
    and the copy it runs in, from $SANDBOX_AI_PACKAGE_COPY and $SANDBOX_AI_PACKAGE (set by the package's start,
    scripts/dist_boot.py). Each counts only for what it claims: the copy must be a folder of this user that holds this
    launcher (an inherited variable names another one), the package an existing file or folder of this user or root;
    anything else is ignored."""
    environ = os.environ if environ is None else environ
    found = []
    for variable, label, kinds in (("SANDBOX_AI_PACKAGE_COPY", "the copy sandbox-ai runs in", (stat.S_ISDIR,)),
                                   ("SANDBOX_AI_PACKAGE", "the package sandbox-ai runs from",
                                    (stat.S_ISREG, stat.S_ISDIR))):
        value = environ.get(variable, "")
        if not os.path.isabs(value):
            continue
        try:
            path = Path(value).resolve()
            info = path.stat()
        except (OSError, RuntimeError):
            continue
        if not any(kind(info.st_mode) for kind in kinds) or info.st_uid not in (os.getuid(), 0):
            continue
        if variable == "SANDBOX_AI_PACKAGE_COPY":
            if info.st_uid != os.getuid() or not (path == HERE or path in HERE.resolve().parents):
                return []  # not this launcher's copy: the package named beside it is not ours either
        found.append((path, label))
    return found if found and found[0][1].startswith("the copy") else []


def check_package_location(path, option, packages=None, warn=None):
    """An agent-writable host tree PATH (resolved) that is, holds or lies in the package this launcher runs from or
    its copy: you decide, so it is given, with a warning (WARN, default: warner) - the agent can rewrite it, and the
    next start runs that on your host. The warning, or None."""
    for package, label in package_paths() if packages is None else packages:
        inside = path == package or package in path.parents
        if inside or path in package.parents:
            move = "" if label.startswith("the copy") else \
                f"; or move it out (mv {shlex.quote(str(package))} ~/.local/bin/) and start it from there"
            text = (f"{option} {path} {'lies in' if inside and path != package else 'contains'} {package}, {label}: "
                    "the agent can change the code that runs on your host as you (at the next start); "
                    f"{SAFER_READ_ONLY}{move}")
            warner(warn)(text)
            return text
    return None


def sandbox_ai_folders():
    """sandbox-ai's own folders (its configuration and trust store, its state, sessions and approvals, its logins
    and installed versions, its packages' copies): a sandbox given one of them could change sandbox-ai itself. Both
    where this environment's XDG_* variables put them and the default places below HOME (~/.config/sandbox-ai,
    ~/.local/share/sandbox-ai, ~/.local/state/sandbox-ai, ~/.cache/sandbox-ai): another start, the app or the web UI
    may run with other XDG_* values, or none."""
    home = Path.home()
    found = []
    for variable, default in (("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", ".local/share"),
                              ("XDG_STATE_HOME", ".local/state"), ("XDG_CACHE_HOME", ".cache")):
        for base in dict.fromkeys([os.environ.get(variable) or str(home / default), str(home / default)]):
            try:
                found.append((Path(base).expanduser() / "sandbox-ai").resolve())
            except (OSError, RuntimeError):
                continue
    return list(dict.fromkeys(found))


# Said in every warning about a host path you chose: what lowers its risk.
SAFER_READ_ONLY = "read-only (--ro, a --mount with :ro) is the safer choice"
_WARNED = set()


class Problem(str):
    """The text of a warning about something that did not work (a file not read, a guard not enforced, a folder that
    is not what was set up): warner() says it always, not only as a note. A str: what collects warnings reads it as
    any text."""


def warner(warn=None):
    """WARN, else the launcher's own way of saying a warning about a host path you chose: one line "agent-sandbox:
    warning: TEXT" in launcher.log, each text once per process - a start checks some paths more than once (the trust
    store, the defaults file). A risk you chose is a note of what worked (launchlog.note): on standard error only in
    debug mode (--debug, SANDBOX_AI_DEBUG; a front end's debug setting: SANDBOX_AI_NOTES). A Problem text: something
    did not work - always on standard error too."""
    if warn is not None:
        return warn

    def say(text):
        problem = isinstance(text, Problem)
        if text not in _WARNED:
            _WARNED.add(text)
            line = f"agent-sandbox: warning: {printable(text)}"
            if problem:
                print(line, file=sys.stderr)
                LOG.warning("warning", printable(text))
            else:
                LOG.note(text, lambda _text: print(line, file=sys.stderr), "WARNING", "warning")
    return say


def folded(path):
    """PATH as compared with the private locations: on macOS case-folded (APFS and HFS+ are case-insensitive by
    default: ~/library/launchagents is ~/Library/LaunchAgents there), elsewhere as it is."""
    return Path(str(path).casefold()) if sys.platform == "darwin" else Path(path)


def check_private_location(path, option, warn=None, own=(), refused=()):
    """A host tree PATH (resolved) in or over a private location (settings, keys, autostart entries, programs on your
    PATH, the agents' login folders, files directly in your HOME) or in or over sandbox-ai's own folders
    (sandbox_ai_folders, and REFUSED: those a start recorded for a later workspace add): you decide what a sandbox
    gets, so it is given, read-only or not, with a warning (WARN(text), default: warner) that names what is there -
    in sandbox-ai's own folders the agent can change sandbox-ai itself (its approvals, network rules and policy, the
    trust store, its own run's records). OWN: the folders of sandbox-ai's own internal start this is (own_folders),
    which it is given without a word. The warning, or None."""
    path = Path(path)
    if own_home(path, own):
        return None
    say = warner(warn)
    shown, path = path, folded(path)
    for own_folder in list(dict.fromkeys([*sandbox_ai_folders(), *map(Path, refused)])):
        shown_folder, own_folder = own_folder, folded(own_folder)
        if path == own_folder or own_folder in path.parents or path in own_folder.parents:
            inside = own_folder in path.parents or path == own_folder
            text = (f"{option} {shown} {'lies in' if inside else 'contains'} {shown_folder}, sandbox-ai's own "
                    "folder: the agent can change sandbox-ai itself - its approvals, network rules and policy, the "
                    f"trust store, its own run's records; {SAFER_READ_ONLY}, which lowers this to reading them "
                    "(request logs with their bodies, approvals, logins)")
            say(text)
            return text
    home = folded(Path.home().resolve())
    if path.parent == home and path.name and shown.exists() and not shown.is_dir():
        label = {folded(name).name: text for name, text in HOME_FILES.items()}.get(
            path.name, "a file of your HOME directory: settings that programs of yours read or run as you")
        text = f"{option} {shown} is {label}; where the agent may write, what it puts there acts on this host"
        say(text)
        return text
    for location, label in login_locations():
        inside = path == folded(location) or folded(location) in path.parents
        if inside or path in folded(location).parents:
            text = (f"{option} {shown} {'lies in' if inside else 'contains'} {location}, {label}: the agent sees the "
                    "logins and settings there, and where it may write, what it puts there acts as you")
            say(text)
            return text
    fixed, program_dirs = private_locations()
    # A folder of its own in your data (~/.local/share/NAME, a server's data folder): it sees that folder alone - no
    # warning for the folders it lies in (~/.local/share, ~/.local), unless it is or holds what runs as you or keys
    # (SENSITIVE_DATA; user 2026-12-21: "was soll einem diese Meldung sagen???").
    quiet = [folded(base) for base in data_locations()
             if folded(base) in path.parents and not sensitive_data(path, folded(base))]
    # (the nearest first: ~/.local/bin, a PATH folder, before ~/.local - the warning names its own risk)
    for private in sorted(program_dirs + fixed, key=lambda item: -len(item.parts)):
        inside = path == folded(private) or folded(private) in path.parents
        if inside and any(folded(private) == base or folded(private) in base.parents for base in quiet):
            continue
        if inside or (path in folded(private).parents and not project_tool_dir(private, shown)):
            text = (f"{option} {shown} {'lies in' if inside else 'contains'} {private}: "
                    f"{private_risk(private, private in program_dirs)}")
            say(text)
            return text
    return None


# What lies in your data folders (~/.local/share, ~/.local/state) that runs as you or holds keys: a folder there that is
# one of these, or lies in or holds one, is warned about; any other folder of its own there (a server's data folder,
# ~/.local/share/sandbox-ai-mcp-all/brain) sees itself alone - no warning (user 2026-12-21: "was soll einem diese
# Meldung sagen???").
SENSITIVE_DATA = ("applications", "autostart", "systemd", "keyrings", "gnupg", "password-store", "kwalletd",
                  "containers", "flatpak", "nvim", "vim", "fish", "zsh", "bash-completion", "kservices5", "dbus-1",
                  "Trash", "plasma", "gnome-shell", "evolution", "sandbox-ai",
                  # the tools you run and what lets code run (review 2026-12-21): uv's and pipx's tool environments,
                  # mise's, fnm's and nvm's runtimes, gems, pnpm's global packages, IDE plugins, direnv's allow list
                  "uv", "pipx", "mise", "rtx", "fnm", "nvm", "gem", "pnpm", "npm", "JetBrains", "direnv")


def data_locations():
    """Your data folders, whose subfolders are not private as such (SENSITIVE_DATA are): ~/.local/share and
    ~/.local/state (or where XDG_DATA_HOME and XDG_STATE_HOME point), resolved."""
    home = Path.home()
    found = []
    for variable, default in (("XDG_DATA_HOME", ".local/share"), ("XDG_STATE_HOME", ".local/state")):
        try:
            found.append(Path(os.environ.get(variable) or home / default).expanduser().resolve())
        except (OSError, RuntimeError):
            continue
    return found


def sensitive_data(path, base):
    """True for PATH (folded) in the data folder BASE (folded) that is, lies in or holds one of SENSITIVE_DATA."""
    first = path.relative_to(base).parts[0] if path != base else ""
    return folded(Path(first)).name in {folded(Path(name)).name for name in SENSITIVE_DATA}


def private_risk(private, on_path=False):
    """What the agent gets with PRIVATE (a private location), in one sentence: its real risk."""
    home = Path.home().resolve()
    name = str(private)
    if on_path or private in (home / ".local" / "bin", home / ".bin", home / "bin"):
        return "programs on your PATH: what the agent writes there runs on this host as you"
    if private in (home / ".ssh", home / ".gnupg") or name.endswith("Keychains"):
        return "your keys: the agent reads them"
    if private == home / ".mozilla":
        return "your Firefox profile: the agent reads its logins and cookies"
    if private.name == "sandbox-ai" and private.parent.name in (".cache", "Caches") or "cache" in private.parent.name:
        return "the copies sandbox-ai runs from: what the agent changes there runs on this host"
    if name.endswith("LaunchAgents"):
        return "your login items: what the agent writes there runs as you at your next login"
    return "your programs' settings and data, with autostart entries and programs: what the agent writes there runs " \
           "as you"


def launcher_trees():
    """[path]: sandbox-ai's own launcher (HERE, the sandbox/ folder) and, when it runs from a sandbox-ai tree (a
    checkout or an installed version: install.sh beside sandbox/), that whole tree (the app in projects/, install.sh,
    scripts/); installed with pip into a virtualenv, that environment (its bin/ holds the sandbox-ai entry script and
    the Python that runs it); installed with pip --user, the folder of the user's entry scripts (~/.local/bin). An
    agent given any of it could rewrite what runs on the host at the next start."""
    import site
    import sysconfig
    trees = [HERE]
    root = HERE.parent
    if (root / "install.sh").is_file() and (root / "sandbox" / "agent_sandbox.py").is_file():
        trees.append(root)
    with contextlib.suppress(OSError, RuntimeError, KeyError, AttributeError):
        prefix = Path(sys.prefix).resolve()
        if sys.prefix != sys.base_prefix and prefix in HERE.parents:
            trees.append(prefix)
        if Path(site.getusersitepackages()).resolve() in HERE.parents:
            trees.append(Path(sysconfig.get_path("scripts", f"{os.name}_user")).resolve())
    return list(dict.fromkeys(trees))


def in_launcher_tree(path):
    """PATH (resolved) is or lies in a launcher tree (launcher_trees)."""
    return any(path == tree or tree in path.parents for tree in launcher_trees())


def check_launcher_location(path, option, trees=None, warn=None):
    """A host PATH (resolved) a sandbox gets writable that is, lies in or contains one of sandbox-ai's own launcher
    trees (TREES, default launcher_trees()): you decide, so it is given, with a warning (WARN, default: warner) - the
    agent can rewrite the launcher, and the next start runs that on your host. One check for every writable path:
    workspaces (also those added during the run), --mount rw, --state-dir, an MCP server's folders. Read-only, all
    of them may hold it without a word. The warning, or None."""
    shown = Path(path)
    path = folded(path)
    for tree in launcher_trees() if trees is None else trees:
        shown_tree, tree = Path(tree), folded(tree)
        if path == tree or tree in path.parents or path in tree.parents:
            where = "lies in" if tree in path.parents else "is" if path == tree else "contains"
            text = (f"{option} {shown} {where} sandbox-ai's own launcher ({shown_tree}): the agent can change the "
                    "code that runs on your host as you (at the next start, and with every sandbox-ai command); "
                    f"{SAFER_READ_ONLY}, or install sandbox-ai (./install.sh --from .) and start it from there")
            warner(warn)(text)
            return text
    return None


# How far sockets_below looks into a tree: entries in all, folders deep, and seconds. Nothing in it is skipped by its
# name (.git, node_modules, .venv): a program of yours may put its socket anywhere it can write (a dev server's, an
# editor's, a container engine's), and a socket is reached through a read-only mount too. What makes a large tree
# cheap is the listing itself: it says each entry's type (d_type, on Linux and macOS), so regular files, folders and
# links cost no stat() - only what may be a socket does. A checkout with worktrees and a virtualenv (70 000 entries,
# 15 deep) takes well under a second; the user's was refused at the old 20 000 entries and 12 folders (2026-11-29).
SOCKET_SCAN_ENTRIES = 500000
SOCKET_SCAN_DEPTH = 64
SOCKET_SCAN_SECONDS = 10  # (a slow network file system: said, as a tree too large)


UNIX_PATH_MAX = 107  # the bytes of a Unix socket's path (sun_path less its end)


def socket_state(path):
    """"live" (a connection is taken or waits, or it is no stream socket, or the connect is not allowed: someone is
    there), "stale" (refused or gone: nothing listens there any longer) or "unknown" (it could not be tried) for the
    Unix socket file PATH. A path over UNIX_PATH_MAX bytes is connected to through an open descriptor of its folder
    (/proc/self/fd/N/NAME), which a plain connect() refuses: that error used to make every such socket - a stale one
    too - a live one (review 2026-12-02 r4-8); where that is not possible (no /proc, a name too long even so) the state
    is "unknown"."""
    target, folder = os.fsdecode(path), None
    try:
        if len(os.fsencode(target)) > UNIX_PATH_MAX:
            directory, name = os.path.split(target)
            if not hasattr(os, "O_PATH") or not os.path.isdir("/proc/self/fd") or not name:
                return "unknown"
            folder = os.open(directory, os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
            target = f"/proc/self/fd/{folder}/{name}"
            if len(os.fsencode(target)) > UNIX_PATH_MAX:
                return "unknown"
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
            probe.setblocking(False)
            try:
                probe.connect(target)
            except (ConnectionRefusedError, FileNotFoundError):
                return "stale"
            except OSError as exc:
                # waiting (backlog), a datagram socket (EPROTOTYPE), not allowed: someone is there; anything else
                # (a path the system will not take) could not be tried
                return "live" if exc.errno in (errno.EAGAIN, errno.EPROTOTYPE, errno.EACCES, errno.EPERM) else "unknown"
            return "live"
    except OSError:
        return "unknown"
    finally:
        if folder is not None:
            os.close(folder)


def live_socket(path):
    """Something listens on the Unix socket file PATH (a connection is taken or waits, or it is no stream socket),
    or cannot be told (socket_state); False for a stale one (refused: nothing listens there any longer)."""
    return socket_state(path) != "stale"
