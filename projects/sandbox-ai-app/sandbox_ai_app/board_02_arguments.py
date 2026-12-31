"""A part of board.py (see BOARD_PARTS: the parts run in its namespace, in order, as if their text stood in it). From a board to a start: values, the launcher's arguments, toolchains, rules, parsing a command line, the project document."""
from __future__ import annotations


def agent_parts(board, kind, connected=True):
    """The agents of BOARD's parts of KIND ("companion" or "helper"), in the board's order: of those connected to the
    agent (CONNECTED), else of all."""
    nodes = board.included() if connected else board.nodes
    return [str(n.props.get("agent")) for n in nodes if n.kind == kind and n.props.get("agent") in AGENTS]


def launcher_knows(sai, option):
    """Whether this sandbox-ai's launcher has OPTION (an older one has no --model or --effort)."""
    try:
        return sai is not None and option in _options(sai)
    except Exception as _exc:  # noqa: BLE001 - a launcher that does not load knows nothing
        applog.swallowed("board", "launcher_knows: a launcher that does not load knows nothing", _exc)
        return False


def workspaces_read_only(board):
    """Whether the start mounts its workspaces read-only: the launcher has one switch for all of them
    (--workspace-ro), so one part set read-only makes every folder of the start read-only."""
    return any(n.props.get("readonly") for n in board.included()
               if n.kind == "workspace" and str(n.props.get("path", "")).strip())


def workspace_summary(board, node):
    """What a folder part shows of its access: what the start does for it (not its own setting, which the launcher
    cannot hold apart from the others)."""
    left_off = node not in board.included()
    return tr("read-only") if workspaces_read_only(board) or (left_off and node.props.get("readonly")) else \
        tr("writable")


def values(board, sai=None):
    """({long option: value} of the included nodes, the agent, the agent arguments) - the form's format. The agent
    node's model and effort become --model and --effort where SAI's launcher has them (it turns them into the
    agent's own words); without SAI or with an older launcher the model goes to the agent's arguments."""
    found, agent_args = {}, []
    agent = board.first("agent")
    for node in board.included():
        for option in KINDS[node.kind].options:
            if option not in node.props:
                continue
            value = node.props[option]
            if isinstance(value, list):
                found.setdefault(option, [])
                found[option] = found[option] + [v for v in value if str(v).strip()]
            elif isinstance(value, bool):
                found[option] = found.get(option, False) or value
            elif value not in (None, "") and not backend.retired(option, value):  # an old --telemetry on: off
                found[option] = value
    workspaces = [n for n in board.included() if n.kind == "workspace" and str(n.props.get("path", "")).strip()]
    if workspaces:
        found["--workspace"] = [str(n.props["path"]).strip() for n in workspaces]
    if workspaces_read_only(board):
        found["--workspace-ro"] = True
    mounts = [n for n in board.included() if n.kind == "mount" and n.props.get("source")]
    if mounts:
        found["--mount"] = [f"{n.props['source']}:{n.props.get('dest', '')}:{n.props.get('mode') or 'ro'}" for n in mounts]
    servers = [n.props["name"] for n in board.included() if n.kind == "mcp" and n.props.get("name")]
    if servers:
        found["--mcp"] = servers
    ssh_keys = list(dict.fromkeys(str(n.props["name"]).strip() for n in board.included()
                                  if n.kind == "ssh" and str(n.props.get("name") or "").strip()))
    if ssh_keys:
        found["--ssh-key"] = ssh_keys
    # An MCP node's own limits (this board's; the server's own are the default): --mcp-limits NAME:memory=...
    limits = [mcp_limits_value(n.props["name"], n.props["limits"]) for n in board.included()
              if n.kind == "mcp" and n.props.get("name") and isinstance(n.props.get("limits"), dict)]
    if any(limits):
        found["--mcp-limits"] = [value for value in limits if value]
    # An MCP node's /work for this board's starts (the server's own is the default: the exchange folder, or what its
    # definition says): --mcp-mount NAME:/work=exchange|empty|workspace[:ro|rw]|FOLDER[:ro|rw]
    folders = [mcp_folder_value(n.props["name"], n.props["folder"]) for n in board.included()
               if n.kind == "mcp" and n.props.get("name") and n.props.get("folder")]
    if any(folders):
        found["--mcp-mount"] = [value for value in folders if value]
    # An MCP node's own variables (this board's; the server's own are the default): --mcp-env NAME:VAR=VALUE|VAR@SECRET
    variables = [value for n in board.included() if n.kind == "mcp" and n.props.get("name")
                 for value in mcp_env_values(n.props["name"], n.props.get("variables"))]
    if variables:
        found["--mcp-env"] = variables
    # An MCP node's link to one port of a service of the start: --mcp-service NAME:VAR=SERVICE:PORT
    links = [f"{n.props['name']}:{n.props['service_link']}" for n in board.included()
             if n.kind == "mcp" and n.props.get("name") and n.props.get("service_link")]
    if links:
        found["--mcp-service"] = links
    for kind, option in AGENT_PART_OPTIONS.items():
        named = list(dict.fromkeys(agent_parts(board, kind)))
        if named:
            found[option] = named
    services = [service_spec(n.props) for n in board.included() if n.kind == "service" and n.props.get("name")]
    if services:
        found["--service"] = services
    # The LLM node's own parameters (this board's; the server's are the default): --llm-param KEY=VALUE
    llm = next((n for n in board.included() if n.kind == "llm" and n.props.get("--llm")), None)
    params = LP.start_argv(llm.props.get("params")) if llm is not None and isinstance(llm.props.get("params"), dict) \
        else []
    if params:
        found["--llm-param"] = params
    proxy = board.first("proxy")
    if proxy is not None and proxy.props.get("enabled", True) is False:
        found["--no-proxy"] = True
    if agent is not None:
        if agent.props.get("model"):
            if launcher_knows(sai, "--model"):
                found["--model"] = str(agent.props["model"])
            else:
                agent_args += ["--model", str(agent.props["model"])]
        if agent.props.get("effort") and launcher_knows(sai, "--effort"):
            found["--effort"] = str(agent.props["effort"])
        from . import thinking
        # (kept for an agent without the switch too, as a command line or project file had it: the launcher refuses it
        # and problems() says why - nothing is dropped silently)
        if agent.props.get("thinking") in thinking.VALUES and launcher_knows(sai, thinking.OPTION):
            found[thinking.OPTION] = str(agent.props["thinking"])
        try:
            agent_args += shlex.split(agent.props.get("arguments") or "")
        except ValueError:
            pass
    return (agent.props.get("agent", "claude") if agent else "claude"), found, agent_args


