# Part 3 of 9 of sandbox/agent_sandbox.py: not a module. agent_sandbox.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of agent_sandbox.py.
def check_private_dir(a, path, option, warn=None):
    """A host directory of the launcher's own for this run (OPTION names it) that the agent can reach through a
    workspace, mount or --state-dir you chose: given, with a warning (WARN, default: warner) of what the agent can
    do with it (PRIVATE_DIR_RISKS). Commas or control characters: refused (no mount can name it). The warning, or
    None."""
    path = Path(path).expanduser().resolve()
    if any(c in str(path) for c in (",", "\n", "\r")):
        raise ValueError(f"{option} cannot contain commas or control characters")
    exposed = [Path(w).expanduser().resolve() for w in a.workspaces] + [Path(parse_mount(m)[0]) for m in a.mount]
    exposed += [a.state_dir.expanduser().resolve()] if a.state_dir else []
    other = next((other for other in exposed if path == other or other in path.parents or path in other.parents),
                 None)
    if other is None:
        return None
    risk = PRIVATE_DIR_RISKS.get(option, "reach what the launcher keeps there for this run")
    text = (f"{option} {path} {'lies in' if other in path.parents else 'is' if path == other else 'holds'} {other}, "
            f"a workspace, mount or --state-dir: the agent can {risk}; {SAFER_READ_ONLY}, or give a folder beside it")
    warner(warn)(text)
    return text


def exposed_trees(a):
    """Host trees the agent can write: workspaces, rw mounts and the persistent HOME."""
    trees = [Path(w).expanduser().resolve() for w in a.workspaces]
    trees += [Path(src) for src, _, mode in map(parse_mount, a.mount) if mode == "rw"]
    trees += [a.state_dir.expanduser().resolve()] if a.state_dir else []
    return trees


def check_rules_readable(a, warn=None):
    """Your own privacy rules' folder inside a read-only --mount, or one holding it: given, with a warning (WARN,
    default: warner) - the agent can read what the check uses (a writable tree is check_host_source's). The
    warning, or None."""
    folder, origin = privacy_rules_choice(a)
    if folder is None or a.privacy_check == "off":
        return None
    literal = Path(os.path.normpath(folder))
    for src, _, mode in map(parse_mount, a.mount):
        if mode == "rw":
            continue
        tree = Path(src).expanduser().resolve()
        for candidate in dict.fromkeys([literal, literal.resolve()]):
            if candidate == tree or tree in candidate.parents or candidate in tree.parents:
                text = (f"{origin} {folder} is in the sandbox through --mount {src}: the agent can read what the "
                        "privacy check uses; keep the rules outside every mount")
                warner(warn)(text)
                return text
    return None


def check_host_source(a, path, option, trees=None, warn=None):
    """A host file or directory the launcher reads or writes (OPTION: what it is) inside a tree the agent can change
    (TREES, default exposed_trees: the workspaces, rw mounts and --state-dir you chose): given, with a warning (WARN,
    default: warner) - what the agent writes there the launcher reads, and a link it puts there could make the
    launcher act on another file of yours. What sandbox-ai keeps safe: it never follows a link on the way to it in a
    tree a sandbox could write in an earlier run (planted_symlink: refused, an agent may have put it there). The
    warning, or None."""
    literal = Path(os.path.normpath(Path(path).expanduser().absolute()))
    for candidate in dict.fromkeys([literal, literal.resolve()]):
        for tree in exposed_trees(a) if trees is None else trees:
            if candidate == tree or tree in candidate.parents:
                link = planted_symlink(literal, exposed_before())
                if link is not None:
                    raise ValueError(f"{option} {path} goes through the link {link} -> {os.readlink(link)}, inside a "
                                     "folder a sandbox could write: an agent may have planted it to make the launcher "
                                     "read or write another file of yours, and sandbox-ai does not follow it. Check "
                                     "it, then remove the link or give the real folder")
                what = ("the agent can replace it with a link to another folder of yours before the next start "
                        "(which refuses such a link then)" if option in ("--mount", "--state-dir", "--workspace")
                        else "the launcher reads or writes it there, so the agent can change what it reads, and a "
                             "link it puts in its place could make the launcher act on another file of yours")
                text = (f"{option} {path} lies inside {tree}, which the agent can change: {what}; "
                        f"{SAFER_READ_ONLY}, or keep it outside workspaces, rw mounts and --state-dir")
                warner(warn)(text)
                return text
    return None


HELPER_PREFIX = "helper-"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # Git's empty tree: no .gitattributes for a helper
LONG_TOOL_TIMEOUT = 2000  # seconds an agent waits for a helper's or a team board's call (a helper's task: 1800 at most)
# Seconds an agent waits for one call of an --mcp server whose definition names no tool_timeout (mcp.py): Codex's
# own default of 60 s cut off servers whose tools run longer (exec: commands up to 120 s, up to 600 s when asked);
# ten minutes and one more, so that a server's own limit of 600 s answers first.
DEFAULT_MCP_TOOL_TIMEOUT = 660
# Seconds an agent waits for an --mcp server to start and answer: each connection starts an instance of its own (a
# container), more than Codex's 10 s and Claude Code's 30 s for a server in Node or with a browser.
MCP_STARTUP_TIMEOUT = 60


BROWSER_MCP = "sandbox-browser"  # browser.MCP_SERVER: the agent's MCP server of Firefox and Tor Browser
BROWSER_MCP_PATH = "/sandbox/session/browser_mcp.py"  # browser.MCP_PATH (the run's session folder)
BROWSER_MCP_TIMEOUT = 180  # seconds of one call: a page behind Tor may take its time (browser_mcp.NAVIGATE_TIMEOUT)


def stdio_mcp_names(a):
    """The MCP servers the agent's harness starts as stdio commands: every --mcp server (through the supervisor's
    relay) and, for Firefox or Tor Browser the agent drives, sandbox-browser (browser_mcp.py from the session folder,
    run by the harness itself: it reaches only the browser's control port, which the agent reaches anyway)."""
    names = list(dict.fromkeys(getattr(a, "mcp", None) or []))
    if load_browser_module().browser_mcp(a) and BROWSER_MCP not in names:
        names.append(BROWSER_MCP)
    return names


def browser_session_files(a):
    """{name: content} of the browser's own files in the session folder: browser_mcp.py when the harness gets
    sandbox-browser (stdio_mcp_names)."""
    if not load_browser_module().browser_mcp(a):
        return {}
    return {"browser_mcp.py": (HERE / "browser_mcp.py").read_text()}


def mcp_tool_timeouts(a):
    """{NAME: seconds} for every --mcp server of this start: how long its agent waits for one call. A helper's and a
    team board's LONG_TOOL_TIMEOUT, else the server's tool_timeout (its definition: from its catalog entry, `mcp set
    --tool-timeout` or the project file), else DEFAULT_MCP_TOOL_TIMEOUT - also when the definitions cannot be read
    (the start says why elsewhere); the browser's own (sandbox-browser) BROWSER_MCP_TIMEOUT."""
    names = list(dict.fromkeys(getattr(a, "mcp", None) or []))
    if BROWSER_MCP in stdio_mcp_names(a) and BROWSER_MCP not in names:
        return {**mcp_tool_timeouts_of(a, names), BROWSER_MCP: BROWSER_MCP_TIMEOUT}
    return mcp_tool_timeouts_of(a, names)


def mcp_tool_timeouts_of(a, names):
    found = {name: LONG_TOOL_TIMEOUT for name in names if name.startswith((HELPER_PREFIX, "team-"))}
    if len(found) < len(names):
        try:
            servers = {**load_mcp_module().definitions(getattr(a, "project_document", None)),
                       **(getattr(a, "helper_definitions", None) or {})}
        except (OSError, ValueError):
            servers = {}
        for name in names:
            timeout = (servers.get(name) or {}).get("tool_timeout") if isinstance(servers.get(name), dict) else None
            valid = isinstance(timeout, int) and not isinstance(timeout, bool) and 10 <= timeout <= 3600
            found.setdefault(name, timeout if valid else DEFAULT_MCP_TOOL_TIMEOUT)
    return {name: found[name] for name in names}


# --- other agents in a run with its own LLM server (--llm) -----------------------------------------------------------
#
# A run with --llm keeps every cloud provider out of its sandbox. Another agent in it - a helper (--helper, an MCP
# server in a sandbox of its own), a companion (--with, in this same sandbox) or a team's member - uses that server
# too: the run's own NAME and MODEL, or the model --llm-for AGENT=MODEL names; it gets no login, its sandbox opens the
# server and none of its provider's hosts (a helper's: --no-provider-defaults), and the run's way to the server (the
# VPN, --vpn-bypass-tcp of exactly that server, --vpn-bypass-host-ports) is its way. A helper may instead use its OWN
# provider: the human's choice (--llm-for AGENT=provider), asked first on a terminal, said always - never by default,
# never from --fix. A companion never: it lives in the lead's sandbox, which would then reach that provider too.
LLM_FOR_PROVIDER = "provider"
# Agents --with whose model in a run with --llm is chosen by a command-line option the start gives only to the agent it
# runs (Codex's --profile, Letta Code's and Pi's --model): called as a companion from the lead's shell they would reach
# no model. A helper gets the option (agent_mcp.py --agent-option), as a companion added while the sandbox runs does.
COMPANION_NEEDS_ARGUMENTS = ("codex", "letta", "pi")
# The terminal's question for another agent in a run with --llm (tests set their answers): QUESTION(text, choices)
# gives one of CHOICES' keys, or None.
OTHER_AGENT_QUESTION = None
# What adds another agent so, for a refusal's ways out: COMMANDS(agent, provider=False, model=None, helper=None: the
# role's) - `sandbox-ai agents add` sets its own while it checks (agents_live.live_commands); None: this start's
# options.
OTHER_AGENT_COMMANDS = None
# MODE_WAY_OUT(given, mode): the way out of a mode's widening for a running start (agents_live.ways_out), or
# None: a start's own (leave it out, or --mode MODE).
MODE_WAY_OUT = None


def llm_for(a):
    """{agent: MODEL or "provider"} of --llm-for AGENT=MODEL|provider; ValueError for a value that is none."""
    found = {}
    for value in getattr(a, "llm_for", None) or []:
        agent, equals, choice = str(value).partition("=")
        if not equals or agent not in AUTH_TARGETS or not (choice == LLM_FOR_PROVIDER or re.fullmatch(MODEL_NAME,
                                                                                                         choice)):
            raise ValueError(f"--llm-for AGENT=MODEL|provider (AGENT: {', '.join(sorted(AUTH_TARGETS))}; MODEL: a "
                             f"model of the run's LLM server), not {printable(value)!r}")
        if found.get(agent, choice) != choice:
            raise ValueError(f"--llm-for {agent}: given twice ({found[agent]}, {choice}); give one")
        found[agent] = choice
    return found


def check_llm_for(a):
    """--llm-for names agents --with or --helper of a run with --llm (refused otherwise, with why)."""
    chosen = llm_for(a)
    if not chosen:
        return chosen
    if not getattr(a, "llm", None):
        raise llm_option_ways(a, "--llm-for chooses where another agent's model runs in a run with --llm; this start "
                                 "has no --llm (each agent uses its own provider here): drop --llm-for, or add --llm "
                                 "NAME", "--llm-for")
    others = {*companions(a), *(getattr(a, "helper", None) or [])}
    for agent in chosen:
        if agent not in others:
            raise ValueError(f"--llm-for {agent}: {agent} is no agent --with or --helper of this start; add --helper "
                             f"{agent} (or --with {agent}), or drop --llm-for {agent}")
    return chosen


def ask_other_agent(text, choices):
    """The human's answer on this terminal to TEXT ({key: words} CHOICES, the first the default for Enter? none:
    nothing is the default): a key of CHOICES, or None without a terminal (OTHER_AGENT_QUESTION: the tests')."""
    if OTHER_AGENT_QUESTION is not None:
        return OTHER_AGENT_QUESTION(text, choices)
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        return None
    print(f"agent-sandbox: {printable(text)}", file=sys.stderr)
    shown = ", ".join(f"[{key}] {words}" for key, words in choices.items())
    try:
        answer = input(f"agent-sandbox: {shown}? ").strip().lower()
    except EOFError:
        return "c" if "c" in choices else None
    return answer if answer in choices else "c" if "c" in choices else None


def provider_hosts_of(agent):
    """The hosts of AGENT's own provider, in words: its PROVIDERS, else that it has none of its maker's."""
    hosts = PROVIDERS.get(agent) or []
    return ", ".join(hosts) if hosts else "the provider of its --api-key"


def other_agent_where(a, agent):
    """Where the model of AGENT (the lead, a companion or a helper of the run A) runs: "local: NAME:MODEL", or "its
    provider: HOSTS" - for the summary, the plan and `agents list`, so that a run mixed with a provider is never
    mistaken for one that is local only."""
    choice = getattr(a, "other_agents_llm", {}).get(agent) if agent != a.agent else None
    if agent == a.agent:
        if not getattr(a, "llm", None):
            return f"its provider: {provider_hosts_of(agent)}"
        found, model = load_llm_module().selection(a)
        return f"local: {found['name']}:{model}"
    if choice is None:
        return f"its provider: {provider_hosts_of(agent)}"
    return f"local: {choice['llm']}" if choice["on"] == "server" else f"its provider: {provider_hosts_of(agent)}"


def other_agent_llm(a, agent, role, commands=None):
    """Where the model of AGENT, another agent of the run A with --llm, runs: {"on": "server", "llm": "NAME:MODEL",
    "model": MODEL} or {"on": "provider"} (a helper's own, the human's choice). ROLE: "helper", "companion" or
    "member". COMMANDS(agent, provider=False, model=None, helper=None): the words that add it so (the ways out a refusal names);
    default: this start's options. Asks on a terminal what is the human's to decide (its own provider, a model that
    unloads the lead's); ValueError for what is refused, with why and every way out."""
    llm = load_llm_module()
    found, lead_model = llm.selection(a)
    name, title = found["name"], AGENT_TITLES.get(agent, agent)
    where = next((value for value in (getattr(a, "start_name", None), getattr(a, "name", None),
                                      getattr(a, "session", None)) if isinstance(value, str) and value), "this run")
    if commands is None and OTHER_AGENT_COMMANDS is not None:
        commands = OTHER_AGENT_COMMANDS
    if commands is None:
        def commands(other, provider=False, model=None, helper=None):
            option = "--helper" if (role == "helper" if helper is None else helper) else "--with"
            return " ".join([option, other, *(["--llm-for", f"{other}={LLM_FOR_PROVIDER}"] if provider else []),
                             *(["--llm-for", f"{other}={model}"] if model else [])])
    choice = llm_for(a).get(agent)
    problem = llm.agent_problem(found, agent)
    can = [other for other in ("claude", "codex", "opencode", "qwen", "goose", "pi", "omp", "vibe", "zcode")
           if other != agent and other != a.agent and llm.agent_problem(found, other) is None]
    provider_way = role == "helper" or role == "member"
    if choice == LLM_FOR_PROVIDER and role == "companion":
        raise ValueError(f"{title} cannot use its own provider beside {a.agent} in {where}: an agent --with lives in "
                         f"the lead's own sandbox, which this run keeps closed to every cloud provider (--llm {name}). "
                         f"What works: {title} in a sandbox of its own with its provider, your choice (asked "
                         f"first): {commands(agent, provider=True, helper=True)}; or {title} beside "
                         f"it on {name}: {commands(agent)}")
    if choice == LLM_FOR_PROVIDER or (problem and provider_way):
        hosts = provider_hosts_of(agent)
        text = (f"{title} would use its own provider ({hosts}): what it reads of this workspace and what you tell it "
                f"goes to that provider, although {where} uses the local LLM server {name}.")
        vpn = getattr(a, "vpn", None)
        if vpn:
            text += (f" {where[:1].upper() + where[1:]} leaves through {vpn}: the provider is reached through the "
                     "tunnel with your account's login - the account names you to that provider whatever the exit "
                     "is (a Tor run that logs in to an account is no longer anonymous towards it); a provider that "
                     "refuses Tor exits will not work there.")
        if problem:
            text = f"{title} cannot use {name}: {problem}. " + text
        if choice == LLM_FOR_PROVIDER and getattr(a, "yes", False):
            warner()(text + " (--yes)")
            return {"on": "provider"}
        answers = {"p": f"add it with its own provider", **({} if problem else {"l": f"add it on {name} instead"}),
                   "c": "cancel"}
        # (a dry run never asks: it ends as the run without an answer, and says the question and the option that
        # answers it)
        dry = bool(getattr(a, "dry_run", False))
        answer = None if dry else ask_other_agent(text, answers)
        if dry and choice != LLM_FOR_PROVIDER:
            ways = [f"with its own provider, your choice: {commands(agent, provider=True, helper=True)}"]
            if can:
                ways.append(f"an agent that can ({', '.join(can)}): {commands(can[0])}")
            raise ValueError(f"{text} A start asks this first on a terminal; a dry run asks nothing. The answer as "
                             "an option: " + "; or ".join(ways))
        if answer == "p" or (answer is None and choice == LLM_FOR_PROVIDER):
            warner()(text + (" (you chose it)" if answer == "p" else " (--llm-for: your choice)"))
            return {"on": "provider"}
        if answer == "l":
            choice = None
        elif answer == "c":
            raise ValueError(f"{title} was not added (cancelled)")
        else:
            ways = [f"an agent that can ({', '.join(can)}): {commands(can[0])}"] if can else []
            ways.append(f"{title} with its own provider, your choice: "
                        f"{commands(agent, provider=True, helper=True)}")
            raise ValueError(f"{title} cannot be added to {where}: the run uses the LLM server {name} (--llm) and keeps "
                             f"every cloud provider out; {problem}. What works: " + "; or ".join(ways))
    if problem:
        ways = [f"an agent that can ({', '.join(can)}): {commands(can[0])}"] if can else []
        if role == "companion":
            ways.append(f"{title} in a sandbox of its own with its provider, your choice: "
                        f"{commands(agent, provider=True, helper=True)}")
        raise ValueError(f"{title} cannot be added to {where}: the run uses the LLM server {name} (--llm) and keeps "
                         f"every cloud provider out; {problem}. What works: " + "; or ".join(ways))
    # (one added while the run goes on has its own command, which carries them; so has Cairn's worker: cairn.py, and
    # one in a terminal of its own: companion_tab_command - the lead's one-shot call of it is told the option below)
    tab = role == "companion" and agent in COMPANION_NEEDS_ARGUMENTS and companion_tabs_on(a)
    if role == "companion" and agent in COMPANION_NEEDS_ARGUMENTS and getattr(a, "live_companion", None) != agent \
            and not getattr(a, "cairn", False) and not tab:
        raise ValueError(f"{title} cannot join {a.agent} on {name} in this sandbox: its model is chosen by an option "
                         f"of its command ({'--profile' if agent == 'codex' else '--model'}), which a call from the "
                         f"lead's shell does not carry, so it would reach no model. What works: {title} as a helper in "
                         f"a sandbox of its own on {name}: {commands(agent, helper=True)}")
    if tab and getattr(a, "live_companion", None) != agent and not getattr(a, "cairn", False):
        option = f"--profile {llm.CODEX_PROFILE}" if agent == "codex" else "--model MODEL"
        print(f"agent-sandbox: note: --with {agent}: {title} reaches {name} in its own terminal, whose command "
              f"carries its model's option ({option}); a one-shot call of it from {a.agent}'s shell needs that "
              "option too", file=sys.stderr)
    model = choice or lead_model
    known = list(found.get("models") or [])
    if choice and known and choice not in known:
        # (with its fix: the server's models read again - one loaded since is known then - and the start tried again)
        raise FIXES.Missing(f"--llm-for {agent}={choice}: the LLM server {name} has no model {choice} (it listed: "
                            f"{', '.join(known[:12])}{' ...' if len(known) > 12 else ''}; sandbox-ai llm models {name} "
                            f"reads them again). What works: the run's model {lead_model}: {commands(agent)}",
                            [FIXES.fix("llm", name, f"the LLM server {name} listed no model {choice} when it was "
                                       "last read", "read its models again, then start again",
                                       [["sandbox-ai", "llm", "models", name]], duration="seconds",
                                       ident=f"llm-models:{name}")])
    if model != lead_model and found["kind"] == "lmstudio":
        text = (f"{title} would use {model} on {name} (LM Studio), which holds {lead_model} for {a.agent}: LM Studio "
                f"unloads {lead_model} when {model} loads, and loads it again at the lead's next request - each waits "
                "for the other's loading, and nothing is loaded or unloaded before one of them asks")
        if getattr(a, "yes", False):  # (the models take turns: a problem of the run, said always)
            warner()(Problem(text + " (--yes)"))
        elif getattr(a, "dry_run", False):  # (a dry run never asks: it ends as the run without an answer)
            raise ValueError(f"{text}. A start asks this first on a terminal; a dry run asks nothing. The answer as an "
                             f"option: the run's model {lead_model} ({commands(agent)}), or {model} anyway with --yes")
        else:
            answer = ask_other_agent(text, {"y": f"go on with {model}", "s": f"use {lead_model} instead", "c": "cancel"})
            if answer == "s":
                model = lead_model
            elif answer == "y":
                warner()(Problem(text + " (you chose it)"))
            else:
                raise ValueError(text + (". Cancelled" if answer == "c" else
                                         f". Not done without your word: the run's model {lead_model} "
                                         f"({commands(agent)}), or {model} anyway with --yes"))
    return {"on": "server", "llm": f"{name}:{model}", "model": model}