# Choices whose launcher default a security mode changes (modes.py: lax asks nothing, high and paranoid check every
# push): a value given equal to the launcher's default still says "this, whatever the mode defaults to" - kept on
# the board and written, not dropped as if unset.
MODE_CHOICES = ("--ask", "--privacy-check")


MODE_ORDER = ("open", "lax", "low", "medium", "high", "paranoid")


def board_mode(board, plan=None):
    """The security mode the board's start gives: the launcher's PLAN of it (its dry run) says, else --mode in Other
    options (the last one), else the project file's own key; a floor (--mode-at-least, a preset's) above medium holds
    where nothing says more. "" when none is known."""
    named = ((plan or {}).get("mode") or {}).get("name") if isinstance((plan or {}).get("mode"), dict) else None
    if isinstance(named, str) and named:
        return named
    tokens, mode, floor, index = [str(t) for t in board.extra], "", "", 0
    while index < len(tokens):
        name, equals, attached = tokens[index].partition("=")
        if name in ("--mode", "--mode-at-least"):
            value = attached if equals else tokens[index + 1] if index + 1 < len(tokens) else ""
            index += 0 if equals else 1
            if name == "--mode":
                mode = value
            else:
                floor = value
        index += 1
    mode = mode or str(board.document_extra.get("mode") or "")
    if floor in ("high", "paranoid") and (mode not in MODE_ORDER or MODE_ORDER.index(floor) > MODE_ORDER.index(mode)):
        return floor
    return mode


def choice_default(sai, board, long, plan=None):
    """The value a choice of MODE_CHOICES has when the part leaves it unset: the board's security mode's own default for
    it (lax asks nothing: --ask off; PLAN: the launcher's dry run of the board, which knows the mode), else the
    launcher's."""
    option = _options(sai)[long]
    try:
        modes = sai.launcher.load_modes()
        given = modes.MODES.get(board_mode(board, plan), {}).get(long.lstrip("-").replace("-", "_"))
    except Exception:  # (a launcher without modes: its own default)
        given = None
    return str(given) if given else str(option.default)


def options_argv(options, found):
    """Launcher arguments of FOUND ({long option: value}) for OPTIONS (backend.argv_from_values), and a value of
    MODE_CHOICES that equals the launcher's default as an option of its own."""
    argv = backend.argv_from_values(options, found)
    for option in options:
        value = str(found.get(option.long) or "").strip()
        if option.long in MODE_CHOICES and value and value == str(option.default):
            argv += option.pair(value)
    return argv


def to_argv(sai, board, workspaces=True):
    """The launcher options of the board, in the parser's order, then Board.extra. Without WORKSPACES, the
    --workspace options are left out (a project file names its own)."""
    options = _options(sai)
    agent, found, _ = values(board, sai)
    if not workspaces:
        found.pop("--workspace", None)
    return options_argv(list(options.values()), found) + backend.without_retired(board.extra)


def document_argv(board):
    """The options of the project file's own keys that no node holds (Board.document_extra): its security mode,
    canaries, kept HOME, debug logs, name and budget. A board start passes --no-config, so without these a paranoid
    project would start as medium; given first, so an option the board sets itself wins (as on the command line
    over a project file)."""
    extra, argv = board.document_extra, []
    if isinstance(extra.get("mode"), str) and extra["mode"]:
        argv += ["--mode", extra["mode"]]
    if "canaries" in extra:
        chosen = extra["canaries"]
        argv += ["--canaries", ",".join(map(str, chosen))] if isinstance(chosen, list) and chosen else ["--no-canaries"]
    if extra.get("keep") in (True, False):
        argv.append("--keep" if extra["keep"] else "--no-keep")
    if extra.get("log_debug") is True:
        argv.append("--log-debug")
    if isinstance(extra.get("name"), str) and extra["name"]:
        argv += ["--project-name", extra["name"]]
    if "budget" in extra and not isinstance(extra["budget"], (bool, dict, list)) and extra["budget"] is not None:
        argv += ["--budget", str(extra["budget"])]  # (as the launcher takes it from the file: merge_config)
    if isinstance(extra.get("login"), str) and extra["login"]:
        argv += ["--login", extra["login"]]  # (the project's named login: sandbox-ai login AGENT --name NAME)
    return argv


WORKSPACE_NOT_MADE = re.compile(r"Workspace (/.+?) does not exist and cannot be created")


def folder_of_this_machine(message, host):
    """A sentence for the launcher's refusal MESSAGE of a start on HOST (not this machine) whose workspace cannot be
    made there while it is a folder of this machine: the board names a folder of this machine for a start elsewhere.
    "" otherwise. (User report 2026-11-29: "/mnt is not writable for you - stimmt nicht, ab home ist /mnt writeable":
    the check ran on the board's host, which has no /mnt/ext.)"""
    match = WORKSPACE_NOT_MADE.search(str(message or ""))
    if host in (None, "local") or match is None or not os.path.isdir(match.group(1)):
        return ""
    return tr("{path} is a folder of this machine, and the board starts on {host}, where it is not there: choose a "
              "folder of {host} as the workspace, or start on this machine.", path=printable(match.group(1)),
              host=printable(host))


def project_rules(board):
    """The project's own ruleset (.sandbox-ai.json "rules", on the approvals node), or None."""
    approvals = board.first("approvals")
    rules = approvals.props.get("rules") if approvals is not None else None
    return rules if isinstance(rules, dict) else None


def rules_copy(rules):
    """A private copy of the project's ruleset RULES outside every workspace (the app's settings, named by its
    sha256), for --rules: a board start passes --no-config, and the ruleset must hold all the same."""
    import hashlib
    data = (json.dumps(rules, indent=2, sort_keys=True) + "\n").encode()
    folder = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "app" / "rules"
    target = folder / f"{hashlib.sha256(data).hexdigest()}.json"
    if not (target.is_file() and not target.is_symlink() and target.read_bytes() == data):
        backend.write_private_text(target, data.decode())  # (the bytes it is named by: written once)
    return target


def rules_argv(board, local=True, rules_there=None):
    """["--rules", FILE] of the project's ruleset (project_rules) for a board start: on this machine (LOCAL) a copy
    outside every workspace (rules_copy), on another host the file it was copied to there (RULES_THERE:
    backend.host_receive_rules, which board_view does first); [] without one, or while it is not copied there yet."""
    rules = project_rules(board)
    if rules is None:
        return []
    if local:
        return ["--rules", str(rules_copy(rules))]
    return ["--rules", str(rules_there)] if rules_there else []


def rules_digest(rules):
    """The sha256 of the ruleset RULES as it is sent and kept (rules_copy, rules receive): which copy on a host is
    of the board's ruleset as it is now."""
    import hashlib
    return hashlib.sha256((json.dumps(rules, indent=2, sort_keys=True) + "\n").encode()).hexdigest()


def launcher_argv(sai, board, local=True, rules_there=None):
    """What the launcher checks in a dry run and what a board start runs: the board alone (--no-config: a trusted
    project file in the workspace would be merged in otherwise), with the project file's own keys as options
    (document_argv) and its ruleset as --rules (rules_argv: on this machine a copy outside every workspace, on another
    host RULES_THERE, the file it was copied to there). Nothing of the project file is left out silently: a start on
    another host copies the ruleset there first (board_view)."""
    # (the launcher's own options of one start - an older board's extra may hold them - never go: the check is the
    # start, which drops them too; R1-3)
    return backend.without_internal(document_argv(board) + to_argv(sai, board)) + rules_argv(board, local, rules_there) \
        + ["--no-config"]


def toolchain_registries(value, found):
    """(hosts, presets) the toolchain VALUE (NAME or NAME@VERSION, as --toolchain takes it) needs opened, as the
    host's store and signed catalog say (FOUND: backend.host_toolchains), with those of the toolchains it requires;
    None when it is in neither (typed, not known there)."""
    choices = backend.toolchain_choices(found or {})
    by_value = {choice["value"]: choice["row"] for choice in choices}
    by_name = {}
    for choice in choices:  # (the store's newest first: what NAME alone starts)
        by_name.setdefault(choice["name"], choice["row"])
    row = by_value.get(str(value)) or by_name.get(str(value).partition("@")[0])
    if row is None:
        return None
    hosts, presets, seen = [], [], set()

    def take(entry):
        if entry["name"] in seen:
            return
        seen.add(entry["name"])
        for name in entry.get("requires") or []:
            if name in by_name:
                take(by_name[name])
        hosts.extend(host for host in entry.get("hosts") or [] if isinstance(host, str) and host not in hosts)
        presets.extend(p for p in entry.get("allow") or [] if isinstance(p, str) and p not in presets)
    take(row)
    return hosts, presets


def security_mode(board, plan=None):
    """The security mode of BOARD's start: as the launcher's PLAN of it says (its dry run: the option, the project
    file's, your default), else the board's own option (--mode among Other options), else the project file's
    ("mode"), else None (not known yet)."""
    mode = (plan or {}).get("mode")
    if isinstance(mode, dict) and isinstance(mode.get("name"), str):
        return mode["name"]
    other = board.first("other")
    tokens = [str(token) for token in (other.props.get("tokens") or [])] if other is not None else []
    found = None
    for index, token in enumerate(tokens):
        if token in ("--mode", "-mo") and index + 1 < len(tokens):
            found = tokens[index + 1]
        elif token.startswith("--mode="):
            found = token.partition("=")[2]
    if found is None and isinstance(board.document_extra.get("mode"), str) and board.document_extra["mode"]:
        found = board.document_extra["mode"]  # (the project file's own key: document_argv gives it as --mode first)
    return found