def budget_text(value):
    """A --budget in USD as the option takes it again: 5 for 5.0, 2.5 for 2.5."""
    number = float(value)
    return str(int(number)) if number.is_integer() else repr(number)


def agents_live_where(a, agent):
    """other_agent_where of a helper attached while the run A goes on, or None where it cannot be said."""
    with contextlib.suppress(Exception):
        return other_agent_where(a, agent)
    return None


def agents_models(a):
    """[{"agent", "kind" (lead, companion, helper), "where", "llm" (NAME:MODEL or None)}] of the run A: where each
    agent's model runs (other_agent_where). [] for an MCP server's or a probe's sandbox."""
    if getattr(a, "mcp_socket_dir", None) or getattr(a, "probe", False):
        return []
    found = []
    chosen = getattr(a, "other_agents_llm", None) or {}
    for agent, kind in [(a.agent, "lead"), *[(agent, "companion") for agent in companions(a)],
                        *[(agent, "helper") for agent in dict.fromkeys(getattr(a, "helper", None) or [])]]:
        try:
            where = other_agent_where(a, agent)
        except ValueError:
            continue
        choice = chosen.get(agent) or {}
        llm = choice.get("llm") if kind != "lead" else (where[len("local: "):] if where.startswith("local: ") else None)
        found.append({"agent": agent, "kind": kind, "where": where, "llm": llm})
    return found


def other_llm_options(a):
    """The launcher options of the run A that a helper on its LLM server is started with, as the lead has them: the
    server's parameters and profile choice, the traffic log's settings, no provider hosts, and the run's way past Tor
    to exactly that server (--vpn-bypass-tcp of its address and port, --vpn-bypass-host-ports for one on this host's
    loopback) - nothing more of the lead's ways past Tor."""
    found, _model = load_llm_module().selection(a)
    parsed = found["parsed"]
    words = ["--no-provider-defaults", *[w for value in getattr(a, "llm_param", None) or [] for w in ("--llm-param", value)]]
    if getattr(a, "no_llm_profile", False):
        words.append("--no-llm-profile")
    if getattr(a, "llm_traffic", None):
        words += ["--llm-traffic", str(a.llm_traffic)]
    if getattr(a, "llm_traffic_limit", None):
        words += ["--llm-traffic-limit", str(a.llm_traffic_limit)]
    target = f"{parsed['hostform']}:{parsed['port']}" if parsed.get("address") else None
    if target and target in (getattr(a, "vpn_bypass_tcp", None) or []):
        words += ["--vpn-bypass-tcp", target]
    if parsed.get("loopback") and getattr(a, "vpn_bypass_host_ports", False):
        words.append("--vpn-bypass-host-ports")
    return words


def helper_agent_options(a, agent, llm_choice, name):
    """The options of AGENT's own command for each task as a helper on the run's LLM server (agent_mcp.py
    --agent-option): what the launcher gives the agent it runs (llm.agent_arguments: Codex's profile, ...)."""
    view = copy.copy(a)
    view.agent, view.llm, view.helper_of, view.companions = agent, llm_choice, name, []
    view.__dict__.pop("_llm", None)
    with contextlib.suppress(ValueError):
        return [str(word) for word in load_llm_module().agent_arguments(view)]
    return []


def helper_name(agent, workspace):
    """The MCP server name of AGENT as the helper on WORKSPACE: one per agent and main workspace, so another
    project never gets this one's helper (and its files)."""
    return f"{HELPER_PREFIX}{agent}-{hashlib.sha256(str(workspace).encode()).hexdigest()[:8]}"


_ssh_keys_module = None


def load_ssh_keys_module():
    """ssh_keys.py (sandbox-ai ssh-keys: the record of a key, the rules of its MCP server, its definition), loaded once."""
    global _ssh_keys_module
    if _ssh_keys_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ssh_keys", HERE / "ssh_keys.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _ssh_keys_module = module
    return _ssh_keys_module


def add_ssh_keys(a):
    """--ssh-key NAME: each key becomes an MCP server of this run (ssh-NAME in a.mcp), defined here (a.helper_definitions,
    as a helper's is): a container of its own that holds the key and reaches only the key's targets, with the key's policy
    as its own rules (ssh_keys.definition). The agent gets its tools, never the key. a.ssh_key_servers: {key: server}.
    A key of --mode agent (variant 1: a key container with an SSH agent socket) has no MCP server (ssh_keys.server_for
    answers None): it is checked here (its targets pinned, a Linux host) and started by ssh_key_agent.start_agent_keys
    once the run's control directory exists; a.ssh_agent_names are those keys."""
    a.ssh_key_servers = {}
    a.ssh_agent_names = []
    a.ssh_proxy_key_names = []
    names = list(dict.fromkeys(getattr(a, "ssh_key", None) or []))
    if not names:
        return
    if a.mcp_socket_dir or a.probe:
        raise ValueError("--ssh-key is for an agent's start, not for MCP servers or probes")
    module = load_ssh_keys_module()
    try:
        keys = module.load()
    except ValueError as exc:
        raise ValueError(f"--ssh-key: {exc}") from None
    if not isinstance(getattr(a, "helper_definitions", None), dict):
        a.helper_definitions = {}
    for name in names:
        try:
            key = module.find(name, keys)
        except ValueError as exc:
            if not module.NAME.fullmatch(str(name)):
                raise ValueError(f"--ssh-key {name}: {exc}") from None
            # (a key that is not kept: added now - its targets and its key file asked in this terminal, as a secret
            # a start lacks is; `ssh-key:NAME` in the plan, for the app and the web; dead-end audit r5, T4)
            raise FIXES.Missing(f"--ssh-key {name}: {exc}", [FIXES.fix(
                "ssh-key", name, f"there is no SSH key {name}", "add it now: its targets and the private key's "
                "file are asked in this terminal (the key is kept as a secret, never shown)",
                [["sandbox-ai", "ssh-keys", "add", name]], duration="seconds", terminal=True,
                security="the agent reaches the key's targets through an SSH proxy that holds the key; it never "
                         "sees the key")]) from None
        server = module.server_name(name)
        image = getattr(a, "ssh_image", None)
        if image is None and key["mode"] == "mcp":  # (the SSH image is the MCP servers': a key container uses the agent's, the proxy's is checked at the start)
            image = a.ssh_image = module.image_reference()
            if image[2]:  # (said once per start)
                print("agent-sandbox: the SSH image was built from other files than this sandbox-ai's (its server may "
                      "differ from the rules made here): sandbox-ai build ssh builds it again", file=sys.stderr)
        try:
            definition = module.server_for(key, image[0] if image else None)  # (by the key's mode)
            if definition is None and key["mode"] == "agent":  # (mode agent: no server; its key container is started with the run)
                module.agent_module().check_record(key)
        except ValueError as exc:
            raise ValueError(f"--ssh-key {name}: {exc}") from None
        if definition is None:  # (agent: its key container; proxy: the SSH proxy beside the agent: ssh_proxy.check)
            (a.ssh_agent_names if key["mode"] == "agent" else a.ssh_proxy_key_names).append(name)
            continue
        a.helper_definitions[server] = definition
        a.ssh_key_servers[name] = server
        if server not in a.mcp:
            a.mcp.append(server)
    ssh_key_ways(a)
    a.rulesets = None  # (read again: the servers' own rules, server_own_rules, are among them now)


def ssh_key_ways(a):
    """A key of mode proxy or agent of --ssh-key in a start that cannot have it - --offline (no network to its
    targets), a proxy's with Bubblewrap (no pod) or --podman-url (its folders are this computer's): the ways on as
    fixes of the plan, one question (the start without the option, with Podman, or without --ssh-key). Before, the
    refusal named them as text ("drop --offline", "give the key the mode mcp"), mode agent's only once the run had
    begun (dead-end round R13)."""
    keys = [*a.ssh_proxy_key_names, *a.ssh_agent_names]
    if not keys:
        return
    if a.offline:
        raise option_ways(a, f"--ssh-key {keys[0]} needs the network to its targets; drop --offline", "--ssh-key",
                          ["--offline"], lacking=f"--ssh-key {keys[0]} needs the network to its targets")
    if not a.ssh_proxy_key_names:
        return
    first = a.ssh_proxy_key_names[0]
    if a.backend != "podman":
        raise backend_ways(a, f"--ssh-key {first}: the SSH proxy is a container in the sandbox's Podman pod, beside "
                              "the agent; Bubblewrap has no pod (or give the key the mode mcp)", "--ssh-key")
    if getattr(a, "podman_url", None):
        raise option_ways(a, f"--ssh-key {first}: the SSH proxy's recordings and control socket are folders of this "
                             "computer, not of the Podman of --podman-url", "--ssh-key", ["--podman-url"],
                          lacking=f"--ssh-key {first} beside --podman-url")


def add_helpers(a):
    """--helper AGENT: each helper becomes an MCP server of this run (a.mcp), defined here (a.helper_definitions):
    the agent in a sandbox of its own on the main workspace, with this run's --rules and project rules for its own
    tools, and --dangerously-skip-permissions if this run has it. The servers of --ssh-key are defined here too
    (add_ssh_keys)."""
    a.helper_definitions = {}
    add_ssh_keys(a)
    if not a.helper:
        return
    if a.mcp_socket_dir or a.probe:
        raise ValueError("--helper is for an agent's start, not for MCP servers or probes")
    if a.offline:
        # (the ways on as fixes of the plan, one question: without --offline, or without the helper - R11)
        raise option_ways(a, f"--helper {a.helper[0]}: this run is --offline - no network at all, so no model for "
                             "another agent (neither an LLM server nor a provider). Start without --offline (with --llm "
                             "NAME the helper uses that server)", "--offline", ["--helper"])
    check_llm_for(a)
    a.other_agents_llm = getattr(a, "other_agents_llm", None) or {}
    document = getattr(a, "project_document", None) or {}
    keys = list(getattr(a, "api_key", None) or [])
    for agent in dict.fromkeys(a.helper):
        name = helper_name(agent, a.workspaces[0])
        choice = other_agent_llm(a, agent, "helper") if getattr(a, "llm", None) else None
        if choice is not None:
            a.other_agents_llm[agent] = choice
        on_server = choice is not None and choice["on"] == "server"
        if agent in NO_LOGIN_AGENTS and not keys and not on_server:
            # Its model comes only from an --api-key (it has no login to bring its provider): a helper started without
            # one reached no host at all, and every task failed.
            title = UNSWITCHABLE_TELEMETRY.get(agent, agent)
            with_login = [name for name in dict.fromkeys(("claude", "codex", "opencode", *AUTH_TARGETS))
                          if name not in NO_LOGIN_AGENTS]
            raise ValueError(f"--helper {agent}: {title} has no login, so as a helper it reaches a model only with "
                             f"this start's --api-key HOST=NAME[=SECRET] (it gets this start's keys); add one, or "
                             f"take a helper with a login ({', '.join(with_login)})")
        # What narrows the lead holds for its helper too: a read-only workspace, the security mode, no login.
        a.helper_definitions[name] = {
            "helper": agent, "workspace": a.workspaces[0], "workspace_ro": bool(a.workspace_ro),
            "mode": getattr(a, "mode", None) or "medium", "no_auth": bool(a.no_auth),
            "skip_permissions": bool(a.dangerously_skip_permissions), "telemetry": telemetry_level(a),
            # Never less restricted than its lead on the same /work: what it hides (--hide), its budget (the
            # helper's run gets the same cap, counted on its own), a privacy check on every push.
            "hide": [str(glob) for glob in getattr(a, "hide", None) or []],
            **({"budget": budget_text(a.budget)} if getattr(a, "budget", None) is not None else {}),
            **({"privacy_check": "always"} if getattr(a, "privacy_check", None) == "always" else {}),
            # The human's choices for this project's work that the helper does on the same /work: what is asked
            # (--ask), who commits (--identity, --git-identity), the toolchains it builds with (--toolchain).
            "ask": getattr(a, "ask", None) or "on",
            **({"identity": a.identity} if getattr(a, "identity", None) else {}),
            **({"git_identity": True} if getattr(a, "git_identity", False) else {}),
            "toolchains": [str(value) for value in getattr(a, "toolchain", None) or []],
            "rules": [str(Path(path).expanduser().absolute()) for path in a.rules],
            "project_rules": document.get("rules") if isinstance(document, dict) else None,
            # An agent without a login reaches its model with the lead's keys (their placeholders, the proxy puts the
            # key in on the wire there too); an agent with one brings its own provider.
            **({"api_keys": keys} if agent in NO_LOGIN_AGENTS and not on_server else {}),
            # On the run's LLM server (--llm): that server and its model, the run's way to it, no provider host,
            # no login (its launcher gives none with --llm); its command's options for that model.
            **({"llm": choice["llm"], "llm_options": other_llm_options(a),
                "agent_options": helper_agent_options(a, agent, choice["llm"], name)} if on_server else {}),
            "description": f"{agent} as a helper on {a.workspaces[0]}" + (
                f" (local: {choice['llm']})" if on_server else "")}
        if name not in a.mcp:
            a.mcp.append(name)