def toolchain_needs(board, found, plan=None):
    """What the board's toolchains need of the network, and what the start does about it:
    [{"toolchain", "needs": [host or "--allow-PRESET"], "state", "why"}] - STATE "opened" (set by the start itself),
    "closed" (the part says so: --toolchain-offline, or the network is offline), "refused" (WHY: "mode high", the
    administrator's policy), "none" (it needs nothing), "unknown" (not in the store or catalog of FOUND). PLAN: the
    launcher's dry run of this very board (its "mode", "toolchain_hosts"): the truth where it is there; before it
    the board's own options decide (--mode high among Other options)."""
    _, values_, _ = values(board)
    offline = bool(values_.get("--toolchain-offline") or values_.get("--offline"))
    mode = security_mode(board, plan)
    closed = set(((plan or {}).get("toolchain_hosts") or {}).get("closed") or []) \
        if isinstance((plan or {}).get("toolchain_hosts"), dict) else None
    return needs_rows(values_.get("--toolchain", []), found, offline, mode, closed)


def needs_rows(toolchains, found, offline=False, mode=None, closed=None):
    """toolchain_needs' rows for the --toolchain values TOOLCHAINS: OFFLINE (their registries are kept closed), MODE
    (the security mode: high and paranoid refuse them), CLOSED (what the launcher's plan left closed, or None)."""
    rows = []
    for value in toolchains:
        needs = toolchain_registries(value, found)
        if needs is None:
            rows.append({"toolchain": str(value), "needs": [], "state": "unknown", "why": ""})
            continue
        wanted = [*needs[0], *(f"--allow-{preset}" for preset in needs[1])]
        if not wanted:
            state, why = "none", ""
        elif offline:
            state, why = "closed", "offline"
        elif mode in ("high", "paranoid"):
            state, why = "refused", f"mode {mode}"
        elif closed is not None and any(item in closed for item in wanted):
            state, why = "refused", "policy"
        else:
            state, why = "opened", ""
        rows.append({"toolchain": str(value), "needs": wanted, "state": state, "why": why})
    return rows


# The sources of what a start may reach (agent_sandbox.reach, in the launcher's dry-run plan as "reach") that are
# another part of the board - not the Network part's own fields, the agent's provider, a profile, the project file or
# an approval -, and the kind of part that opens each: what the Network part lists, read-only.
REACH_PARTS = {"toolchain": "toolchains", "git-login": "git", "api-key": "agent", "publish": "agent", "llm": "llm",
               "feature": "agent"}


def opened_by_parts(board, plan):
    """What the other parts of BOARD open, as the launcher's dry run of this very board says it (PLAN): {"opened":
    [the plan's "reach" entries whose source is another part (REACH_PARTS)], "closed": [what the toolchains need and
    the start keeps closed: the plan's "toolchain_hosts"."closed"], "why": why they stay closed - "mode high", "mode
    paranoid" (refused), "offline" (the board says so: the Toolchains part's check box, or no network at all), "policy"
    (the administrator's), "" (nothing closed)}. None without a plan that says what the start may reach (no check
    yet, a refused board, a sandbox-ai before 0.1.245). Nothing is worked out here a second time: what is open is
    reach()'s, what is closed the plan's own list; only the reason is put into words."""
    reach = plan.get("reach") if isinstance(plan, dict) else None
    if not isinstance(reach, list):
        return None
    opened = [entry for entry in reach if isinstance(entry, dict) and entry.get("source") in REACH_PARTS]
    hosts = plan.get("toolchain_hosts") if isinstance(plan.get("toolchain_hosts"), dict) else {}
    closed = [str(item) for item in hosts.get("closed") or [] if isinstance(item, str)]
    why = ""
    if closed:
        _, values_, _ = values(board)
        mode = security_mode(board, plan)
        why = f"mode {mode}" if mode in ("high", "paranoid") else \
            "offline" if values_.get("--toolchain-offline") or values_.get("--offline") or plan.get("offline") else \
            "policy"
    return {"opened": opened, "closed": closed, "why": why}


def registry_shown(value):
    """A registry as the Board names it: a host as it is, a preset of the launcher (--allow-github) by its name."""
    return {"--allow-pypi": "PyPI", "--allow-github": "GitHub", "--allow-gitlab": "GitLab", "--allow-npm": "npm",
            "--allow-kernel-org": "kernel.org", "--allow-duckduckgo": "DuckDuckGo"}.get(value, value)


def toolchain_needs_lines(rows):
    """The lines the Board shows for ROWS (toolchain_needs): one per toolchain, what it needs and what happens."""
    lines = []
    for row in rows:
        needs = ", ".join(registry_shown(item) for item in row["needs"])
        if row["state"] == "unknown":
            lines.append(tr("{toolchain}: not in the store or the signed catalog of this host - what it needs is "
                            "not known", toolchain=printable(row["toolchain"])))
        elif row["state"] == "none":
            lines.append(tr("{toolchain}: needs no registry", toolchain=printable(row["toolchain"])))
        elif row["state"] == "opened":
            lines.append(tr("{toolchain}: opened at the start: {needs}", toolchain=printable(row["toolchain"]),
                            needs=printable(needs)))
        elif row["state"] == "closed":
            lines.append(tr("{toolchain}: needs {needs} - kept closed (you chose so)",
                            toolchain=printable(row["toolchain"]), needs=printable(needs)))
        elif row["why"] == "policy":
            lines.append(tr("{toolchain}: needs {needs} - refused by the administrator's policy",
                            toolchain=printable(row["toolchain"]), needs=printable(needs)))
        else:
            lines.append(tr("{toolchain}: needs {needs} - refused by {why}", toolchain=printable(row["toolchain"]),
                            needs=printable(needs), why=printable(row["why"])))
    return lines