def check_mcp_names(a):
    """Every --mcp server of this start is checked before anything is made or started - a dry run says it too - and
    every problem at once, each with its fix (mcp.start_problems), instead of one at a time deep in the start
    (mcp.ensure_running), which left a session behind that failed the same way at every resume: the server is defined
    (built-in, sandbox-ai mcp add, a team's, the trusted project file's or a --helper's), what the start asks for it
    (--mcp-limits, --mcp-mount, --mcp-env), its folders, variables, secrets, image, VPN, and an instance of its name
    that runs with another definition (the start gets one of its own: said). a.mcp_instances: the instance of each
    server that is not its name."""
    names = [name for name in dict.fromkeys(a.mcp) if re.fullmatch(MCP_NAME, name)]
    a.mcp_instances = {}
    for option, key in (("--mcp-limits", "mcp_limits"), ("--mcp-mount", "mcp_mount"), ("--mcp-env", "mcp_env")):
        if getattr(a, key, None) and (a.probe or a.mcp_socket_dir):
            raise ValueError(f"{option} is for an agent's start with --mcp, not for a probe or an MCP server's sandbox")
    mcp = load_mcp_module() if names or any(getattr(a, key, None) for key in ("mcp_limits", "mcp_mount", "mcp_env")) \
        else None
    for option, key, parse, what in (("--mcp-limits", "mcp_limits", "start_limits", "limits"),
                                     ("--mcp-mount", "mcp_mount", "start_mounts", "folders"),
                                     ("--mcp-env", "mcp_env", "start_env", "variables")):
        if not getattr(a, key, None):
            continue
        with contextlib.suppress(ValueError):  # (start_problems says what is wrong with a value)
            for name in getattr(mcp, parse)(a):
                if name not in names:
                    print(f"agent-sandbox: {option} {name}: this start does not use the MCP server {name} (--mcp "
                          f"{name}); its {what} are not used", file=sys.stderr)
    if mcp is not None and getattr(a, "mcp_env", None) and not (a.probe or a.mcp_socket_dir) and \
            (a.session is None or a.dry_run):  # (a session's supervisor says it, relayed to its terminal: once)
        for text in mcp.code_env_warnings(a):  # your choice: set, the risk named
            warner()(text)
    if a.probe or a.mcp_socket_dir or not names:
        if mcp is not None and not names:
            for parse in ("start_limits", "start_mounts", "start_env"):
                getattr(mcp, parse)(a)  # a value that is not valid is refused all the same
        a.image_fixes = []
        images = [] if a.mcp_socket_dir else start_image_problems(a)
        if images:
            raise missing_error(load_mcp_module().problems_text(images, about="this start"), a.image_fixes)
        return
    mcp_auto_update(a, names)  # (before the definitions are read: they carry the image the start runs)
    servers = {**mcp.definitions(getattr(a, "project_document", None)),
               **(getattr(a, "helper_definitions", None) or {})}
    if offer_network_switch(a, mcp, names, servers):  # (an egress-all server kept to its target: read again)
        servers = {**mcp.definitions(getattr(a, "project_document", None)),
                   **(getattr(a, "helper_definitions", None) or {})}
    with contextlib.suppress(ValueError):  # (start_problems says what is wrong with a value)
        for name in mcp.start_limits(a) if getattr(a, "mcp_limits", None) else ():
            if name in names and mcp.is_endpoint(servers.get(name)):  # (review 0.2.92 launcher r1: an instance)
                print(f"agent-sandbox: --mcp-limits {name}: {name} is reached at its endpoint "
                      f"({printable(str(servers[name].get('endpoint')))}): it runs no container here, so its limits "
                      "are not used", file=sys.stderr)
    missing = [name for name in names if name not in servers]
    hints, fixes = [], []
    # One the workspace's project file defines while the start reads no project file (--no-config): the start
    # without it is offered (a choice of yours) - also in a dry run, whose refusal the app's Board reads: nothing is
    # looked up for it. No catalog is asked for such a server.
    own_fix, own_names = project_fix(a, missing) if missing else (None, [])
    listed = [name for name in missing if name not in own_names]
    if listed and (not a.dry_run or getattr(a, "fix_plan", False)):
        # One that its catalog lists without a signed image yet (pending): built here from its source, asked first
        # on a terminal - else the refusal names the command that builds it (mcp_build_offers). Not in a dry run:
        # the app's and the Board's checks are dry runs, often, and must not wait for the catalogs' download (the
        # app reads them itself before a start and asks there).
        read = {}

        def catalogs():  # (the catalogs read once - over the network - for the hints and for the fixes)
            if not read:
                try:
                    read["entries"] = mcp.catalog_entries()
                except Exception as exc:  # noqa: BLE001 - said by who asked
                    read["error"] = exc
            if "error" in read:
                raise read["error"]
            return read["entries"]
        _added, hints = mcp_build_offers(a, mcp, listed, catalogs=catalogs)
        # What adds each (fixes.py): from its signed catalog, or built here unsigned - offered with everything else
        # the start lacks (asked once on a terminal, done by --fix), each as its security mode takes it.
        fixes = mcp_fixes(a, mcp, listed, catalogs=catalogs)
    if own_fix is not None:
        fixes = [own_fix, *fixes]
    problems = [unknown_mcp_message(a, missing, servers) + "".join(f". {hint}" for hint in hints)] if missing else []
    # Every image is asked of Podman at once, each `podman image exists` in a thread of its own (one after another,
    # a start with three image servers waited for four Podman starts): the agent's own (asked meanwhile, answered
    # below) and those of its servers (start_problems takes the answers; one it did not foresee it asks itself).
    asked = [image for image in dict.fromkeys(
        servers[name]["image"] for name in names if isinstance(servers.get(name), dict) and
        isinstance(servers[name].get("image"), str) and not ("rootfs" in servers[name] and a.backend == "bwrap"))] \
        if os.environ.get(IMAGE_CHECK_OFF) != "1" and shutil.which("podman") else []  # (else: none asked)
    a.image_fixes = []  # (what makes each image that is not there: start_image_problems notes it)
    agent_images = in_background(start_image_problems, a, what="whether Podman has the start's own images") \
        if asked else (lambda: start_image_problems(a))
    answers = in_threads({image: (lambda image=image: mcp.image_present(image)) for image in asked})

    def present(image):
        answer = answers.get(image, present)  # (present: not asked; an exception: asked again, to raise it here)
        answer = answer if answer is None or isinstance(answer, bool) else mcp.image_present(image)
        if answer is True:  # (the start's servers do not ask Podman for it again: mcp.image_there_before)
            a.mcp_images_there = {**getattr(a, "mcp_images_there", {}), image: time.monotonic()}
        return answer
    found, instances, notes = mcp.start_problems(a, names, servers, present=present, fixes=fixes)
    problems += found
    if any(mcp.hostinit_module().MISSING in problem for problem in found):
        # A server Podman would start with --init on a host without its init binary: the package, with the rest.
        fixes.append(FIXES.init_fix("an MCP server of this start"))
    images = agent_images()  # the agent's own image too: before any MCP server is started
    if problems or images:
        error = missing_error(mcp.problems_text(problems + images, **({"about": "this start"} if images else {})),
                              [*a.image_fixes, *fixes])
        error.checked = "mcp"  # (launch: this check has said all it finds - looking ahead does not run it again)
        raise error
    a.mcp_instances = instances
    with contextlib.suppress(Exception):  # (a newer image its catalog pins: said, the start goes on with its own)
        notes = [*notes, *mcp_update_notes(a)]
    with contextlib.suppress(Exception):  # (a targets server with nothing released: it reaches nothing - the command)
        notes = [*notes, *mcp.nothing_released_notes(
            {name: mcp.start_definition(name, a, servers)[1] for name in names if name in servers and (
                "image" in servers[name] or "rootfs" in servers[name])}, names)]
    for note in notes:
        print(f"agent-sandbox: {note}", file=sys.stderr)


IMAGE_CHECK_OFF = "SANDBOX_AI_MCP_NO_IMAGE_CHECK"  # =1: no image is asked of Podman before a start (tests' images)


def image_fix(a, agent, image):
    """How IMAGE, which the start A needs for AGENT, gets onto this host: its build (sandbox-ai build ...), else a
    pull."""
    if image == f"localhost/{agent}-sandbox:latest":
        return f"sandbox-ai build {agent}"
    if getattr(a, "image_variant", None) and image == f"localhost/{agent}-sandbox-{a.image_variant}:latest":
        # NAME@AGENT where the same name is a variant of another agent too (images.shown_target)
        try:
            spec = importlib.util.spec_from_file_location("images_for_fix", Path(__file__).resolve().parent / "images.py")
            images = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(images)
            target = images.shown_target(a.image_variant, agent)
        except Exception as exc:  # noqa: BLE001 - the name alone, as before
            LOG.debug("image", f"the variant {a.image_variant}'s name for its build is its name alone", exc)
            target = a.image_variant
        return f"sandbox-ai build --variant {target}"
    if team_image_agents(image) is not None:
        return load_team_image_module().build_command(team_image_agents(image))
    if image == CAIRN_IMAGE:
        return "sandbox-ai build cairn"
    if image == ARTEX_IMAGE:
        return "sandbox-ai build artex"
    if image == BROWSER_IMAGE:
        return "sandbox-ai build browser"
    if image == TORBROWSER_IMAGE:
        return "sandbox-ai build torbrowser"
    if image in OWN_VPN_IMAGES:  # (a VPN's container: vpn.agent_up builds a missing one as the agent's is built)
        return OWN_VPN_IMAGES[image]
    return f"podman pull {image}, or build it"


def start_image_problems(a):
    """[problem] of the images the start A needs that Podman of its host does not have - the agent's (its variant,
    the team's, an --image), its helpers', the browser's - each with how it gets there (image_fix), asked with
    `podman image exists` before anything is made: nothing is pulled at a start, and a start used to start its MCP
    servers first and fail at Podman's "image not known" afterwards. [] with Bubblewrap, without Podman here (the
    start says so later), for an MCP server's own sandbox, and with SANDBOX_AI_MCP_NO_IMAGE_CHECK=1."""
    checks = start_image_checks(a)
    found = checks()
    a.image_fixes = list(checks.fixes)  # (fixes.py: what makes each one - the refusal carries them)
    return found


def in_background(function, *args, what=None):
    """FUNCTION(*ARGS) begun in a thread of its own; the function returned waits for it and gives its result (or
    raises its exception). WHAT: what it does, in words, for its lines in launcher.log (begun, done in N s, failed);
    else the function's name."""
    outcome = {}
    what = what or getattr(function, "__qualname__", None) or repr(function)

    def run():
        begun = time.monotonic()
        LOG.debug("background", f"begun: {what}")
        try:
            outcome["result"] = function(*args)
            LOG.debug("background", f"done in {time.monotonic() - begun:.1f} s: {what}")
        except BaseException as exc:  # noqa: BLE001 - raised again where the result is asked for
            LOG.debug("background", f"failed after {time.monotonic() - begun:.1f} s: {what}", exc)
            outcome["error"] = exc
    thread = threading.Thread(target=run, daemon=True)
    thread.start()

    def result():
        thread.join()
        if "error" in outcome:
            raise outcome["error"]
        return outcome["result"]
    return result


def in_threads(calls):
    """{key: result} of CALLS ({key: function without arguments}), each run in a thread of its own, all at once (a
    call that raises gives its exception as its result); {} for none."""
    results = {}

    def run(key, call):
        try:
            results[key] = call()
        except Exception as exc:  # noqa: BLE001 - handed to the caller as the result
            results[key] = exc
    threads = [threading.Thread(target=run, args=item, daemon=True) for item in calls.items()]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def start_vpn_images(a):
    """{profile name: the image of its container} of the VPN profiles the start A runs: its own (--vpn) and those of
    the MCP servers it starts with a VPN of their own - sandbox-ai's Tor and VPN images, built by the start when
    missing (image_fix), before the servers behind them start. {} when none (or a profile cannot be read: the start
    says so where it is used)."""
    found = {}
    try:
        vpn = load_vpn_module()
        names = [a.vpn] if getattr(a, "vpn", None) else []
        if getattr(a, "mcp", None):
            servers = load_mcp_module().definitions(getattr(a, "project_document", None))
            names += [servers[n]["vpn"] for n in dict.fromkeys(a.mcp)
                      if isinstance(servers.get(n), dict) and isinstance(servers[n].get("vpn"), str)]
        for name in dict.fromkeys(names):
            profile = getattr(a, "vpn_profile", None) if name == getattr(a, "vpn", None) else None
            found[name] = vpn.image(profile or vpn.load_profile(name))
    except Exception as exc:  # noqa: BLE001 - a profile not read here is refused where it is used, with its reason
        LOG.debug("image", "the VPN images of the start could not all be read", exc)
    return found


def image_checks_apply(a):
    """Whether the start A asks Podman which of its images are there (start_image_checks)."""
    return not (a.backend != "podman" or os.environ.get(IMAGE_CHECK_OFF) == "1" or getattr(a, "mcp_socket_dir", None)
                or not shutil.which("podman"))


_IMAGE_PREFETCH = {}  # {Podman command: (thread, outcome)}: `podman image exists` of the agent's image, asked ahead
_REFRESH_PREFETCH = {}  # {image: (image_refresh module, its look_ahead)}: whether the image is outdated, asked ahead


def image_exists_run(a, image, what):
    """The answer of `podman image exists IMAGE`: {"result": CompletedProcess}, or {"error": the OSError or
    SubprocessError that ended it}. Exit status 0: there, 1: not there; anything else is Podman failing to answer."""
    try:
        return {"result": logged_run("image", what, podman_command(a, "image", "exists", image), ok=(0, 1),
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                     text=True, timeout=30, check=False)}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"error": exc}


def prefetch_image_check(a):
    """Begins the question whether the agent's image is there, in a thread of its own, once the start's options are
    settled (launch_once, before its folders are planned; validate for a start that did not): it is answered while
    the other checks run, and start_image_checks takes the answer (once) instead of asking again - for the same
    command only; a start whose image changed meanwhile asks as before. Beside it, whether the image is outdated
    (refresh_check: Podman's inspect of it, nothing begun) where the start looks at that. Asked once per start (A):
    validate takes what launch_once began. Nothing is asked where start_image_checks asks nothing. The command asked,
    or None."""
    image = getattr(a, "image", None)
    applies = bool(image) and image_checks_apply(a)
    key = tuple(podman_command(a, "image", "exists", image)) if applies else None
    if key is not None and getattr(a, "image_prefetched", None) == key and key in _IMAGE_PREFETCH:
        return key  # (begun for this start already)
    _IMAGE_PREFETCH.clear()  # (an answer of an earlier validate - a start that was refused and begins again - is stale)
    _REFRESH_PREFETCH.clear()
    if not applies:
        return None
    outcome = {}
    thread = threading.Thread(target=lambda: outcome.update(image_exists_run(a, image, f"is the image of {a.agent} there")),
                              daemon=True)
    _IMAGE_PREFETCH[key] = (thread, outcome)
    a.image_prefetched = key
    thread.start()
    outdated = refresh_image(a)
    if outdated is not None:
        try:
            refresh = load_refresh_module()
            _REFRESH_PREFETCH[outdated] = (refresh, refresh.look_ahead(outdated))
        except Exception as exc:  # noqa: BLE001 - refresh_check looks then, as before
            LOG.debug("image", "whether the start's image is outdated was not asked ahead", exc)
    return key


def take_prefetched_image_check(a, image):
    """The answer prefetch_image_check began for IMAGE (waited for), or None: none was asked for that command, or it
    was taken already - an answer is used once, so that a later question (after a build) asks Podman again."""
    entry = _IMAGE_PREFETCH.pop(tuple(podman_command(a, "image", "exists", image)), None)
    if entry is None:
        return None
    entry[0].join()
    return entry[1]


def start_image_checks(a):
    """start_image_problems, its Podman calls begun now (each image in a thread of its own) and its problems returned
    by the function given back, once they are answered: other checks run meanwhile."""
    if not image_checks_apply(a):
        def none():
            return []
        none.fixes = []
        return none
    wanted = {a.image: a.agent} if a.image else {}
    for helper in dict.fromkeys(getattr(a, "helper", None) or []):
        wanted.setdefault(f"localhost/{helper}-sandbox:latest", helper)
    if getattr(a, "cairn", False):
        wanted.setdefault(CAIRN_IMAGE, "Cairn's board")
    if getattr(a, "artex", False):
        wanted.setdefault(ARTEX_IMAGE, "ARTEX")
    if getattr(a, "browser", None) == "torbrowser":
        wanted.setdefault(TORBROWSER_IMAGE, "Tor Browser")
    elif getattr(a, "browser", None) or (getattr(a, "cairn", False) and not on_machine(a)):
        wanted.setdefault(BROWSER_IMAGE, "the browser")
    for name, image in start_vpn_images(a).items():  # (before the MCP servers behind it start: built here too)
        wanted.setdefault(image, f"the VPN {name}")
    answers, failed, build_failed = {}, {}, set()
    # An agent's image that is there but outdated: the start goes on with it, its build begins in the background
    # (image_refresh.py: one line, the next restart takes the new one). A missing one is built first, below.
    stale_note = refresh_check(a)

    def agent_of(image):
        return wanted.get(image, "the start")

    def exists(image):
        # Exit status 0: there, 1: not there; anything else is Podman failing to answer (its storage locked, its
        # user session missing, a remote connection down) - said as such, never as "not built".
        asked = take_prefetched_image_check(a, image) or image_exists_run(a, image,
                                                                          f"is the image of {agent_of(image)} there")
        if "error" in asked:
            return  # not known: the start says what Podman says (the failure is in launcher.log)
        result = asked["result"]
        if result.returncode in (0, 1):
            answers[image] = result.returncode == 0
            if result.returncode == 1:
                LOG.info("image", f"{image} (for {agent_of(image)}) is not on this host"
                                  + (f" (Podman at {a.podman_url})" if a.podman_url else ""))
        else:
            lines = [line for line in (result.stderr or "").strip().splitlines()
                     if line.strip() and not PODMAN_WARNING.match(line.strip())]
            failed[image] = (result.returncode, printable("\n".join(lines[-3:])))
    threads = [threading.Thread(target=exists, args=(image,), daemon=True) for image in wanted] \
        if len(wanted) > 1 else []
    for thread in threads:
        thread.start()
    for image in wanted if not threads else ():
        exists(image)  # one: asked here

    def problems():
        for thread in threads:
            thread.join()
        if getattr(a, "team_image_chosen", False) and answers.get(a.image) is False:
            # The team image with exactly the run's agents is not there: one that holds them all and more is taken.
            picked = pick_team_image(a.image, team_images_present(a))
            if picked != a.image:
                print(f"agent-sandbox: the team image {a.image} is not built; taking {picked}, which holds "
                      f"{', '.join(team(a))} as well", file=sys.stderr)
                LOG.info("image", f"{a.image} is not there: {picked} holds the run's agents")
                wanted[picked] = wanted.pop(a.image)
                answers.pop(a.image, None)
                answers[picked] = True
                a.image = picked
        for image, agent in list(wanted.items()):
            if answers.get(image) is False and will_build(a, agent, image):
                # A dry run (the app's check before a start) refuses nothing the start itself builds.
                print(f"agent-sandbox: the image {image} is not built for this user yet: the start builds it first "
                      f"({image_fix(a, agent, image)})", file=sys.stderr)
                answers[image] = True
            elif answers.get(image) is False:
                outcome = {}
                # Where the start asks first what it may make (a terminal, --fix: fixes_first), the image is built
                # by the fix plan after the human's yes - with everything else that is missing, in one question.
                if not fixes_first(a) and build_missing_image(a, agent, image, outcome):
                    answers[image] = True
                elif outcome.get("failed"):
                    build_failed.add(image)  # (its build ran just now and failed: said with the fix below)
        if answers.get(a.image) is True and stale_note is not None:
            note = stale_note()
            if note:
                print(f"agent-sandbox: {note}", file=sys.stderr)
                LOG.info("image", f"{a.image}: {note}")
        where = f" (Podman at {printable(a.podman_url)})" if a.podman_url else ""
        if any(answer is False for answer in answers.values()):
            where += podman_store_note(a)
        for image, agent in wanted.items():
            if answers.get(image) is False:
                LOG.warning("image", f"the start is refused: the image of {agent} ({image}) is not built on this "
                                     f"host{where}; the fix: {image_fix(a, agent, image)}")
            elif image in failed:
                LOG.warning("image", f"the start is refused: Podman could not say whether {image} (for {agent}) is "
                                     f"there: exit status {failed[image][0]}: {failed[image][1]}")
            elif image not in answers:
                LOG.warning("image", f"Podman gave no answer for {image} (for {agent}); the start goes on and Podman "
                                     "says what is wrong when the sandbox is made")
        return [f"The image of {agent} ({image}) is not built on this host{where} (nothing is pulled at a start): "
                f"{image_fix(a, agent, image)}" + ("\n  (its build failed just now - what it said is above: fix that "
                                                   "first)" if image in build_failed else "")
                if answers.get(image) is False else
                f"Podman could not say whether the image of {agent} ({image}) is there (podman image exists: exit "
                f"status {failed[image][0]}{': ' + failed[image][1] if failed[image][1] else ''})"
                + ("" if machine_fix(a) is not None else "; check the host with: sandbox-ai doctor")
                for image, agent in wanted.items() if answers.get(image) is False or image in failed]

    def checked():
        found = problems()
        # What makes each image that is not there (fixes.py): none with SANDBOX_AI_NO_AUTO_BUILD=1 (nothing is
        # made then, the refusal names the command as before), none for one whose build failed just now.
        checked.fixes = [] if os.environ.get(AUTO_BUILD_OFF) == "1" else \
            [image_fix_item(a, agent, image) for image, agent in wanted.items()
             if answers.get(image) is False and image not in build_failed]
        for item in list(checked.fixes):
            # (an --image of your own that is not here - yours to build: the start with the agent's own image is the
            # other way on, one question - dead-end round R11)
            if item["kind"] == "image" and item["verdict"] == "manual" and item["name"] == getattr(a, "image", None) \
                    and not getattr(a, "podman_url", None) and typed_count(a, "--image"):
                item["choice"] = f"image:{item['name']}"
                checked.fixes.append(without_options_fix(a, {"--image": 1}, item["missing"], item["choice"],
                                                         title="start with the agent's own image (without --image)"))
        engine = machine_fix(a) if failed else None  # (Podman did not answer: its machine stopped, on a Mac)
        if engine is not None:
            checked.fixes.append(engine)
        elif failed:  # (else what only the doctor can name: offered, not a line to copy)
            checked.fixes.append(doctor_fix("Podman could not say whether an image is there"))
        return found
    checked.fixes = []
    return checked


def refresh_image(a):
    """The image of the start A whose outdated state it looks at (refresh_check): its own image (an agent's or a
    variant); None where a start says nothing of it and begins no build: a dry run, another Podman (--podman-url), an
    MCP server's or a helper's sandbox, an image named with --image, an --offline start, or with
    SANDBOX_AI_NO_AUTO_BUILD=1 (user report 2026-12-28: a test copy's start rebuilt and replaced the user's image)."""
    image = getattr(a, "image", None)
    if not image or a.dry_run or a.podman_url or getattr(a, "mcp_socket_dir", None) or getattr(a, "helper_of", None) \
            or getattr(a, "image_given", False) or getattr(a, "offline", False) \
            or os.environ.get(AUTO_BUILD_OFF) == "1" or not str(image).startswith(f"localhost/{a.agent}-sandbox"):
        return None
    return image


def load_refresh_module():
    """image_refresh.py, a copy of its own for each start (its state file read anew); in a run (RUN_MODULES) with the
    run's images.py (services.py's), not a copy of its own with its doctor.py (1.1 MiB)."""
    if RUN_MODULES is not None:
        sys.modules.setdefault("sandbox_ai_images_for_image_refresh", load_services_module().images_module())
    spec = importlib.util.spec_from_file_location("sandbox_ai_image_refresh_for_start",
                                                  Path(__file__).resolve().parent / "image_refresh.py")
    refresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(refresh)
    return refresh


def refresh_check(a):
    """image_refresh.start_check of the start A's own image (refresh_image), begun now - with the row
    prefetch_image_check asked ahead, if it did -; None where a start says nothing of it and begins no build."""
    image = refresh_image(a)
    if image is None:
        return None
    ahead = _REFRESH_PREFETCH.pop(image, None)
    try:
        if ahead is not None:
            return ahead[0].start_check(image, row=ahead[1])
        return load_refresh_module().start_check(image)
    except Exception as exc:  # noqa: BLE001 - never a reason for a start to fail
        LOG.debug("image", "whether the start's image is outdated was not looked at", exc)
        return None


def machine_fix(a, platform=None, machine=None):
    """The fix when Podman could not answer on a Mac because its machine (the Linux VM it runs in) is not running -
    after a reboot it is stopped: `podman machine start NAME` (no root; the start goes on once it runs). None
    elsewhere, with another Podman service (--podman-url), or when the machine runs."""
    if (platform or sys.platform) != "darwin" or getattr(a, "podman_url", None):
        return None
    machine = podman_machine() if machine is None else machine
    name, state = machine.get("Name"), machine.get("State")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", name) or state == "running":
        return None
    return FIXES.fix("engine", "podman-machine", f"Podman's machine {name} is {printable(str(state or 'not running'))}",
                     "start it (podman machine start)", [["podman", "machine", "start", name]], duration="~30 s")


AUTO_BUILD_OFF = "SANDBOX_AI_NO_AUTO_BUILD"  # =1: a start builds no missing image of its own (tests)