def check_argv(sai, board, local=True, rules_there=None):
    """launcher_argv for a dry run: without the MCP servers the project itself defines (project_servers). The
    launcher knows them only from the trusted project file, which a board start with them uses (Apply writes it);
    with --no-config the dry run refused them as unknown although the start finds them. The board checks them."""
    own, argv, result, index = set(project_servers(board)), launcher_argv(sai, board, local, rules_there), [], 0
    while index < len(argv):
        item = argv[index]
        if item in ("--mcp", "--mcp-limits", "--mcp-env", "--mcp-service") and index + 1 < len(argv) and \
                (argv[index + 1] if item == "--mcp" else argv[index + 1].partition(":")[0]) in own:
            index += 2
            continue
        if item.startswith(("--mcp=", "--mcp-limits=", "--mcp-env=", "--mcp-service=")) and \
                item.partition("=")[2].partition(":")[0] in own:
            index += 1
            continue
        result.append(item)
        index += 1
    return result


def project_servers(board):
    """The names of the MCP servers the board uses that the project itself defines (.sandbox-ai.json
    "mcp_servers", e.g. a preset's search server). The launcher knows them only from the trusted project file:
    a start with --no-config would refuse them ("Unknown MCP server")."""
    return [n.props["name"] for n in board.included() if n.kind == "mcp" and n.props.get("name")
            and n.props.get("project") and isinstance(n.props.get("definition"), dict)]


UNKNOWN_SERVERS = re.compile(r"^(?:(?:agent-sandbox|sandbox-ai): )?Unknown MCP server: ([^;.]+)[;.]")


def unknown_servers(texts):
    """The names of the MCP servers the launcher's refusals TEXTS call unknown ("Unknown MCP server: search, fetch;
    defined: ..."), each once, in their order."""
    found = []
    for text in texts:
        match = UNKNOWN_SERVERS.match(str(text).strip())
        for name in (match.group(1).split(",") if match else []):
            if name.strip() and name.strip() not in found:
                found.append(name.strip())
    return found


def adopt_project_servers(sai, board, directory, names=None):
    """The MCP parts of BOARD that the trusted project file of DIRECTORY (this machine's .sandbox-ai.json) defines
    itself, marked as the project's own - "project" and "definition", as from_project makes them - where they are
    not: a board made from the options a session was started with (its active board, a start seeded from it) names
    `--mcp search` like any registered server, and its start with --no-config was refused ("Unknown MCP server:
    search, fetch ... this start reads no project file there"; the user 2026-11-29). NAMES: only those (the ones
    the launcher refused as unknown); None: every one the file defines. Nothing of a file that is not trusted (or
    changed since) is taken: its board says so itself. [name] of those marked."""
    if not directory or sai is None:
        return []
    try:
        review = sai.review_project(directory)
    except (OSError, ValueError):
        return []
    servers = review.document.get("mcp_servers") if isinstance(review.document, dict) else None
    if not review.trusted or review.problems or not isinstance(servers, dict):
        return []
    marked = []
    for node in board.of_kind("mcp"):
        name = node.props.get("name")
        if name in servers and isinstance(servers[name], dict) and not is_project_server(node) and \
                (names is None or name in names):
            node.props.update(definition=json.loads(json.dumps(servers[name])), project=True)
            marked.append(name)
    return marked


def is_project_server(node):
    """Whether the MCP part NODE is one the project defines itself (project_servers)."""
    return bool(node.props.get("project")) and isinstance(node.props.get("definition"), dict)


def file_start_argv(sai, board):
    """The launcher options of a start that takes the board from its written and trusted project file: the
    main workspace (where the file is; the launcher applies it, its MCP servers included) and the options a
    project file may not carry (--mode, --name, --rules ...), nothing else (the file's options would be given
    twice otherwise)."""
    _, found, _ = values(board, sai)
    workspaces = list(found.get("--workspace", []))
    forbidden = set(sai.launcher.CONFIG_FORBIDDEN) - {"--workspace", "--config", "--no-config", "--"}
    # (and the values a project file may not hold, which project_document leaves out: --llm-traffic all)
    kept = {name: value for name, value in found.items() if name in forbidden or backend.project_refused(name, value)}
    argv = backend.argv_from_values(list(_options(sai).values()), kept)
    refused, extra = _refused_extra(board.extra)
    argv += [t for group in extra_groups(sai, extra) if group[0].split("=", 1)[0] in forbidden for t in group]
    return argv + refused + (["--workspace", workspaces[0]] if workspaces else [])


# Options of Board.extra a project file may not hold that are one of its keys: Apply writes them as that key (the
# board's --mode high is the file's "mode": "high"), so the file means what the board means.
EXTRA_KEYS = {"--mode": "mode", "--project-name": "name"}