def team_images_present(a):
    """The names of the team images Podman of the start A has ([] when it cannot say)."""
    try:
        done = logged_run("image", "which team images are there", podman_command(
            a, "images", "--format", "{{.Repository}}:{{.Tag}}"), stdin=subprocess.DEVNULL, capture_output=True,
            text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    if done.returncode != 0:
        return []
    return [name for name in dict.fromkeys(line.strip() for line in done.stdout.splitlines())
            if team_image_agents(name) is not None]


def will_build(a, agent, image):
    """In a dry run: the start without --dry-run would build IMAGE itself (build_missing_image) - not in the dry
    run of --fix-plan, which lists it as what the start lacks."""
    return bool(a.dry_run) and image_fix(a, agent, image).startswith("sandbox-ai build ") and not a.podman_url \
        and os.environ.get(AUTO_BUILD_OFF) != "1" and not getattr(a, "fix_plan", False)


def internal_start(a):
    """A start nobody typed: a session's supervisor, an MCP server's own sandbox, a helper's - they ask nothing and
    fix nothing by themselves (the start that made them did)."""
    return bool(getattr(a, "tmux_socket_dir", None) or getattr(a, "mcp_socket_dir", None)
                or getattr(a, "helper_of", None))


def fixes_first(a):
    """What this start lacks is made by its fix plan (fixes.py: asked on a terminal, or --fix, or only listed for
    --fix-plan), not silently on the way: a start typed on a terminal, or with --fix or --fix-only. Elsewhere (a
    script without --fix, a session's supervisor) the start builds its own missing image itself, as before."""
    if internal_start(a) or os.environ.get(AUTO_BUILD_OFF) == "1":
        return False
    return bool(getattr(a, "fix", False) or getattr(a, "fix_only", None) or getattr(a, "fix_plan", False)
                or getattr(a, "fix_collect", False) or (not a.dry_run and FIXES.on_terminal()))


def image_fix_item(a, agent, image):
    """The fix for IMAGE, which the start A needs for AGENT and Podman does not have: sandbox-ai's own images are
    built (the pinned, checked build of `sandbox-ai build`); an image you named from a registry is pulled - nobody
    reviewed it, said so; a local image of yours is yours to build. Its id: image:AGENT for the agent's own image,
    else image:REFERENCE."""
    how = image_fix(a, agent, image)
    lacking = f"the image of {agent} ({image}) is not built on this host"
    name = agent if image == f"localhost/{agent}-sandbox:latest" else image  # (image:claude; another by its name)
    if a.podman_url:
        return FIXES.fix("image", name, lacking, "build it where that Podman runs",
                         manual=f"the start uses another Podman service ({a.podman_url}), which builds nothing here")
    if how.startswith("sandbox-ai build "):
        return FIXES.fix("image", name, lacking, "build it", [how.split()],
                         duration="~5 min" if image == f"localhost/{agent}-sandbox:latest" else "some minutes")
    if image.startswith("localhost/"):
        return FIXES.fix("image", name, f"the image {image} is not on this host", "build it",
                         manual="an image of your own: build it as you made it")
    return FIXES.fix("image", name, f"the image {image} is not on this host", "pull it from its registry",
                     [["podman", "pull", image]], duration="a download", unsigned=True,
                     security="an image nobody reviewed is pulled, and the agent runs in it")


def build_missing_image(a, agent, image, outcome=None):
    """True once IMAGE, one of sandbox-ai's own images (image_fix: sandbox-ai build ...) that the start A needs and
    Podman does not have, is built now - the same pinned, checked build as `sandbox-ai build`, its progress on
    standard error - and Podman then has it. False (the start says what is missing and how to build it) for an
    image that is pulled, a dry run, a remote Podman (--podman-url), with SANDBOX_AI_NO_AUTO_BUILD=1, or when the
    build fails (then OUTCOME, a dict if given, gets "failed": True)."""
    fix = image_fix(a, agent, image)
    if not fix.startswith("sandbox-ai build ") or a.dry_run or a.podman_url or os.environ.get(AUTO_BUILD_OFF) == "1":
        LOG.info("image", f"{image} (for {agent}) is not built here automatically: " + (
            "it is pulled, not built" if not fix.startswith("sandbox-ai build ") else "a dry run" if a.dry_run else
            "a remote Podman (--podman-url)" if a.podman_url else f"{AUTO_BUILD_OFF}=1"))
        return False
    launcher = Path(__file__).resolve().with_name("main.py")
    print(f"agent-sandbox: the image {image} is not built for this user yet: building it now ({fix}; once, a few "
          "minutes)", file=sys.stderr)
    try:
        built = logged_run("image", f"build of {image} for {agent} (the start waits for it)",
                        [sys.executable, "-I", str(launcher), *fix.split()[1:]], stdin=subprocess.DEVNULL,
                        stdout=2, check=False).returncode == 0
        there = built and logged_run("image", f"is {image} there after its build", podman_command(a, "image", "exists", image),
                                  ok=(0, 1), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=30, check=False).returncode == 0
        LOG.info("image", f"{image} built for the start" if there else
                 f"the build of {image} failed (its output above, on the terminal or in supervisor.log)" if not built
                 else f"{image} was built, but Podman of this start does not have it (another image store?)")
        if not built and outcome is not None:
            outcome["failed"] = True
        return there
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        LOG.warning("image", f"the build of {image} could not run", exc)
        return False


def podman_store_note(a):
    """" (Podman's image store: PATH, user NAME)" - where the start looked for an image it did not find, so a build
    into another store (another user, HOME, XDG_DATA_HOME or containers configuration than the start's) shows; ""
    when Podman does not say."""
    try:
        result = logged_run("image", "where Podman keeps its images",
                         podman_command(a, "info", "--format", "{{.Store.GraphRoot}}"), stdin=subprocess.DEVNULL,
                         capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    root = (result.stdout or "").strip().splitlines()[-1:] if result.returncode == 0 else []
    if not root:
        return ""
    try:
        user = pwd.getpwuid(os.getuid()).pw_name
    except (KeyError, OSError):
        user = str(os.getuid())
    return f" (Podman's image store: {printable(root[0])}, user {printable(user)})"


MCP_BUILD_PLACEHOLDER = "localhost/sandbox-ai-mcp-planned@sha256:" + "0" * 64  # (the mode's check of a planned one)


def mcp_mode_refusal(a, name, definition):
    """Why the security mode of the start A refuses the MCP server NAME were it DEFINITION (a server not added yet:
    one its catalog lists without a signed image, built only when the mode takes it), else None - the mode's own
    rules (modes.widening) asked with that definition among the defined ones."""
    l = launcher_namespace()
    loaded = l.load_mcp_module

    class Planned:
        def __getattr__(self, attribute):
            return getattr(loaded(), attribute)

        @staticmethod
        def definitions(project=None):
            return {**loaded().definitions(project), name: definition}
    l.load_mcp_module = Planned
    for given, why in MODES.widening(l, a, a.mode):
        if given.startswith("--mcp ") and name in given.split()[1::2]:
            other = MODES.laxer(l, a, given, a.mode, None)  # (an offer never widens the mode: the laxer one is named)
            return f"the security mode {a.mode} refuses it ({why})" + (
                f"; the mode {other} takes it (--mode {other})" if other else "")
    return None


def mcp_build_offers(a, mcp, missing, ask=None, catalogs=None):
    """(names added, hints) for the MCP servers MISSING of the start A that a catalog lists without a signed image yet
    (pending: reviewed, not published): on a terminal (ASK: the question, for tests) each is offered to be built here
    from its source at the catalog's exact commit and added unsigned (mcp add NAME --build: what, which commit, the
    archive's hash - asked; a no builds nothing) - never in a dry run, with a remote Podman, or where the security
    mode would refuse the server anyway (check_mcp_names does not ask in a dry run at all). HINTS: for the refusal,
    the command that builds each one not built (or why it cannot be). A server in no catalog gets no hint
    (unknown_mcp_message says how to add one)."""
    try:
        entries, _problems = (catalogs or mcp.catalog_entries)()
        builder = mcp.build_module()
        pending = {name: builder.pending_entry(entries, name) for name in missing}
    except Exception as exc:  # noqa: BLE001 - only for the offer: the refusal stands as it is without it
        LOG.debug("mcp", "the MCP catalogs could not be read for the missing servers", exc)
        return [], []
    added, hints = [], []
    # (asked only where a question is given: a start asks about everything it lacks at once - mcp_fixes, fixes.py)
    terminal = ask is not None
    mounts = mcp.start_mounts(a) if getattr(a, "mcp_mount", None) else {}
    for name in missing:
        if not isinstance(pending.get(name), tuple):
            continue
        prefix, entry = pending[name]
        unsigned = (entry.get("_signature") or {}).get("state") != "good"
        given = [f"{target}={value['host']}" + (f":{value['mode']}" if value.get("mode") else "")
                 for target, value in mounts.get(name, {}).items() if value["host"] not in mcp.FOLDER_MARKERS]
        command = (f"sandbox-ai mcp add {name} --build" + (" --unsigned" if unsigned else "")
                   + "".join(f" --mount {printable(value)}" for value in given))
        refused = mcp_mode_refusal(a, name, {"image": MCP_BUILD_PLACEHOLDER,
                                             "network": "full" if entry.get("network") in ("full", "lan") else
                                             str(entry.get("network") or "none")})
        if refused:
            hints.append(f"{name}: its catalog has no signed image of it yet, and {refused}")
            continue
        if getattr(a, "mode", None) in FIXES.STRICT:
            # An offer never widens the mode: built here it would be an unsigned server (fixes.judge).
            hints.append(f"{name}: its catalog ({mcp.catalog_label(entry.get('_catalog') or prefix)}) lists it, but "
                         f"has no signed image of it yet; built here it would be an unsigned server, which is not "
                         f"offered in the security mode {a.mode} - the mode {FIXES.LAXER} takes it (--mode "
                         f"{FIXES.LAXER})")
            continue
        hint = (f"{name}: its catalog ({mcp.catalog_label(entry.get('_catalog') or prefix)}) lists it, but has no "
                f"signed image of it yet - `{command}` builds it here from its reviewed source (the commit asked "
                "first) and adds it unsigned; then start again")
        if a.dry_run or getattr(a, "podman_url", None) or not terminal:
            hints.append(hint)
            continue
        question = ask
        if question is None:
            def question(text):
                print(f"agent-sandbox: {printable(text)}", file=sys.stderr)
                try:
                    return input("agent-sandbox: build it? [y/N] ").strip().lower() in ("y", "yes", "j", "ja")
                except EOFError:
                    return False
        print(f"agent-sandbox: the MCP server {name} is not added here; its catalog lists it without a signed image "
              "yet, so it can be built here from its source (asked next)", file=sys.stderr)
        def terms_question(text):
            # (a license's terms: shown and asked before anything is downloaded or built; a test's ask takes them too)
            return ask(text) if ask is not None else mcp.terms_module().terminal_question(text)
        try:
            builder.build_and_add(f"{prefix}:{name}", {"mounts": given}, unsigned=unsigned, confirm=question,
                                  confirm_terms=terms_question, out=lambda text: print(text, file=sys.stderr))
        except ValueError as exc:  # (declined, refused, or its build failed: said, with the log's end)
            LOG.info("mcp", f"{name} not built for the start: {str(exc).splitlines()[0]}")
            hints.append(f"{name} is not built: {exc}" if "not confirmed" not in str(exc) else hint)
            continue
        added.append(name)
    return added, hints


def keep_at_stop_default():
    """Your default keep_at_stop (KEEP_AT_STOP: ask, save, off): what a stop does with what the run got that its
    project file lacks; "ask" when it is not set or the defaults file cannot be read."""
    try:
        document = json.loads(read_config_bytes(defaults_file(), 1 << 16).decode())
        value = document.get("keep_at_stop") if isinstance(document, dict) else None
    except (OSError, ValueError, RecursionError, AttributeError):
        value = None
    return value if value in KEEP_AT_STOP else KEEP_AT_STOP[0]


def again_at_resume_default():
    """Your default again_at_resume (AGAIN_AT_RESUME: ask, yes, off): what a resume or restart does with what the
    session's last run released for the run; "ask" when it is not set or the defaults file cannot be read."""
    try:
        document = json.loads(read_config_bytes(defaults_file(), 1 << 16).decode())
        value = document.get("again_at_resume") if isinstance(document, dict) else None
    except (OSError, ValueError, RecursionError, AttributeError):
        value = None
    return value if value in AGAIN_AT_RESUME else AGAIN_AT_RESUME[0]


def fix_questions_default():
    """Your default fix_questions (fixes.QUESTIONS: all, each) for a live action's question; "all" when it is not
    set or the defaults file cannot be read (a start says why)."""
    try:
        document = json.loads(read_config_bytes(defaults_file(), 1 << 16).decode())
        value = document.get("fix_questions") if isinstance(document, dict) else None
    except (OSError, ValueError, RecursionError, AttributeError):
        value = None
    return value if value in FIXES.QUESTIONS else FIXES.QUESTIONS[0]


def offer_fixes(error, mode=None, about="this command", again="run it again", terminal=None, read=None, yes=False,
                flag=None):
    """What a live action (mcp attach, toolchain attach, kits attach) does with the refusal ERROR that carries fixes
    (fixes.py), as a start does: on a terminal the fixes are listed and asked about (your fix_questions), done with
    their output, and the ids done returned - the action is then tried again; declined, without a terminal, or with
    only what sandbox-ai cannot do: a ValueError with the commands that fix it. MODE: the security mode of the run it
    acts on (an offer never widens it). YES (the action's --yes, named FLAG in its refusal): what it needs done
    without asking, as a start's --fix (never a choice: a license stays yours). The command's --fix (fixes.assumed:
    main.FIX_ANSWERS) is that yes too - one flag for "do what it lacks" on every command (dead-end audit r5, T6).
    READ: the answers (tests)."""
    fixes = getattr(error, "fixes", None) or []
    began = []
    yes = bool(yes) or FIXES.assumed()

    def out(text):
        if str(text).startswith("fix "):
            began.append(text)
        FIXES.say(text)
    try:
        return FIXES.resolve(str(error), fixes, mode=mode or MODES.DEFAULT, questions=fix_questions_default(),
                             fix_all=bool(yes), terminal=terminal, read=read, printable=printable, about=about,
                             again=again, flag=flag, out=out)
    except ValueError as exc:
        if not began:  # (nothing ran: the refusal keeps its structure for --json - live_refusal)
            exc.fixes, exc.refused, exc.mode = list(fixes), str(error), mode
            for key in ("code", "restart", "resume"):
                if getattr(error, key, None) is not None:
                    setattr(exc, key, getattr(error, key))
        raise


# what a live action's refusal is, for programs (live_refusal); canary-paused: fixes.canary_gate's - a canary paused
# it, and only the human's explicit answer (sandbox-ai canaries resume NAME, after a question that names it) goes on
LIVE_CODES = ("fixes", "paused", "restart", "refused", "canary-paused", "starting")  # (starting: waited for)
LIVE_REASONS = {"paused": "paused", "too-old": "restart", "remote": "restart"}  # mcp.NotLive's reasons as codes


def live_refusal(error, mode=None, restart=None, resume=None):
    """A live action's refusal ERROR (mcp/toolchain/kits/plugins attach, workspace add, devices add) as one JSON object
    for programs - the app and the web read it, as a start's {"refused", "fixes"} line: {"ok": false, "error" and
    "refused" (the refusal, without its lines to copy), "code" (LIVE_CODES: fixes - FIXES make what it lacks, then the
    action again; paused - resume RESUME first; restart - only the new start RESTART (the words after sandbox-ai)
    gives it; refused - nothing does; starting - its supervisor did not come up in the time waited), "restart", "resume", "fixes" (fixes.plan_json's, judged by the run's security
    MODE)}. RESTART, RESUME: the caller's words where the refusal names none itself."""
    fixes = list(getattr(error, "fixes", None) or [])
    code = getattr(error, "code", None) or LIVE_REASONS.get(getattr(error, "reason", None))
    words = getattr(error, "restart", None) or (restart if code == "restart" else None)
    if code in ("paused", FIXES.CANARY_CODE) and resume is None:
        resume = getattr(error, "resume", None)
    if code not in LIVE_CODES:
        code = "fixes" if fixes else "restart" if words else "refused"
    plan = FIXES.plan_json(fixes, mode or getattr(error, "mode", None) or MODES.DEFAULT,
                           fix_questions_default())["fixes"] if fixes else []
    text = printable(str(getattr(error, "refused", None) or error))
    return {"ok": False, "error": text, "refused": text, "code": code,
            "restart": [str(word) for word in words] if words else None,
            "resume": str(resume) if code in ("paused", FIXES.CANARY_CODE) and resume else None, "fixes": plan,
            **({"canary": printable(str(getattr(error, "canary", "") or ""))} if code == FIXES.CANARY_CODE else {})}


def live_refused(error, mode=None, restart=None, resume=None, out=print):
    """ERROR said as live_refusal's JSON in one line on standard output (OUT); 1, the exit status of a refusal."""
    out(json.dumps(live_refusal(error, mode=mode, restart=restart, resume=resume)))
    return 1


def bwrap_agent_fixes(a, binary):
    """The fixes (fixes.py) for an agent's executable BINARY that this host does not have, with Bubblewrap (which
    runs the host's own agent): a choice - the same start with Podman instead (the agent comes with its image: built
    when it is not), or the agent installed on this host (its npm package where sandbox-ai knows it: shown, never
    run - a global npm install is yours to do)."""
    name = Path(str(binary)).name
    found = []
    if shutil.which("podman") and not getattr(a, "probe", False):
        found.append(FIXES.fix("option", "backend-podman", f"{name}, the agent's executable, is not installed on "
                                                           "this host (Bubblewrap runs the host's own agent)",
                               "start it with Podman instead: the agent comes with its image",
                               options={"add": ["--backend", "podman"], "remove": ["--backend"]},
                               choice=f"executable:{name}"))
    try:
        spec = importlib.util.spec_from_file_location("images_for_executable", HERE / "images.py")
        images = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(images)
        package = images.AGENT_PACKAGES.get(name)
    except Exception as exc:  # noqa: BLE001 - the package not named then
        LOG.debug("fixes", "the agents' npm packages were not read", exc)
        package = None
    found.append(FIXES.fix("tool", name, f"{name}, the agent's executable, is not installed on this host",
                           "install it on this host", [["npm", "install", "-g", package]] if package else [],
                           manual="an agent on this host is yours to install" + ("" if package else
                                                                                  f" (its own installer: see {name}'s "
                                                                                  "documentation)"),
                           choice=f"executable:{name}" if found else ""))
    return found


def missing_error(message, fixes):
    """The refusal MESSAGE as a FIXES.Missing when something makes what it lacks (FIXES), else as the ValueError it
    always was."""
    return FIXES.Missing(message, fixes) if fixes else ValueError(message)


def mcp_fixes(a, mcp, missing, catalogs=None):
    """The fixes (fixes.py) for the MCP servers MISSING of the start A, by the catalogs: one a signed catalog has
    with its image is added from it; one it lists without a signed image yet (pending) is built here from its
    reviewed source and added UNSIGNED; one of an unsigned catalog is added --unsigned (said so); each with the
    folders the start gives it (--mcp-mount; a folder it does not give is the server's default: /work an exchange
    folder of the session, any other a folder of its own - said), the variables its entry requires declared (--env NAME), and
    refused where the security mode would not take the server. One `mcp add` would refuse otherwise is shown with
    its command and why, not done; one in several catalogs or in none likewise. [] when the catalogs cannot be read, or with a
    remote Podman (--podman-url). A remote server's preset (mcp_remote.REMOTE_PRESETS: elevenlabs) is added as its
    preset - no catalog lists it, nothing is pulled (dead-end round R20: "define it yourself")."""
    found = []
    with contextlib.suppress(Exception):  # (only for the offer)
        presets = mcp.remote_module().REMOTE_PRESETS
        for name in [name for name in missing if name in presets]:
            preset = presets[name]
            found.append(FIXES.fix("mcp", name, f"the MCP server {name} is not added on this host",
                                   f"add the remote server {name} ({preset['url']}; its relay reaches it from this "
                                   "host, nothing is pulled)" + (", then log in to it in your browser"
                                                                 if preset.get("login") == "oauth" else ""),
                                   [["sandbox-ai", "mcp", "add", name]], duration="seconds"))
        missing = [name for name in missing if name not in presets]
    if not missing:
        return found
    if getattr(a, "podman_url", None):
        return found
    try:
        entries, _problems = (catalogs or mcp.catalog_entries)()
        builder = mcp.build_module()
        mounts = mcp.start_mounts(a) if getattr(a, "mcp_mount", None) else {}
    except Exception as exc:  # noqa: BLE001 - only for the offer: the refusal stands as it is without it
        LOG.debug("mcp", "the MCP catalogs could not be read for what adds the missing servers", exc)
        return found
    for name in missing:
        lacking = f"the MCP server {name} is not added on this host"
        matches = [(prefix, entry) for prefix, entry in entries if entry.get("name") == name]
        chosen = (getattr(a, "preset_catalogs", None) or {}).get(name)
        named = name
        if len(matches) > 1 and any(prefix == chosen for prefix, _ in matches):
            # In several catalogs, and the preset named the one it means (mcp:binwalk): that one, by that name.
            matches, named = [(prefix, entry) for prefix, entry in matches if prefix == chosen], f"{chosen}:{name}"
        alias = ""
        if not matches:
            # CATALOG-ENTRY (hub-binwalk): the entry of that catalog under that name - how both catalogs' binwalk, capa
            # or radare2 are had side by side (mcp add hub:binwalk --as hub-binwalk).
            prefix, _, entry_name = name.partition("-")
            twin = [(other, entry) for other, entry in entries if other == prefix and entry.get("name") == entry_name]
            if entry_name and len(twin) == 1:
                matches, named, alias = twin, f"{prefix}:{entry_name}", name
        if not matches:
            found.append(FIXES.fix("mcp", name, lacking, "define it yourself, or start without it",
                                   manual="no catalog lists it (sandbox-ai mcp catalog)"))
            continue
        # In several catalogs (mcp:binwalk and hub:binwalk): one question, each catalog's add one answer of it
        # (audit 5 F11: it was a manual line "choose one" with nothing to choose).
        several = len(matches) > 1
        for prefix, entry in matches:
            way = {"choice": f"catalog:mcp:{name}", "ident": f"mcp:{prefix}:{name}"} if several else {}
            if several:
                named, alias = f"{prefix}:{name}", ""
            state = (entry.get("_signature") or {}).get("state")
            label = mcp.catalog_label(entry.get("_catalog") or prefix)
            if state == "bad":
                found.append(FIXES.fix("mcp", name, lacking, "nothing of that catalog is used",
                                       manual=f"the signature of its catalog ({label}) does not verify", **way))
                continue
            pending = isinstance(builder.pending_entry(entries, named), tuple)
            # (only a folder of this machine: the start's own word - workspace, exchange, empty - is that start's, applied
            # at its start; the server is added with its default and never takes the project for every later start)
            given = [f"{target}={value['host']}" + (f":{value['mode']}" if value.get("mode") else "")
                     for target, value in mounts.get(name, {}).items() if value["host"] not in mcp.FOLDER_MARKERS]
            # A folder the start does not give needs no --mount: `mcp add` gives it its default (/work: an exchange folder of
            # the session, any other a folder of the server's own), said in the fix. A variable its entry requires is
            # declared with it (--env NAME: read from your environment or the secret NAME when the server starts).
            try:
                terms = mcp.terms_module().checked(entry)
            except ValueError as exc:  # (a catalog's malformed terms: the entry is not used - said, never taken for none)
                found.append(FIXES.fix("mcp", name, lacking, "nothing of that entry is used", manual=str(exc), **way))
                continue
            asked_terms = terms if terms is not None and not mcp.terms_module().accepted(terms) else None
            # (the variable its license terms name is given by their acceptance, not read from your environment)
            required = [v["name"] for v in entry.get("env", []) if isinstance(v, dict) and v.get("required")
                        and isinstance(v.get("name"), str) and not (terms and v["name"] == terms["accept_env"])]
            command = ["sandbox-ai", "mcp", "add", named, *(["--as", alias] if alias else []),
                       *(["--build", "--yes"] if pending else []),
                       *(["--accept-terms"] if asked_terms else []),
                       *(["--unsigned"] if state != "good" else []),
                       *(word for value in given for word in ("--mount", value)),
                       *(word for variable in required for word in ("--env", variable))]
            network = str(entry.get("network") or "none")
            refused = mcp_mode_refusal(a, name, {"image": MCP_BUILD_PLACEHOLDER,
                                                 "network": "full" if network in ("full", "lan") else network})
            problem, folders = None, ""
            if not refused:
                try:  # (what `mcp add` would refuse before anything is pulled or built - shown then, never guessed)
                    planned = mcp.definition_from_entry(
                        {**entry, "kind": "oci", "image": entry.get("image") or MCP_BUILD_PLACEHOLDER,
                         **({"digest": "sha256:" + "0" * 64} if pending else {})}, given,
                        [*required, *([f"{terms['accept_env']}={terms['accept_value']}"] if terms else [])])
                    folders = mcp.folders_text(name, planned)
                except ValueError as exc:
                    problem = str(exc)
            if pending:
                title = "build it here from its reviewed source (the catalog's repository at the catalog's commit) and add it"
                security = "nobody signed the image that is built here; it is shown as unsigned wherever it appears"
            elif state != "good":
                title = f"add it from its catalog ({label}), which is not signed"
                security = "nobody vouched for that catalog's entry"
            else:
                title = f"add it from its signed catalog ({label}; its image is pulled by digest)"
                security = ""
            if alias:
                title += f", under the name {alias}"
            if network != "none" and not refused:
                title += f", with network ({network}" + (f": {', '.join(map(str, entry.get('hosts') or []))}"
                                                           if network == "allowlist" else "") + ")"
            if folders:  # (where its folders are: the start's own --mcp-mount, else their defaults)
                title += f"; its folders - {folders}"
            if required:
                title += (f"; its variable{'s' if len(required) > 1 else ''} {', '.join(required)} from your environment "
                          "or the secret of that name")
            if asked_terms:
                # License terms are yours to accept: a question of its own (No first), never done by --fix or "Fix all",
                # not offered in high and paranoid; its yes is the acceptance, kept once for your user (mcp_terms.py).
                title = f"accept the {asked_terms['name']} and " + title
                security = (f"by this you accept the {asked_terms['name']} ({asked_terms['url']}): {asked_terms['summary']}"
                            + (f"; {security}" if security else ""))
            found.append(FIXES.fix("mcp", name, lacking, title, [command], duration="minutes" if pending else "a download",
                                   unsigned=pending or state != "good", security=security,
                                   refused=refused or "", manual="" if refused or not problem else problem,
                                   **({"choice": f"license:mcp:{name}", "terms": f"mcp:{name}"} if asked_terms else {}),
                                   **way))
    return found


def unknown_mcp_message(a, missing, servers):
    """What a start that names the MCP servers MISSING (not among SERVERS) is told: which ones, which are defined, and
    - when the project file of its workspace defines one but is not read (--no-config) - why."""
    text = f"Unknown MCP server: {', '.join(missing)}; defined: {', '.join(sorted(servers)) or 'none'}"
    path, named = unread_project_servers(a, missing)
    if named:
        why = "it is started with --no-config" if a.no_config else "it reads another configuration"
        text += (f". {printable(str(path))} defines {', '.join(named)}, but this start reads no project file there "
                 f"({why}): start it without --no-config once that file is trusted (sandbox-ai wizard trust FILE)")
    return (text + "; add a server with sandbox-ai mcp add (sandbox-ai mcp catalog lists the catalogs' servers), "
            "or start without it")


def this_machine():
    """"this machine (NAME)": where a folder is checked is said by its name too - a start on another host (sandbox-ai
    hosts run, the app's Board on a host) checks there, and "this machine" alone was read as the human's (as
    mcp.this_machine)."""
    try:
        name = "".join(c for c in socket.gethostname() if c.isprintable() and not c.isspace())[:64]
    except OSError:
        name = ""
    return f"this machine ({name})" if name else "this machine"


def unread_project_servers(a, missing):
    """(the project file of the start A's first workspace, the names of MISSING it defines as its MCP servers) when
    this start reads no project file (--no-config, --config FILE): what unknown_mcp_message says and project_fix
    offers. (None, []) otherwise. Only the names are taken from that file: it is not trusted here, nothing of it is
    used."""
    if getattr(a, "project_document", None) or not getattr(a, "workspaces", None):
        return None, []
    path = Path(a.workspaces[0] or ".").expanduser() / CONFIG_NAME
    try:
        own = None
        if path.is_file():
            with open(path, "rb") as stream:
                own = json.loads(stream.read(CONFIG_LIMIT)).get("mcp_servers")
    except (OSError, ValueError, AttributeError, RecursionError):
        own = None
    named = [name for name in missing if isinstance(own, dict) and name in own]
    return (path, named) if named else (None, [])


def project_fix(a, missing):
    """(the fix (fixes.py) for the MCP servers of MISSING that the project file of the start A's workspace defines
    while the start reads no project file - started with --no-config -, the names it covers); (None, []) where there
    is none. The fix is the start without --no-config, which reads that file: a choice of yours (you gave
    --no-config; the file brings its other options too), never taken by "all" or --fix. A file that is not trusted
    (or changed since) is trusted first, in its own command, which shows it and asks: on a terminal only."""
    path, named = unread_project_servers(a, missing)
    if not named or not getattr(a, "no_config", False):
        return None, []
    try:
        file = config_key(path)  # (as the trust store names it; never a link in the file's place)
        trusted = trusted_configs(note=lambda line: None).get(str(file)) == \
            hashlib.sha256(read_config_bytes(file)).hexdigest()
    except (OSError, RuntimeError, ValueError):
        return None, []
    servers = f"MCP server{'s' if len(named) > 1 else ''} {', '.join(named)}"
    lacking = (f"the {servers} {'are' if len(named) > 1 else 'is'} defined by the project file {printable(str(file))}, "
               "which this start does not read (--no-config)")
    change = {"flags": ["--no-config"]}
    if trusted:
        return FIXES.fix("project", str(file), lacking, "start without --no-config: the project file, which you "
                         "trusted, is read (with its other options too)", options=change,
                         choice=f"project:{file}"), named
    return FIXES.fix("project", str(file), lacking, "look at the project file and trust it, then start without "
                     "--no-config (it is read, with its other options too)",
                     [["sandbox-ai", "wizard", "trust", str(file)]], terminal=True, options=change,
                     choice=f"project:{file}", duration="seconds",
                     security="a project file sets options of the start (folders, network, MCP servers): whoever "
                              "can write that folder wrote it; it is shown before you trust it"), named


def check_workspace_creatable(workspace):
    """A workspace that is not there yet is made at the start (prepare_workspace): refused now - in a dry run too -
    when it cannot be, e.g. a folder of another machine whose parent belongs to root here."""
    # The folder that is there nearest to it is the one that must be writable (it gets the missing ones, with their
    # parents) - and the refusal names the machine and the first folder missing there: "/mnt is not writable for you"
    # alone was read as a check of the wrong folder, where the start ran on another host that has no /mnt/ext (user
    # report 2026-11-29). A folder that cannot be looked at (no permission) counts as there: it is the one in the way.
    def there(path):
        try:
            os.stat(path)
        except (FileNotFoundError, NotADirectoryError):
            return False
        except OSError:
            return True
        return True
    if there(workspace):
        return
    missing, parent = workspace, workspace.parent
    while not there(parent) and parent != parent.parent:
        missing, parent = parent, parent.parent
    machine = this_machine()
    gone = f"{printable(str(missing))} is not there, and " if missing != workspace else ""
    if there(parent) and not parent.is_dir():
        raise ValueError(f"Workspace {printable(str(workspace))} does not exist and cannot be created on {machine}: "
                         f"{gone}{printable(str(parent))} is a file, not a folder")
    if not (parent.is_dir() and os.access(parent, os.W_OK | os.X_OK)):
        nearest = " (the nearest folder that is there)" if gone else ""
        message = (f"Workspace {printable(str(workspace))} does not exist and cannot be created on {machine}: "
                   f"{gone}{printable(str(parent))}{nearest} is not writable for you. Choose a folder you can "
                   f"write on {machine} - a start on another host takes a folder of that host - or create it first")
        # Made with sudo, yours (the folder you chose: you decide): asked on a terminal and run there (with_root),
        # run in a terminal of the app and the web - not only "or create it first" (dead-end round R02). Never on a
        # file system that is read-only (a Mac's sealed system volume: root cannot make it there either).
        try:
            sealed = bool(os.statvfs(parent).f_flag & os.ST_RDONLY)
        except (OSError, AttributeError):
            sealed = False
        raise FIXES.Missing(message, [] if sealed else [workspace_root_fix(workspace, parent)])


def workspace_root_fix(workspace, parent):
    """The fix that makes the workspace WORKSPACE below PARENT, which is not writable for you: `sudo install -d -o YOU
    -g YOUR-GROUP WORKSPACE` (the folders above it root's, as they were missing; the workspace yours)."""
    def named(lookup, number):
        try:
            return lookup(number)[0]
        except (KeyError, OSError):
            return str(number)
    import grp
    import pwd
    user, group = named(pwd.getpwuid, os.geteuid()), named(grp.getgrgid, os.getegid())
    return FIXES.fix("folder", str(workspace), f"the workspace {printable(str(workspace))} is not there, and "
                     f"{printable(str(parent))} is not writable for you", "make it with sudo, as your folder",
                     [["sudo", "install", "-d", "-o", user, "-g", group, str(workspace)]], duration="seconds",
                     manual=FIXES.ROOT_WHY)


def mcp_instance(a, name):
    """The instance of MCP server NAME this start reaches: NAME, or NAME.HASH with limits, folders or variables of its
    own (--mcp-limits, --mcp-mount, --mcp-env; check_mcp_names finds it, mcp.instance_for) or of its own where NAME
    runs with another definition (mcp.start_instance; ensure_running keeps what it started)."""
    found = getattr(a, "mcp_instances", None)
    if found is None:
        found = {}
        if getattr(a, "mcp_limits", None) or getattr(a, "mcp_mount", None) or getattr(a, "mcp_env", None) or \
                getattr(a, "mcp_service", None):
            mcp = load_mcp_module()
            named = [*(mcp.start_limits(a) if getattr(a, "mcp_limits", None) else {}),
                     *(mcp.start_mounts(a) if getattr(a, "mcp_mount", None) else {}),
                     *(mcp.start_env(a) if getattr(a, "mcp_env", None) else {}),
                     *(mcp.start_links(a) if getattr(a, "mcp_service", None) else {})]
            found = {name: mcp.instance_of(a, name) for name in dict.fromkeys(named) if name in a.mcp}
        a.mcp_instances = found
    return found.get(name, name)


def mcp_plan(a):
    """The dry run's MCP servers: each with the instance this start reaches (mcp_instance), its socket and the limits
    it runs with there ({memory, cpus, pids}; None where its definition is not known, or for a helper), and the
    folders the start gives it (--mcp-mount: [{target, host, mode}], [] for none) and the VPN it reaches the network
    through (its own, or the start's: with a Tor profile a Tor container of its own; None without)."""
    names = list(dict.fromkeys(a.mcp))
    if not names:
        return []
    mcp = load_mcp_module()
    try:
        servers = {**mcp.definitions(getattr(a, "project_document", None)),
                   **(getattr(a, "helper_definitions", None) or {})}
        wanted, folders = mcp.start_limits(a), mcp.start_mounts(a, servers)
    except (OSError, ValueError):
        servers, wanted, folders = {}, {}, {}
    try:  # the VPN the start puts each server behind (its own Tor container for a Tor profile)
        started = mcp.vpn_for_servers(a, names)
    except (OSError, ValueError):
        started = {}
    found = []
    for name in names:
        instance, limits, mounts, vpn = mcp_instance(a, name), None, [], None
        endpoint = name in servers and mcp.is_endpoint(servers[name])  # (no container: no limits, none of its own)
        if name in servers and not endpoint:
            with contextlib.suppress(ValueError):
                limits = mcp.default_limits(mcp.with_limits(name, servers[name], wanted.get(name)))
        if name in servers:
            with contextlib.suppress(ValueError):
                mounts = [{key: m.get(key, "ro") for key in ("target", "host", "mode")}
                          for m in mcp.with_mounts(name, servers[name], folders.get(name)).get("mounts", [])
                          if m["target"] in folders.get(name, {})]
            with contextlib.suppress(OSError, ValueError):
                reaches, own = mcp.network_of(servers[name])
                vpn = (own or started.get(name)) if reaches else None
        found.append({"name": name, "instance": instance, "socket": str(mcp_socket_dir(instance) / "server.sock"),
                      "limits": limits, "own_limits": bool(wanted.get(name)) and not endpoint, "own_mounts": mounts,
                      # The VPN it reaches the network through (with a Tor profile its own Tor), None without one;
                      # whether that is the start's own tunnel, lent to it (one key, one tunnel: vpn.lends).
                      "vpn": vpn and str(vpn), "vpn_lent": vpn is not None and mcp.lent_of(started.get(name))[0]})
    return found


def mcp_socket_dir(name):
    """Host directory holding the Unix socket of MCP server NAME (an instance: mcp_instance)."""
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return state / "sandbox-ai" / "mcp" / name / "sock"


def remove_volume(a, volume):
    """The run's own Podman volume VOLUME goes (--cairn on macOS: its relay's socket); quietly, as the pod does."""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(podman_command(a, "volume", "rm", "--force", volume), stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=120, check=False)


def mcp_volume(directory):
    """macOS: the Podman volume that holds the socket of the MCP server whose host socket directory is DIRECTORY
    (mcp_socket_dir): sandbox-ai-mcp-NAME-HASH, the hash of that directory telling state roots apart."""
    directory = Path(directory).expanduser().resolve()
    digest = hashlib.sha256(os.fsencode(str(directory))).hexdigest()[:12]
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", directory.parent.name)[:64] or "server"
    return f"sandbox-ai-mcp-{name}-{digest}"


# The agent's MCP bridge: its own small file, mounted read-only beside runtime.py exactly as that is (a bridge started
# from runtime.py compiled its 1 MB at every start: 0.4 s of CPU per server; this file starts in 0.04 s). An agent
# config written by an older sandbox-ai names /sandbox/runtime.py, which still runs the same bridge.
MCP_BRIDGE_PATH = "/sandbox/mcp_bridge.py"
# The agent's other small programs, mounted the same way (agent_helpers.py): its hooks (twice per tool call), the Git
# credential helper, xdg-open and the privacy check. Their configs written by an older sandbox-ai name
# /sandbox/runtime.py --internal-..., which runs the same functions.
AGENT_HELPERS_PATH = "/sandbox/agent_helpers.py"


def mcp_bridge_args(name):
    """python3's arguments of the stdio server NAME: the supervisor's relay of an --mcp server, or the browser's own
    server (BROWSER_MCP: browser_mcp.py, which speaks to the browser's control port itself)."""
    if name == BROWSER_MCP:
        return ["-I", BROWSER_MCP_PATH]
    return ["-I", MCP_BRIDGE_PATH, "--internal-mcp-bridge", f"{MCP_AGENT_DIR}/{name}/server.sock"]


def mcp_agent_args(a):
    """Agent CLI arguments registering every --mcp server (and the browser's own: stdio_mcp_names) as a stdio
    command."""
    names = stdio_mcp_names(a)
    if a.agent not in ("claude", "codex", "qwen") or not names:
        return []
    # Each server's wait for one call (mcp_tool_timeouts): Codex's default of 60 s cut off a helper's task, a team
    # member's wait and every server whose tools run longer.
    timeouts = mcp_tool_timeouts(a)
    if a.agent == "claude":
        # Claude Code counts milliseconds; its per-server "timeout" (MCP_TOOL_TIMEOUT for older ones: agent_environment).
        servers = {name: {"command": "python3", "args": mcp_bridge_args(name), "timeout": timeouts[name] * 1000}
                   for name in names}
        return ["--mcp-config", json.dumps({"mcpServers": servers})]
    if a.agent == "codex":
        return [value for name in names for value in
                ("-c", f'mcp_servers.{name}.command="python3"', "-c", f"mcp_servers.{name}.args={json.dumps(mcp_bridge_args(name))}",
                 "-c", f"mcp_servers.{name}.tool_timeout_sec={timeouts[name]}",
                 "-c", f"mcp_servers.{name}.startup_timeout_sec={MCP_STARTUP_TIMEOUT}")]
    return load_qwen_module().mcp_args(names, mcp_bridge_args, timeouts)


def nameservers(a):
    if a.offline:
        return []
    if a.nameserver:
        return list(dict.fromkeys(a.nameserver))
    if getattr(a, "vpn_dns", None) and (a.dns or a.egress_all_allow):
        return list(a.vpn_dns)  # the VPN's resolvers, reached through the tunnel (vpn.py)
    if (a.dns or a.egress_all_allow) and host_resolver(a):
        return [host_resolver(a)]  # the mode open: this host's own resolver (LAN names resolve as on the host)
    return list(DEFAULT_NAMESERVERS) if a.dns or a.egress_all_allow else []


def resolver_files(a):
    """(resolv.conf, nsswitch.conf) contents for the sandbox."""
    servers = nameservers(a)
    if servers:
        resolv = "".join(f"nameserver {server}\n" for server in servers)
    elif a.log_dir:
        # Lookups of unpinned names reach the local logging stub (NXDOMAIN).
        resolv = "nameserver 127.0.0.1\n"
    else:
        resolv = "# DNS is pinned in /etc/hosts; no DNS egress.\n"
    dns = bool(servers or a.log_dir)
    return resolv, "passwd: files\ngroup: files\nhosts: files" + (" dns" if dns else "") + "\n"


def host_networks(hosts):
    return [net for host in hosts for net in HOST_NETWORKS.get(host, [])]


def safe_dest(dest):
    path = PurePosixPath(dest)
    if not path.is_absolute() or ".." in path.parts or str(path) != dest:
        raise ValueError(f"Non-canonical mount destination: {dest}")
    if not any(path == PurePosixPath(base) or PurePosixPath(base) in path.parents
               for base in ("/work", "/mnt", "/opt")):
        raise ValueError("Mount destinations must be under /work, /mnt or /opt")
    return dest


# sandbox-ai's own folders in your HOME: ~/sandbox-ai/PRESET/NAME, what a preset's folder is by default
# (android-debugging's apks and out: presets.py "create") - plain to see, where you put what a sandbox shall work
# on, and nothing of sandbox-ai's own data. A --mount of one that is not there is made by the start that names it
# (check_mounts: empty, 0700), whoever gave the option - a preset, the app's Board, a start on another host: "alle
# MCP server müssen PER DEFAULT funktionieren" (the user 2026-11-29, who had typed /work/apk, a path of the sandbox,
# for a folder nobody had a default for). A dry run and a plan make nothing and take it as there (PLANNED_FOLDERS).
MANAGED_FOLDERS = "~/sandbox-ai"
PLANNED_FOLDERS = set()


def managed_source(source):
    """The absolute path of the --mount source SOURCE when it is one of sandbox-ai's own folders in your HOME (below
    MANAGED_FOLDERS, at most four plain names deep, and - links resolved - still below it: never a link put there
    to make a folder elsewhere); None for any other path."""
    path = os.path.abspath(os.path.expanduser(str(source)))
    base = os.path.abspath(os.path.expanduser(MANAGED_FOLDERS))
    if not path.startswith(base + os.sep):
        return None
    parts = path[len(base) + 1:].split(os.sep)
    if not 1 <= len(parts) <= 4 or not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", part) for part in parts):
        return None
    try:
        real, real_base = Path(path).resolve(strict=False), Path(base).resolve(strict=False)
    except (OSError, RuntimeError):
        return None
    return path if real_base in real.parents else None


def mount_fix(value, source, dest):
    """The fix (fixes.py) for the --mount VALUE whose SOURCE is not there: the folder made, empty (`sandbox-ai folder
    create`: 0700, never through a link). One that reads like a file - a suffix on either side (data.json), a name
    that begins with a dot (~/.npmrc) - is shown, not made: whether it is a file or a folder is yours to say."""
    path = os.path.abspath(os.path.expanduser(str(source)))
    name = PurePosixPath(path)
    if name.suffix or name.name.startswith(".") or PurePosixPath(str(dest)).suffix:
        return FIXES.fix("folder", path, f"{printable(path)} of --mount {printable(value)} is not there",
                         "make it: a folder (mkdir) or a file (touch)", [["mkdir", "-p", path]],
                         manual="its name reads like a file's: which of the two it is, is yours to say")
    return FIXES.fix("folder", path, f"the folder {printable(path)} of --mount {printable(value)} is not there",
                     "make it, empty (a folder of yours, 0700)",
                     [["sandbox-ai", "folder", "create", "--", path]], duration="seconds")


def mount_there(value):
    """Whether the source of the --mount VALUE is there (False: parse_mount's refusal that carries its fix); any
    other refusal of it is raised as it is."""
    try:
        parse_mount(value)
    except FIXES.Missing:
        return False
    return True


def check_mounts(a):
    """Every --mount of the start A whose source is not there, at once (parse_mount refuses the first): a
    FIXES.Missing that carries a fix for each - what the plan of a start lists beside the refusal that stopped it."""
    found, first = [], None
    for value in getattr(a, "mount", None) or []:
        try:
            parse_mount(value)
        except FIXES.Missing as exc:
            # One of sandbox-ai's own folders in your HOME (a preset's default folder): made now, empty - or, in a
            # dry run and a plan, taken as there. Any other folder is yours: offered, never made unasked.
            managed = managed_source(str(value).rsplit(":", 2)[0])
            if managed is not None and getattr(a, "dry_run", False):
                PLANNED_FOLDERS.add(managed)
                continue
            if managed is not None:
                try:
                    os.makedirs(managed, mode=0o700)
                    print(f"agent-sandbox: made {printable(managed)} (it was not there: an empty folder of yours "
                          f"below {MANAGED_FOLDERS}, where you put what this start works on)", file=sys.stderr)
                    continue
                except OSError as failed:
                    LOG.debug("mounts", f"{managed} could not be made", failed)
            first = first or exc
            found += exc.fixes
    if first is not None:
        raise FIXES.Missing(str(first), found)


def parse_mount(value):
    remote = load_remotefs_module()
    if remote.is_remote(value):
        # A remote folder (sshfs://...:DEST:ro|rw): its source as given until plan_remote_mounts puts its mount
        # point in its place (a check that runs before - the defaults file's - sees no folder of this host in it).
        source, dest, mode = remote.split_mount(value)
        remote.parse(source)
        safe_dest(dest)
        return source, dest, mode
    try:
        source, dest, mode = value.rsplit(":", 2)
    except ValueError:
        raise ValueError(f"--mount {value}: give SRC:DEST:ro or SRC:DEST:rw, e.g. ~/data:/mnt/data:ro") from None
    try:
        source = Path(source).expanduser().resolve(strict=True)
    except FileNotFoundError:
        if os.path.abspath(os.path.expanduser(str(source))) in PLANNED_FOLDERS and mode in ("ro", "rw"):
            # One of sandbox-ai's own folders in your HOME that the real start makes first (check_mounts): a dry run
            # and a plan make nothing, and say of it what the start would do - never a refusal of a folder the
            # start itself provides.
            safe_dest(dest)
            return os.path.abspath(os.path.expanduser(str(source))), dest, mode
        # (a kept start's saved --mount whose folder is gone: how to start it without)
        # What makes it (fixes.py): the folder, empty - offered with everything else the start lacks (user,
        # 2026-11-29: "warum wird das nicht zur laufzeit erstellt???").
        raise FIXES.Missing(f"Mount source unavailable: --mount {printable(value)}: "
                            f"{printable(str(Path(source).expanduser()))} is not there (a kept start whose folder is "
                            "gone starts without it: sandbox-ai resume NAME --drop-option --mount)",
                            [mount_fix(value, source, dest)]) from None
    except OSError as exc:
        raise ValueError(f"Mount source unavailable: {exc}") from None
    if source.is_char_device() or source.is_block_device():
        # Technically impossible: the engines bind with nodev, a device opened through such a mount refuses.
        raise ValueError(f"--mount {source} is a device: a mount of it cannot be used in the sandbox (Podman and "
                         "Bubblewrap mount with nodev); give it with --device")
    if mode not in ("ro", "rw") or not (source.is_dir() or source.is_file() or source.is_socket()
                                        or source.is_fifo()):
        raise ValueError("Mount must be a regular file/directory with ro or rw mode")
    # A socket (/var/run/docker.sock: the host's root), the kernel's and the devices' trees: you decide - given, with
    # the warning of check_given_path (check_host_sources).
    safe_dest(dest)
    if any(c in str(source) + dest for c in (",", "\n", "\r", "\0")):
        raise ValueError("Mount paths cannot contain commas or control characters")
    return str(source), dest, mode


def device_mode(path):
    """st_mode of PATH (a separate function, so that tests can present files as devices)."""
    return os.stat(path).st_mode


def parse_device(value, option="--device"):
    """(path, kind) of a host device for the agent, symlinks resolved: kind "node" for a character
    device, "dir" for one of DEVICE_DIRS (or a directory below one). Refuses DEVICE_REFUSED."""
    if not value or any(c in value for c in (",", ":", "=", "\n", "\r", "\0")):
        raise ValueError(f"{option} expects a path under /dev without commas, colons or control characters: "
                         f"{printable(value)!r}")
    path = Path(value)
    if not path.is_absolute() or DEV not in path.parents:
        raise ValueError(f"{option} expects a path under {DEV}: {value!r}")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"{option} {value}: {exc.strerror or exc}") from None
    if DEV not in resolved.parents or any(c in str(resolved) for c in (",", ":", "=", "\n", "\r", "\0")):
        raise ValueError(f"{option} {value} leads to {printable(resolved)}, not to a device under {DEV}")
    below = resolved.relative_to(DEV).as_posix()
    for pattern, reason in DEVICE_REFUSED:
        if re.fullmatch(pattern, below):
            raise ValueError(f"{option} {value}: refused; {resolved} would give the agent {reason}")
    mode = device_mode(resolved)
    if stat.S_ISDIR(mode):
        if not any(below == d or below.startswith(d + "/") for d in DEVICE_DIRS):
            raise ValueError(f"{option} {value}: of directories only "
                             + ", ".join(f"{DEV}/{d}" for d in DEVICE_DIRS)
                             + " (or one below them) can be passed whole; name single devices otherwise")
        return str(resolved), "dir"
    if stat.S_ISBLK(mode):
        raise ValueError(f"{option} {value}: block devices (disks, partitions) are never passed to an agent")
    if not stat.S_ISCHR(mode):
        raise ValueError(f"{option} {value}: {resolved} is not a device")
    return str(resolved), "node"


def nvidia_cdi_available():
    """True if a CDI specification (from nvidia-ctk cdi generate) names NVIDIA GPUs."""
    for directory in CDI_DIRS:
        try:
            files = sorted(directory.iterdir())
        except OSError:
            continue
        for path in files:
            if path.suffix not in (".yaml", ".yml", ".json"):
                continue
            try:
                with open(path, "rb") as stream:
                    if b"nvidia.com/gpu" in stream.read(CONFIG_LIMIT):
                        return True
            except OSError:
                continue
    return False


def nvidia_cdi_fixes(which=None):
    """The fixes (fixes.py) for --gpu nvidia without a CDI specification: the specification generated by the NVIDIA
    Container Toolkit's nvidia-ctk - root's line, so shown where nobody can be asked and run with sudo after a yes
    on a terminal (fixes.with_root; the app's and the web's Fix run it in a terminal: `tool:nvidia-cdi` in the
    plan). Without nvidia-ctk the toolkit comes first, which is NVIDIA's own package repository: shown, never done
    (dead-end audit r5, T5)."""
    generate = ["sudo", "nvidia-ctk", "cdi", "generate", f"--output={CDI_DIRS[0]}/nvidia.yaml"]
    missing = "there is no CDI specification for NVIDIA GPUs (" + ", ".join(map(str, CDI_DIRS)) + ")"
    if not (which or shutil.which)("nvidia-ctk"):
        return [FIXES.fix("tool", "nvidia-ctk", "the NVIDIA Container Toolkit (nvidia-ctk) is not installed on this "
                          "host", "install the NVIDIA Container Toolkit, then generate the specification",
                          [generate], manual="the toolkit comes from NVIDIA's own package repository, which is "
                          "yours to add; then run the line shown")]
    return [FIXES.fix("tool", "nvidia-cdi", missing, "generate it with nvidia-ctk", [generate],
                      duration="seconds", manual=FIXES.ROOT_WHY)]


def gpu_ways(a, error):
    """The refusal ERROR of --gpu (no driver's nodes here - no /dev/dri, /dev/nvidia0, /dev/kfd -, or no CDI
    specification) as a FIXES.Missing whose fixes are the ways on, one question: what makes the GPU (the CDI
    specification, its toolkit: ERROR's own fixes) or the start without --gpu. Before, a driver that is not loaded was
    "is the NVIDIA driver loaded?" and nothing else (dead-end round R19)."""
    said = str(error)
    lacking = said.split(";")[0].split("? ")[0]
    choice = "gpu"
    found = [{**item, "choice": choice} for item in getattr(error, "fixes", None) or []]
    return FIXES.Missing(said, [*found, without_options_fix(a, {"--gpu": None}, lacking, choice)])


def gpu_devices(a):
    """[(path, kind)] of --gpu; kind "cdi" is a CDI device name (Podman's way to NVIDIA GPUs)."""
    if not a.gpu:
        return []
    if a.gpu == "nvidia":
        if a.backend == "podman":
            # A remote Podman (--podman-url) has its own CDI specifications, so only a local one is checked.
            if not a.podman_url and not nvidia_cdi_available():
                raise FIXES.Missing("--gpu nvidia: no CDI specification for NVIDIA GPUs in "
                                    + ", ".join(map(str, CDI_DIRS)) + "; install the NVIDIA Container Toolkit and "
                                    "run: sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml",
                                    nvidia_cdi_fixes())
            return [("nvidia.com/gpu=all", "cdi")]
        try:
            names = sorted(path.name for path in DEV.iterdir() if re.fullmatch(NVIDIA_NODES, path.name))
        except OSError:
            names = []
        if not any(re.fullmatch(r"nvidia[0-9]+", name) for name in names):
            raise ValueError(f"--gpu nvidia: no {DEV}/nvidia0; is the NVIDIA driver loaded?")
        return [parse_device(str(DEV / name), "--gpu nvidia") for name in names]
    if not (DEV / "dri").is_dir():
        raise ValueError(f"--gpu {a.gpu}: no {DEV}/dri; is a graphics driver loaded?")
    found = [parse_device(str(DEV / "dri"), f"--gpu {a.gpu}")]
    if a.gpu == "rocm":
        if not (DEV / "kfd").exists():
            raise ValueError(f"--gpu rocm: no {DEV}/kfd; is the amdgpu driver with ROCm support loaded?")
        found.append(parse_device(str(DEV / "kfd"), "--gpu rocm"))
    return found


def device_entries(a):
    """[{"value", "path", "kind", "facts", "notes", "device"}] of every device asked for (--device, then --gpu):
    paths checked by parse_device, usb:VENDOR:PRODUCT[:SERIAL] resolved to the device's nodes through sysfs
    (devices.py), each with what the device rules judge (its FACTS)."""
    module = load_devices_module() if a.device or a.gpu else None  # (none asked: devices.py is not loaded)
    entries = []
    for value in a.device:
        if value.startswith("usb:"):
            nodes, notes, device = module.plan(value, launcher=launcher_view())
            entries += [{"value": value, **node, "notes": notes if index == 0 else [], "device": device}
                        for index, node in enumerate(nodes)]
        else:
            path, kind = parse_device(value)
            facts = module.identity(path, value, dev_root=DEV) if kind == "node" else \
                module.other_facts(path, kind, value, DEV)
            entries.append({"value": value, "path": path, "kind": kind, "facts": facts, "notes": [], "device": None})
    for path, kind in gpu_devices(a):
        facts = module.other_facts(path, kind, dev_root=DEV) if kind != "node" else module.identity(path, dev_root=DEV)
        entries.append({"value": f"--gpu {a.gpu}", "path": path, "kind": kind, "facts": facts, "notes": [],
                        "device": None})
    return entries


def launcher_view():
    """This launcher as devices.plan uses it (its device checks and /dev), with what a caller replaced in it."""
    return argparse.Namespace(parse_device=parse_device, DEV=DEV)


def devices(a, held=False):
    """[(path, kind)] of every device for the agent (--device, then --gpu), without repeats and
    without single devices inside a directory that is passed whole. Devices an "ask" rule holds are left out
    (they are attached once allowed); HELD: only those."""
    asked = {path for path, verdict in (getattr(a, "device_verdicts", None) or {}).items()
             if verdict["decision"] == "ask"}
    found = list(dict.fromkeys((entry["path"], entry["kind"]) for entry in device_entries(a)))
    directories = [Path(path) for path, kind in found if kind == "dir"]
    return [(path, kind) for path, kind in found
            if not any(directory in Path(path).parents for directory in directories) and (path in asked) == held]


def check_device_rules(a):
    """The device rules of the run's rulesets on every device: a deny stops the start, an ask holds the device
    for a question once the sandbox runs (a.device_verdicts: {path: verdict})."""
    a.device_verdicts = {}
    rules = RUNTIME.Ruleset(load_rulesets(a))
    if not rules.devices_active or not (a.device or a.gpu):
        return
    for entry in device_entries(a):
        verdict = rules.device(entry["facts"])
        what = entry["value"] if entry["value"] == entry["path"] else f"{entry['value']} ({entry['path']})"
        if verdict["decision"] == "deny":
            raise ValueError(f"--device {printable(what)}: {printable(verdict['reason'])}")
        if verdict["decision"] == "ask" and a.ask == "off" and not a.dry_run:
            raise ValueError(f"--device {printable(what)}: rule {verdict['rule']} ({verdict['ruleset']}) asks about "
                             "it, and --ask is off")
        a.device_verdicts[entry["path"]] = verdict


def device_grants(a):
    """The grants of the start for devices.json (see devices.py): one per --device value and per --gpu."""
    module = load_devices_module()
    verdicts = getattr(a, "device_verdicts", None) or {}
    kept = {path for path, _ in devices(a)} | {path for path, _ in devices(a, held=True)}
    grants = []
    for value in dict.fromkeys(entry["value"] for entry in device_entries(a)):
        entries = [entry for entry in device_entries(a) if entry["value"] == value and entry["path"] in kept]
        if not entries:
            continue
        judged = [verdicts.get(entry["path"]) or {"decision": "allow", "rule": None, "ruleset": None}
                  for entry in entries]
        grant = module.grant_from(value, entries, judged, entries[0]["device"], "start")
        if any(verdict["decision"] == "ask" for verdict in judged):
            grant.update(state="held", pending=list(grant["nodes"]), pending_numbers=dict(grant["nodes"]), nodes={})
        else:
            grant["state"] = "attached"
        grants.append(grant)
    return grants


def device_access(path):
    """True if this user may open PATH for reading and writing as owner, through its primary group,
    as anyone or through a POSIX ACL entry (udev's uaccess): the sandbox keeps no supplementary groups."""
    info = os.stat(path)
    uid, gid = os.getuid(), os.getgid()
    try:
        raw = getattr(os, "getxattr")(path, "system.posix_acl_access")  # (Linux: POSIX ACLs as udev sets them)
    except (OSError, AttributeError):
        raw = b""
    entries = []
    if len(raw) >= 4 and struct.unpack_from("<I", raw)[0] == 2:
        entries = [struct.unpack_from("<HHI", raw, offset) for offset in range(4, len(raw) - 7, 8)]
    if not entries:
        bits = info.st_mode >> 6 if info.st_uid == uid else info.st_mode >> 3 if info.st_gid == gid else info.st_mode
        return bits & 6 == 6
    mask = next((perm for tag, perm, _ in entries if tag == 0x10), 7)
    if info.st_uid == uid:
        return any(tag == 0x01 and perm & 6 == 6 for tag, perm, _ in entries)
    named = [perm for tag, perm, ident in entries if tag == 0x02 and ident == uid]
    if named:
        return named[0] & mask & 6 == 6
    groups = [perm for tag, perm, ident in entries
              if (tag == 0x04 and info.st_gid == gid) or (tag == 0x08 and ident == gid)]
    if groups:
        return any(perm & mask & 6 == 6 for perm in groups)
    return any(tag == 0x20 and perm & 6 == 6 for tag, perm, _ in entries)


def usb_device_dir(path, sys_root=Path("/sys")):
    """The sysfs directory of the USB device behind the character device PATH (a /dev/bus/usb node, or a tty,
    hidraw or video device on USB), or None."""
    try:
        rdev = os.stat(path).st_rdev
        current = (sys_root / "dev" / "char" / f"{os.major(rdev)}:{os.minor(rdev)}").resolve()
    except OSError:
        return None
    for candidate in (current, *current.parents):
        if (candidate / "idVendor").is_file() and (candidate / "idProduct").is_file():
            return candidate
        if candidate == sys_root:
            break
    return None


def usb_class_bluetooth(device_dir):
    """The USB device in DEVICE_DIR is a Bluetooth adapter (class e0, protocol 01, on the device or an interface)."""
    def read(path):
        try:
            return path.read_text().strip().lower()
        except OSError:
            return ""
    if read(device_dir / "bDeviceClass") == "e0":
        return True
    return any(read(interface / "bInterfaceClass") == "e0" and read(interface / "bInterfaceProtocol") == "01"
               for interface in device_dir.glob(f"{device_dir.name}:*"))


def udev_hint(path, sys_root=Path("/sys")):
    """A udev rule line that gives your user the device PATH, with its USB IDs where known."""
    subsystem = "tty" if "/tty" in str(path) else "hidraw" if "hidraw" in str(path) else "usb"
    device = usb_device_dir(path, sys_root)
    if device is None:
        return None
    try:
        vendor, product = ((device / name).read_text().strip() for name in ("idVendor", "idProduct"))
    except OSError:
        return None
    if not (re.fullmatch(r"[0-9a-f]{4}", vendor) and re.fullmatch(r"[0-9a-f]{4}", product)):
        return None
    return (f'SUBSYSTEM=="{subsystem}", ATTRS{{idVendor}}=="{vendor}", ATTRS{{idProduct}}=="{product}", '
            'TAG+="uaccess"')


def group_name(gid):
    try:
        return grp.getgrgid(gid).gr_name
    except KeyError:
        return str(gid)


def device_notes(a):
    """Messages for the start: which devices the agent gets, what they expose, and which it cannot open."""
    found = devices(a)
    held = devices(a, held=True)
    notes = [f"{value}: {note}" for entry in device_entries(a) for value, note in
             ((entry["value"], note) for note in entry["notes"])] if any(v.startswith("usb:") for v in a.device) else []
    if held:
        notes.append("held for a question (a device rule asks; attached once you allow it with sandbox-ai "
                     "approvals): " + ", ".join(path for path, _ in held))
    if not found:
        return notes
    notes += ["devices for the agent (their drivers run in your host's kernel): " + ", ".join(
        "NVIDIA GPUs (CDI)" if kind == "cdi" else f"{path} (directory: devices plugged in later appear too)"
        if kind == "dir" else path for path, kind in found)]
    for path, kind in found:
        if kind == "cdi":
            continue
        below = Path(path).relative_to(DEV).as_posix()
        for pattern, reason in DEVICE_WARN:
            if re.fullmatch(pattern, below):
                notes.append(f"warning: {path} is {reason}")
        if kind == "dir":
            nodes = [Path(root) / name for root, _, names in os.walk(path) for name in names]
            nodes = [node for node in nodes if not node.is_symlink() and stat.S_ISCHR(device_mode(node))]
            if nodes and not any(device_access(node) for node in nodes):
                notes.append(f"warning: your user cannot open any device in {path} without supplementary "
                             "groups, so the agent cannot either; see docs/guide/environment.md (Hardware) for a udev rule")
        else:
            usb = usb_device_dir(path)
            if usb is not None and usb_class_bluetooth(usb):
                notes.append(f"warning: {path} is a Bluetooth adapter; the host's kernel driver (btusb) owns it, "
                             "so the agent cannot use Bluetooth through this node. Bluetooth goes through BlueZ on "
                             "the host: run the Bluetooth part there and let the agent reach it over the network "
                             "(--allow-host-port PORT), see --help (Hardware)")
            if not device_access(path):
                group = os.stat(path).st_gid
                via = f" (only through group {group_name(group)})" if os.stat(path).st_mode & 0o060 else ""
                rule = udev_hint(path)
                notes.append(f"warning: your user cannot open {path} directly{via}; the sandbox keeps no "
                             "supplementary groups, so the agent cannot either. "
                             + (f"Give your user the device with a udev rule in /etc/udev/rules.d/70-sandbox-ai.rules: "
                                f"{rule} (then: sudo udevadm control --reload && sudo udevadm trigger, and replug)"
                                if rule else "See docs/guide/environment.md (Hardware) for a udev rule"))
    return notes


def dns_option(a):
    """The option that switches real DNS on for A, as given: "--nameserver", "--profile dns" or "--dns"."""
    if a.nameserver:
        return "--nameserver"
    words = [*(getattr(a, "start_tokens", None) or []),
             *((getattr(a, "project_document", None) or {}).get("options") or [])]
    if "dns" in (getattr(a, "profile", None) or []) and not given_by(words)["dns"]:
        return "--profile dns"
    return "--dns"


def origin_of(a, kind, value=None):
    """Where the start A got what it refuses, in words, or None when it cannot tell: KIND "host" (VALUE: a name or a
    wildcard, the --allow-domain DOMAIN as *.DOMAIN), "dns" (real DNS), "address_by_name". The project file, the
    session's saved options (a restart of a session), the start's own options (a command line, the Board, a preset
    applied to it), approved always for the project, your defaults - as reach() tells the sources apart."""
    tokens = getattr(a, "start_tokens", None) or []
    project_tokens = (getattr(a, "project_document", None) or {}).get("options") or []
    session = getattr(a, "session", None)
    typed = f"the options of the session {printable(session)}" if session else "the start's options"
    project = f"the project file {printable(a.project_config)}" if getattr(a, "project_config", None) else \
        "the project file"
    if kind == "address_by_name":
        names = {"--address-by-name": ""}
        if option_values(tokens, names):
            return typed
        if option_values(project_tokens, names) or "address_by_name" in (getattr(a, "project_document", None) or {}):
            return project
        return "your defaults (sandbox-ai defaults)" if getattr(a, "address_by_name_default", False) else None
    if kind == "dns":
        for where, words in ((project, project_tokens), (typed, tokens)):
            given = given_by(words)
            if given["dns"] or given["nameservers"] or "dns" in given["profiles"]:
                return where
        return None
    if value in given_by(project_tokens)["hosts"]:
        return project
    if value in given_by(tokens)["hosts"]:
        return typed
    if value in set(getattr(a, "remembered_hosts", None) or []):
        return f"approved always for this project ({printable(load_approvals_module().approved_file())})"
    source = (getattr(a, "implied_allows", None) or {}).get(f"host:{value}")
    return REACH_SOURCES.get(source, source) if source else None


def origins_said(a, parts):
    """" (--allow-domain x: the project file ...; --dns: the start's options)" for PARTS [(given, kind, value)] whose
    origin origin_of tells, else ""."""
    said = [f"{given}: {where}" for given, kind, value in parts for where in [origin_of(a, kind, value)] if where]
    return f" ({'; '.join(said)})" if said else ""


def option_origin(a, option):
    """Where the start A got OPTION (its long form), in words, for a refusal that names it: the project file PATH, the
    preset NAME, the security mode MODE, else the start's own options (what was typed, or what the app's Start page
    or Board passed). Before, "drop --state-dir/--probe" left the human guessing which of them came from where (user
    report 2026-11-29: "es ist auch nicht ersichtlich woher das eigentlich kommt")."""
    def names(tokens):
        tokens = list(tokens or [])
        if "--" in tokens:
            tokens = tokens[:tokens.index("--")]
        with contextlib.suppress(Exception):  # (an odd token: read as it is)
            tokens = canonical_options(tokens)
        return {str(token).split("=", 1)[0] for token in tokens if str(token).startswith("--")}
    typed = getattr(a, "typed_tokens", None)
    if typed is not None and option in names(typed[1:]):
        return "the start's own options"
    document = getattr(a, "project_document", None) or {}
    if option in names(document.get("options")):
        path = getattr(a, "project_config", None)
        return f"the project file {printable(path)}" if path else "the project file"
    if typed is not None and option in names((getattr(a, "start_tokens", None) or [])[1:]):
        preset = option_values(typed, {"--preset": ""}).get("--preset")
        return f"the preset {printable(preset[-1])}" if preset else "the start's own options"
    if typed is not None and getattr(a, "mode", None):
        return f"the security mode {printable(a.mode)}"
    return "the start's own options"


def given_from(a, *options):
    """"--probe (from the project file X)" for each of OPTIONS (long forms) that the start A gives, joined."""
    return ", ".join(f"{option} (from {option_origin(a, option)})" for option in options)


def typed_count(a, option):
    """How often the start A's own options (what was typed, or the app's and the web's form passed) give OPTION (its
    long form), before a "--"."""
    tokens = list(getattr(a, "typed_tokens", None) or [])[1:]
    if "--" in tokens:
        tokens = tokens[:tokens.index("--")]
    with contextlib.suppress(Exception):  # (an odd token: counted as it is)
        tokens = canonical_options(tokens)
    return sum(1 for token in tokens if token == option or str(token).startswith(option + "="))


def without_options_fix(a, wanted, lacking, choice, title=None):
    """The way "the start without WANTED" ({long option: how many of it the refusal means, None: each one}) of the start
    A, for a refusal of LACKING (fixes.py, one answer of the question CHOICE): offered when the start's own options
    give each of them (the command line, the app's and the web's form: taken out there, the start goes on); manual
    - naming where one comes from (the project file, a preset, the security mode, your defaults) - otherwise, or
    where the start gives more of one than the refusal means (one more --device stays yours to keep or not)."""
    actions = option_actions()
    names = list(wanted)
    flags, remove, elsewhere = [], [], []
    for option in names:
        given, count = typed_count(a, option), wanted[option]
        origin = option_origin(a, option)
        if not given or origin != "the start's own options":
            # (not typed: the project file, a preset, the mode - or your defaults, which option_origin cannot name)
            elsewhere.append(f"{option} out of " + (origin if origin != "the start's own options" else
                                                     "where it is set (the project file, a preset, your defaults)"))
        elif count is not None and given != count:
            elsewhere.append(f"the {option} meant out of the start's options")
        action = actions.get(option)
        (flags if action is not None and action.nargs == 0 else remove).append(option)
    title = title or f"start without {' '.join(names)}"
    ident = "without-" + "+".join(names)
    if elsewhere:
        return FIXES.fix("option", ident, lacking, title, manual="take " + "; ".join(elsewhere), choice=choice)
    return FIXES.fix("option", ident, lacking, title, options={"remove": remove, "flags": flags}, choice=choice)


def option_ways(a, message, option, others, lacking=None, add=None, title=None, security="", ident=None):
    """MESSAGE (a refusal of the start A: OPTION does not go with OTHERS, a list of long options of the start - or
    with what ADD changes) as a FIXES.Missing whose fixes are the ways on, one question: the start with ADD ({"add",
    "remove", "flags"}: the change that lets OPTION be, said as TITLE), without each of OTHERS, or without OPTION.
    Before, the refusal named them as text ("drop --no-proxy", "use --gui"), to retype - in the app and the web too."""
    lacking = lacking or message.split(";")[0].split(" (")[0]
    choice = f"with:{option}"
    found = []
    if add:
        name = ident or "-".join(word.lstrip("-") for word in add.get("add") or []) or "change"
        # (a flag the change takes out that the start's own options do not give - the project file's --gui-wayland -
        # stays where it is: that way is yours to take there)
        kept = [flag for flag in add.get("flags") or [] if not typed_count(a, flag)]
        found.append(FIXES.fix("option", name, lacking, title or f"start with {' '.join(add.get('add') or [])}",
                               manual="take " + "; ".join(f"{flag} out of {option_origin(a, flag)}" for flag in kept)
                               if kept else "", options=None if kept else add, choice=choice, security=security))
    found += [without_options_fix(a, {other: None}, lacking, choice) for other in others]
    if option:
        found.append(without_options_fix(a, {option: None}, lacking, choice))
    return FIXES.Missing(message, found)


def proxy_ways(a, message, option):
    """MESSAGE (OPTION needs the connection proxy, which --no-proxy or --offline switches off) with the ways on: the
    start with its proxy, or without OPTION (option_ways)."""
    others = [name for name, value in (("--no-proxy", a.no_proxy), ("--offline", a.offline)) if value]
    return option_ways(a, message, option, others, lacking=f"{option} needs the connection proxy")


def backend_ways(a, message, option, backend="podman"):
    """MESSAGE (OPTION needs the backend BACKEND) with the ways on: the start with BACKEND (Bubblewrap only on Linux),
    or without OPTION (option_ways)."""
    add = {"add": ["--backend", backend], "remove": ["--backend"]} if backend != "bwrap" or \
        sys.platform.startswith("linux") else None
    title = "Podman" if backend == "podman" else "Bubblewrap"
    return option_ways(a, message, option, [], lacking=f"{option} needs the {title} backend", add=add,
                       title=f"start it with {title}")


def unset_variable_ways(a, name):
    """The ways on of `--env NAME` whose NAME this host's environment lacks (the app started from the desktop has
    not the variables of a shell's rc file): its value kept as a secret of yours and handed in as --secret-env NAME
    (the start asks for the value next, once - secrets set), or the start without it. Before: "Host variable is not
    set" and nothing else (dead-end round R02)."""
    lacking = f"--env {name}: this host's environment has no variable {name}"
    choice = f"env:{name}"
    secret = FIXES.fix("option", f"secret-env-{name}", lacking, "hand it in as a secret of yours instead "
                       f"(--secret-env {name}: its value asked once, kept in your secrets)",
                       options={"add": ["--secret-env", name], "remove": ["--env"]}, choice=choice)
    if typed_count(a, "--env") != 1 or option_origin(a, "--env") != "the start's own options":
        # (more --env than this one, or one of the project file's: what to change is yours to say there)
        secret = FIXES.fix("option", f"secret-env-{name}", lacking, secret["title"], choice=choice,
                           manual=f"take --env {name} out of {option_origin(a, '--env')} and give --secret-env {name} "
                                  f"(sandbox-ai secrets set {name} keeps its value)")
    return [secret, without_options_fix(a, {"--env": 1}, lacking, choice, title=f"start without --env {name}")]


def conflict_ways(a, message, given, lacking=None):
    """MESSAGE (a refusal of the start A for its options GIVEN, long forms, that do not go together - two logins - or
    one that this start does not take - OpenCode's --import-codex-auth for Claude Code) as a FIXES.Missing whose
    fixes are the ways on, one question: the start without each of GIVEN (option_ways). Before: "Choose one of ..."
    or "supported only for OpenCode" alone, to retype (dead-end round R21)."""
    given = list(dict.fromkeys(given))
    return option_ways(a, message, given[-1], given[:-1], lacking=lacking)


def defaults_unset_fix(key, lacking):
    """The fix (fixes.py) of a refusal that your defaults' KEY causes (LACKING: what is wrong, in words): KEY taken out
    of ~/.config/sandbox-ai/defaults.json (`sandbox-ai defaults unset KEY`), then the start again - offered, never only
    the command to type (dead-end round R21)."""
    return FIXES.fix("defaults", key, lacking, f"take {key} out of your defaults", [["sandbox-ai", "defaults", "unset",
                                                                                    key]], duration="seconds")


def llm_option_ways(a, message, option):
    """MESSAGE (OPTION, a long option that works on --llm's server or model, in a start without --llm) as a
    FIXES.Missing with the ways on, one question: the start with --llm NAME for each LLM server added on this host
    (sandbox-ai llm list; none when its file cannot be read), or without OPTION. Before: "add --llm NAME[:MODEL]" to
    retype (dead-end round R21)."""
    error = option_ways(a, message, option, [], lacking=f"{option} without --llm")
    try:
        servers = sorted(load_llm_module().load_store()["endpoints"])
    except Exception as exc:  # noqa: BLE001 - only for the offer: the start without OPTION stays
        LOG.debug("fixes", "the LLM servers were not read for the ways on", exc)
        servers = []
    item = error.fixes[0]
    error.fixes[:0] = [FIXES.fix("option", f"llm-{name}", item["missing"], f"start with the LLM server {name} (--llm "
                                 f"{name})", options={"add": ["--llm", name], "remove": ["--llm"]},
                                 choice=item["choice"]) for name in servers]
    return error


def virtual_display_ways(a, message):
    """MESSAGE (--gui-wayland, but no Wayland session here) with the ways on: the sandbox's own virtual display (--gui:
    seen in the app's display view or over VNC), or the start without a display."""
    return option_ways(a, message, "--gui-wayland", [], lacking="--gui-wayland: no Wayland session on this host",
                       add={"add": ["--gui"], "remove": [], "flags": ["--gui-wayland"]},
                       title="start with the sandbox's own virtual display instead (--gui)", ident="gui-virtual")


def wildcard_needs_questions(a, given, domain):
    """The refusal of the wildcard GIVEN (*.DOMAIN, --allow-domain DOMAIN) in a start that asks nothing: what is
    missing, in plain words, and the ways out."""
    hosts = f"--allow-host api.{domain}"

    def way_out(option, typed):
        # Where the option came from decides the way out: "drop" only what the start's own options gave (R5-10: lax
        # sets --ask off; "drop --ask off" named an option nobody had typed).
        where = option_origin(a, option.split()[0])
        if where == "the start's own options":
            return f"drop {option}"
        if where.startswith("the security mode "):
            return f"choose a security mode that {typed} ({option}: {where})"
        return f"take {option} out of {where}"
    if not proxy_enabled(a):
        return (f"{given} cannot be combined with --no-proxy: a name below {domain} is opened as the sandbox answers "
                f"its lookup or the connection proxy proves its connection, and without the proxy neither happens. "
                f"Either {way_out('--no-proxy', 'runs the proxy')}, or name the hosts one by one ({hosts})"
                + origins_said(a, [(given, "host", "*." + domain)]))
    if getattr(a, "probe", False):
        return (f"{given} needs the sandbox's questions, which a probe does not ask: a name below {domain} is opened "
                f"as its lookup is answered. Name the hosts one by one ({hosts})")
    return (f"{given} needs the sandbox's questions (not with --ask off): a name below {domain} is opened as its "
            f"lookup is answered, and with --ask off nobody answers it. Either {way_out('--ask off', 'asks')}, or name "
            f"the hosts one by one ({hosts})" + origins_said(a, [(given, "host", "*." + domain)]))


def wildcard_with_dns(a, given, domain):
    """The wildcard GIVEN (*.DOMAIN, --allow-domain DOMAIN) with real DNS (--dns, --nameserver, the profile dns):
    the agent's programs never ask the sandbox's DNS stub, which opens a name below a wildcard as it answers it. With
    address_by_name verified the connection proxy opens such a name's address as the connection proves the name
    (runtime.NameRelease: HTTPS on port 443, its certificate or this host's own lookup), so it works then
    (wildcard_dns_note says what holds). With address_by_name ask nothing opens those addresses: refused, with the
    ways out as fixes of the start (fixes.py) - drop real DNS, address_by_name verified, or the hosts by name."""
    if address_by_name(a) != "ask":
        return
    dns = dns_option(a)
    hosts = f"--allow-host api.{domain}"
    origins = origins_said(a, [(given, "host", "*." + domain), (dns, "dns", None),
                               ("address_by_name ask", "address_by_name", None)])
    message = (f"{given} cannot be combined with {dns} while address_by_name is ask: with real DNS the "
               f"sandbox's own resolver is not asked, so nothing would open the addresses of names below {domain} - "
               f"each connection there would be asked about, address by address. Either drop {dns}, or name "
               f"the hosts one by one ({hosts}), or set --address-by-name verified (a name's address then opens when "
               f"its connection proves the name){origins}")
    lacking = f"{given} with {dns}: nothing opens the addresses of the names below {domain}"
    choice = f"wildcard-dns:{domain}"
    where = origin_of(a, "dns")
    typed_dns = where is not None and not where.startswith("the project file") and dns != "--profile dns"
    fixes = []
    if typed_dns:
        fixes.append(FIXES.fix("option", "without-real-dns", lacking, "start without real DNS",
                               options={"remove": ["--nameserver"], "flags": ["--dns"]}, choice=choice))
    else:
        fixes.append(FIXES.fix("option", "without-real-dns", lacking, "start without real DNS",
                               manual=f"take {dns} out of {where or 'the start'}", choice=choice))
    fixes.append(FIXES.fix("option", "address-by-name-verified", lacking,
                           "let a name below it open where its connection proves it (--address-by-name verified)",
                           options={"add": ["--address-by-name", "verified"], "remove": ["--address-by-name"]},
                           choice=choice, security=f"an address nobody released opens for a name below {domain} "
                           "when the connection proves that name (its certificate, or this host's own lookup)"))
    fixes.append(FIXES.fix("option", "hosts-by-name", lacking, f"name the hosts below {domain} one by one",
                           manual=f"the hosts are yours to name: {hosts} for each, instead of {given}",
                           choice=choice))
    raise FIXES.Missing(message, fixes)


def wildcard_dns_note(a, domains):
    """What holds for the wildcards of DOMAINS with real DNS (wildcard_with_dns): said once at the start, in one line -
    with the SYN gate off for the run (syn_gate: the proxy decides there, and nothing is asked or refused before)."""
    return (f"with real DNS ({dns_option(a)}) the names below {', '.join(domains)} are opened as their connection "
            "proves them (HTTPS on port 443: the certificate for the name, or this host's own lookup); other ports and "
            "plain HTTP are asked about; the SYN gate is off for this run (a connection to an address nobody released "
            "reaches the connection proxy: no question and no refusal at the handshake)")


def check_user_homes(a):
    """A path option written ~NAME/... for a user this host does not know is refused naming the option and the value
    (pathlib's own "Could not determine home directory." names neither)."""
    for option, part in {**PATH_OPTIONS, "--config": str}.items():
        value = getattr(a, "workspaces" if option == "--workspace" else option[2:].replace("-", "_"), None)
        for item in value if isinstance(value, (list, tuple)) else [value]:
            path = part(str(item)) if item else ""
            if path.startswith("~") and os.path.expanduser(path).startswith("~"):
                user = path[1:].split("/", 1)[0]
                raise ValueError(f"{option} {path}: " + (f"there is no such user as {user!r} on this host, so ~{user} "
                                 "has no home directory" if user else "your own home directory is not known (HOME is "
                                 "not set)") + "; write the path out in full")