def extra_groups(sai, tokens):
    """TOKENS (Board.extra) as groups: an option the launcher knows with its value (--X=V, or --X V), a flag, a token
    of its own. What takes a project file's options apart or keeps some of them never cuts an option from its value."""
    try:  # (every option of the parser, the hidden ones too: --session)
        actions = sai.launcher.option_actions()
    except Exception as _exc:  # noqa: BLE001 - an older launcher: the options the app offers
        applog.swallowed("board", "extra_groups: an older launcher: the options the app offers", _exc)
        actions = {name: argparse.Namespace(nargs=0 if o.kind == "flag" else None, const=o.const)
                   for name, o in (_options(sai) if sai is not None else {}).items()}
    tokens, groups, index = [str(t) for t in tokens], [], 0
    while index < len(tokens):
        name, equals, _ = tokens[index].partition("=")
        action = actions.get(name) if tokens[index].startswith("--") else None
        takes = action is not None and action.nargs != 0 and not equals and index + 1 < len(tokens)
        if takes and action.nargs == "?" and tokens[index + 1].startswith("-"):
            takes = False  # (an optional value not given: --browser alone)
        groups.append(tokens[index:index + (2 if takes else 1)])
        index += 2 if takes else 1
    return groups


def _refused_extra(tokens):
    """([tokens of the values a project file may not hold], [the other tokens]) of a board's extra TOKENS: "--llm-traffic
    all" and "--llm-traffic=all" (backend.PROJECT_REFUSED_VALUES) apart from the rest; the gone ones (--telemetry on)
    in neither."""
    refused, rest, index = [], [], 0
    tokens = backend.without_retired(tokens)
    while index < len(tokens):
        token = tokens[index]
        name, equals, value = token.partition("=")
        if equals and backend.project_refused(name, value):
            refused.append(token)
        elif not equals and index + 1 < len(tokens) and backend.project_refused(token, tokens[index + 1]):
            refused += tokens[index:index + 2]
            index += 1
        else:
            rest.append(token)
        index += 1
    return refused, rest


def command_line(sai, board):
    team = team_values(sai, board) if team_node(board) is not None else None
    if team is not None and sai is not None:
        try:
            return shlex.join(["sandbox-ai", *sai.team_start_args("local", **team)])
        except (ValueError, AttributeError):
            pass  # (what is missing is a problem of the board: the start of one sandbox is shown meanwhile)
    agent, argv, agent_args = start_argv(sai, board)
    return shlex.join(["sandbox-ai", agent, *argv, *(["--", *agent_args] if agent_args else [])])


# -- one start, two views: the board and its command line are the same start --

def start_argv(sai, board):
    """(agent, launcher options, the agent's arguments) of the board's start, as its command line gives them: the
    project file's own keys as options first (document_argv), then the board's (to_argv); debug logs the file and
    the part Logs both ask for are named once. What parse_command reads and with_start puts back onto the board."""
    agent, _, agent_args = values(board, sai)
    own, options = document_argv(board), to_argv(sai, board)
    if "--log-debug" in own and "--log-debug" in options:
        own = [token for token in own if token != "--log-debug"]
    return agent, own + options, agent_args


def start_values(sai, board):
    """(agent, {long option: value}, the agent's arguments) of the board's start: what the Expert view's fields show -
    every option of start_argv, read as the launcher's parser reads it."""
    agent, argv, agent_args = start_argv(sai, board)
    found, _ = backend.values_from_argv(list(_options(sai).values()), argv, backend.canonical_of(sai))
    return agent, found, agent_args


def parse_command(sai, text, known=()):
    """(host or None, agent, launcher options, the agent's arguments) of the command line TEXT of one start, as a
    shell reads it: [sandbox-ai] [hosts run HOST [--]] AGENT [options] [-- the agent's arguments]. ValueError says why
    a text is none (translated: shown below the field): a quotation mark not closed, no agent, an option the launcher
    does not have, an option without its value, a word that belongs to no option. Nothing of such a text is used.
    KNOWN: tokens that may stay although the parser does not know them (what the board holds of them already, of a
    project file of another version)."""
    try:
        words = shlex.split(str(text).replace("\\\n", " "))
    except ValueError as exc:
        why = {"No closing quotation": tr("a quotation mark is not closed"),
               "No escaped character": tr("a backslash at the end escapes nothing")}.get(str(exc), str(exc))
        raise ValueError(tr("The command line cannot be read: {why}", why=why)) from None
    if words and os.path.basename(words[0]) == "sandbox-ai":
        words = words[1:]
    host = None
    if words[:2] == ["hosts", "run"]:
        if len(words) < 3 or words[2] == "--" or words[2].startswith("-"):
            raise ValueError(tr("hosts run needs the name of the host it starts on: sandbox-ai hosts run HOST -- "
                                "AGENT [options]"))
        host, words = words[2], words[3:]
        if words[:1] == ["--"]:
            words = words[1:]
    agents = list(getattr(sai, "agents", None) or AGENTS)
    form = tr("sandbox-ai AGENT [options] [-- the agent's arguments]")
    if not words:
        raise ValueError(tr("Name the agent first: {form} (agents: {agents})", form=form, agents=", ".join(agents)))
    agent, rest = words[0], words[1:]
    if agent not in agents:
        raise ValueError(tr("{word} is not an agent of sandbox-ai: the line of a start is {form} (agents: {agents})",
                            word=printable(agent), form=form, agents=", ".join(agents)))
    cut = rest.index("--") if "--" in rest else len(rest)
    argv, agent_args = rest[:cut], rest[cut + 1:]
    options = _options(sai)
    _, unknown = backend.values_from_argv(list(options.values()), argv, backend.canonical_of(sai))
    try:  # (every option of the parser, the hidden ones too: --session)
        actions = set(sai.launcher.option_actions())
    except Exception as _exc:  # noqa: BLE001 - an older launcher: the options the app offers
        applog.swallowed("board", "parse_command: an older launcher: the options the app offers", _exc)
        actions = set(options)
    allowed = [str(token) for token in known]
    for index, token in enumerate(unknown):
        name = token.partition("=")[0]
        if name in options:  # (values_from_argv leaves an option without its value among the unknown)
            raise ValueError(tr("{option} needs a value", option=name))
        if name in actions or (index and unknown[index - 1] in actions and unknown[index - 1] not in options):
            continue  # an option of the launcher the app has no field for, and its value: kept as it is
        if token in allowed:
            allowed.remove(token)
            continue
        if token.startswith("-"):
            raise ValueError(tr("sandbox-ai has no option {option}", option=printable(name)))
        raise ValueError(tr("{word} belongs to no option (the agent's own arguments come after --)",
                            word=printable(token)))
    return host, agent, argv, agent_args


DOCUMENT_OPTIONS = {"--mode": "mode", "--canaries": "canaries", "--no-canaries": "canaries", "--keep": "keep",
                    "--no-keep": "keep", "--project-name": "name", "--budget": "budget", "--login": "login"}


def _document_of(sai, board, argv):
    """(the project file's own keys, the other options) of the options ARGV put onto BOARD: an option that is one
    of the keys the board's file has already (its mode, canaries, kept HOME, name, budget, debug logs: document_argv)
    is that key again, changed or - no longer in ARGV - gone; any other option stays an option (Other options)."""
    before = json.loads(json.dumps(board.document_extra))
    held = {key for key in ("mode", "canaries", "keep", "name", "budget", "login") if key in before
            and document_argv(_only(board, key))}
    tokens = list(backend.canonical_of(sai)(list(argv))) if sai is not None else list(argv)
    found, rest = {}, []
    for group in extra_groups(sai, tokens):
        name, equals, attached = group[0].partition("=")
        key = DOCUMENT_OPTIONS.get(name)
        value = attached if equals else (group[1] if len(group) == 2 else None)
        if key not in held or (name in ("--mode", "--canaries", "--project-name", "--budget", "--login")
                               and value is None):
            rest += group
        elif name == "--canaries":
            found[key] = [item for item in value.split(",") if item]
        elif name in ("--no-canaries", "--keep", "--no-keep"):
            found[key] = [] if name == "--no-canaries" else name == "--keep"
        else:
            found[key] = value
    logs = board.first("logs")
    if before.get("log_debug") is True:
        if "--log-debug" not in rest:
            before.pop("log_debug")
        elif not (logs is not None and logs.props.get("--log-debug")):
            rest.remove("--log-debug")  # (the file's own: the part Logs does not ask for them itself)
    after = {key: value for key, value in before.items() if key not in held}
    for key, value in found.items():  # (said the same: kept as the file has it - a budget 5, not "5")
        same = document_argv(_only(board, key)) == document_argv(_only(board, key, value))
        after[key] = before[key] if same else value
    return {key: after[key] for key in [*before, *after] if key in after}, rest


def _only(board, key, *value):
    """A board with nothing but the project file's key KEY (BOARD's, or VALUE): what document_argv makes of it."""
    probe = Board()
    probe.document_extra = {key: value[0] if value else board.document_extra[key]}
    return probe


def with_start(sai, board, agent, argv, agent_args=()):
    """A new board: BOARD with the start AGENT ARGV -- AGENT_ARGS put onto it (what parse_command read, or the Expert
    view's fields). The start is exactly that line afterwards (start_argv); the board stays the one it was wherever
    the line says nothing else - every part that is there keeps its number, its place, its connections and what only
    the board holds of it (a project's own MCP definition and ruleset, bridges and the team, placeholders' labels,
    parts that are not connected). A part the line needs and the board has not is put at a free place of its column;
    a folder, mount, MCP server or service the line no longer names goes (a server the project itself defines stays,
    not connected); any other part the line no longer sets stays, with nothing set. The agent's arguments are kept as
    they are given (a --model among them is not taken for the board's model: it may be typed letter by letter).
    The same line as the board's own changes nothing."""
    agent_args = [str(word) for word in agent_args]
    argv = backend.without_internal(argv)  # (a recorded start's own --start-id, --pod-name ...: each start sets its own)
    if (str(agent), list(argv), agent_args) == start_argv(sai, board):
        return Board.from_state(board.state())
    own, rest = _document_of(sai, board, argv)
    fresh = from_argv(sai, agent, rest)
    fresh.first("agent").props["arguments"] = shlex.join(agent_args)
    result = Board.from_state(board.state())
    result.document_extra = own
    lead = result.first("agent")

    def put(node, source):
        # What the line says replaces the part's options and its own settings of the line (LINE_PROPS); what only the
        # board holds stays - and an option the part has open without a value yet (a session to take the login from,
        # chosen and not named: no part of any line).
        derived = LINE_PROPS.get(node.kind, ())
        kept = node.props if node.kind != "service" else {}
        node.props = {**{key: value for key, value in kept.items()
                         if (not prop_set(value) if key.startswith("--") else key not in derived)},
                      **json.loads(json.dumps(source.props))}

    def join(node):
        if lead is not None and not result.connected(node):
            edge = (node.id, lead.id) if (node.kind, "agent") in EDGES else (lead.id, node.id)
            result.edges.add(edge)

    def own_server(node):
        return node.kind == "mcp" and node.props.get("project") and isinstance(node.props.get("definition"), dict)

    order = {}
    for kind in LINE_KINDS:
        wanted = fresh.of_kind(kind)
        there = sorted(result.of_kind(kind), key=lambda n: not result.connected(n))  # (a connected one first)
        was = {node.id for node in there if result.connected(node)}
        pairs, left = [], []
        for node in wanted:  # the same folder or server: the same part
            match = next((old for old in there if old.key() == node.key()), None)
            if match is None:
                left.append(node)
            else:
                there.remove(match)
                pairs.append((node, match))
        spare = [old for old in there if old.id in was and not own_server(old)]
        for node in left:  # another folder where one was (a path edited): its part, with what the line says alone
            match = spare.pop(0) if spare else None
            if match is not None:
                there.remove(match)
                match.props = {}
            pairs.append((node, match))
        made = {}
        for node, match in pairs:
            if match is None:
                match = result.add(kind)
                result.place_free(match)
            put(match, node)
            join(match)
            made[id(node)] = match
        for old in there:  # no longer named
            if old.id not in was:
                continue
            if own_server(old):
                result.edges = {edge for edge in result.edges if old.id not in edge}
            else:
                result.remove(old.id)
        order[kind] = [made[id(node)] for node in wanted]
    for kind in KINDS.values():
        if kind.key in LINE_KINDS or kind.key in BUNDLE_APP_KINDS:
            continue
        source, node = fresh.first(kind.key), result.first(kind.key)
        if source is None and node is None:
            continue
        if node is None:
            node = result.add(kind.key)
            result.place_free(node)
        put(node, source if source is not None else Node(0, kind.key, _unset(node)))
    # The parts a line names one by one, in the line's order (the first folder is /work): each in a place of the list
    # one of them had.
    for kind, nodes in order.items():
        slots = sorted(result.nodes.index(node) for node in nodes)
        for slot, node in zip(slots, nodes):
            result.nodes[slot] = node
    if start_argv(sai, result) == start_argv(sai, board):
        return Board.from_state(board.state())  # (the same start, said another way: nothing changes)
    return result


def _unset(node):
    """The settings of a part the line says nothing of: its switch as it is by default (the proxy on), no tokens."""
    return {"enabled": True} if node.kind == "proxy" else {"tokens": []} if node.kind == "other" else {}


def left_out_of_file(sai, board):
    """[option words] of the board that project_document leaves out of the project file because a file may not hold
    them (--auth-from-session, --rules FILE, an option of Board.extra such as --name, a value such as --llm-traffic all):
    they stay on the board and in its own starts (file_start_argv). Those that are a key of the file (--mode,
    --project-name) are written as it and not among them."""
    _, found, _ = values(board, sai)
    forbidden = set(sai.launcher.CONFIG_FORBIDDEN) - {"--workspace", "--config", "--no-config", "--"}
    left = [shlex.join(backend.argv_from_values(list(_options(sai).values()), {name: value}))
            for name, value in found.items() if name in forbidden or backend.project_refused(name, value)]
    refused, rest = _refused_extra(board.extra)
    left += [shlex.join(group) for group in extra_groups(sai, refused)]
    left += [shlex.join(group) for group in extra_groups(sai, rest)
             if group[0].partition("=")[0] in forbidden and group[0].partition("=")[0] not in EXTRA_KEYS]
    return [words for words in left if words]


def project_document(sai, board):
    """(.sandbox-ai.json document, main workspace) of the board: the first workspace is where the file lives,
    further ones are listed; options a project file may not set are left out (and kept in nothing: the
    window shows them as problems first) - those that are a key of the file (EXTRA_KEYS: --mode, --project-name) are
    written as that key -, and so are values it may not hold (--llm-traffic all: the
    launcher refuses the file with them; a start from the file gives them on its command line, file_start_argv)."""
    agent, found, agent_args = values(board, sai)
    workspaces = list(found.get("--workspace", []))
    forbidden = set(sai.launcher.CONFIG_FORBIDDEN)
    kept = {name: value for name, value in found.items()
            if name not in forbidden and not backend.project_refused(name, value)}
    options = _options(sai)
    argv = options_argv(list(options.values()), kept)
    moved = {}
    for group in extra_groups(sai, _refused_extra(board.extra)[1]):
        name, equals, attached = group[0].partition("=")
        if name not in forbidden:
            argv += group
        elif name in EXTRA_KEYS and (equals or len(group) == 2):
            moved[EXTRA_KEYS[name]] = attached if equals else group[1]  # (the last one wins, as on the command line)
    known = set(getattr(sai.launcher, "CONFIG_KEYS", ()))
    document = {"version": 1, "agent": agent, "options": argv,
                **{k: v for k, v in {**board.document_extra, **moved}.items() if k in known}}
    servers = {n.props["name"]: n.props["definition"] for n in board.of_kind("mcp")
               if n.props.get("project") and n.props.get("name") and isinstance(n.props.get("definition"), dict)}
    if servers:
        document["mcp_servers"] = servers
    approvals = board.first("approvals")
    if approvals is not None and isinstance(approvals.props.get("rules"), dict):
        document["rules"] = approvals.props["rules"]
    if workspaces[1:]:
        document["workspaces"] = workspaces[1:]
    if agent_args:
        document["agent_args"] = agent_args
    return document, (workspaces[0] if workspaces else None)
