# Part 5 of 5 of sandbox/webui.py: not a module. webui.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of webui.py.
def no_canaries(value):
    """Whether VALUE (as `defaults set canaries` takes it) names no canary category at all, whatever the host's
    categories are: false, [], "none", ["none"]."""
    if value is False:
        return True
    items = value.split(",") if isinstance(value, str) else value if isinstance(value, list) else None
    if items is None or not all(isinstance(item, str) for item in items):
        return False
    return {item.strip() for item in items if item.strip()} <= {"none"}


def canary_set(value, categories):
    """The canary categories VALUE names, as `defaults set canaries` takes it (canary.parse_categories): false, a list,
    "a,b", "all" or "none"; [] and ["none"] are none. Anything else: refused (400)."""
    if value is False:
        return set()
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, list) and all(isinstance(item, str) for item in value):
        items = value
    else:
        raise Refused(400, "canaries is false, a list of categories, all or none")
    names = {item.strip() for item in items if item.strip()}
    if names == {"all"}:
        return set(categories)
    if names <= {"none"}:
        return set()
    if names - set(categories):
        raise Refused(400, f"canary categories are {', '.join(categories)}, all or none")
    return names


def names_workspace(options):
    """Whether OPTIONS (a start's, before a "--") name a workspace: --workspace DIR, --workspace=DIR, -w DIR, -wDIR."""
    for word in options:
        if word == "--":
            return False
        if word in ("--workspace", "-w") or word.startswith("--workspace=") or \
                (word.startswith("-w") and not word.startswith("-wa")):
            return True
    return False


def as_given_on(host, runner=None):
    """HOST's sandbox-ai takes --workspaces-as-given (hosts.knows_workspaces_as_given), a host whose version is not
    known yet asked first: through RUNNER (Api.runner's form) when given."""
    ask = (lambda name, args, timeout: runner(name, args, timeout=timeout)) if runner else True
    return module("hosts").knows_workspaces_as_given(host, ask=ask)


def launcher_own_options():
    """{option: takes a value} of the launcher's own options (hidden_options.INTERNAL_OPTIONS, the one list): each start
    sets its own (a session's sockets, pod, start id, a resume's --last-config ...), never a page."""
    return module("hidden_options").INTERNAL_OPTIONS


def without_launcher_own(options):
    """OPTIONS (a page's: launcher options, then "--" and the agent's own) without the launcher's own options and
    their values (the app's backend.without_internal): a recorded start's pasted into a form are never sent - an
    older host refused the whole start for one it does not know. The agent's arguments after "--" stay."""
    own, kept, index = launcher_own_options(), [], 0
    while index < len(options):
        word = options[index]
        if word == "--":
            return kept + options[index:]
        name, equals, _ = word.partition("=")
        index += 1
        if name in own:
            if own[name] and not equals and index < len(options) and options[index] != "--":
                index += 1  # (its value)
            continue
        kept.append(word)
    return kept


FIX_ID = re.compile(r"[a-z]{2,12}:[A-Za-z0-9@._:/+=-]{1,200}")  # a fix's id as --fix-plan names it (fixes.py)


def start_args(host, query, runner=None):
    """`sandbox-ai AGENT ...` of a new start as the page's form describes it (QUERY: agent, name, workspace, options -
    a JSON list -, fix - a JSON list of the ids of the fixes the page asked about: --fix-only each)."""
    agent = query.get("agent")
    if agent not in AGENTS:
        raise Refused(400, agent_words())
    args = [agent]
    if query.get("name"):
        args += ["--name", new_start_name(query["name"])]
    options = without_launcher_own(strings(json.loads(query.get("options") or "[]"), "options"))
    if query.get("workspace"):
        workspace = query["workspace"]
        # (a folder of another machine, sshfs://...: that host mounts it with sshfs for the start)
        workspace = remote_source(workspace, "the workspace") or workspace
        if not workspace.startswith(("/", "~")) and not remote_source(workspace, "the workspace") \
                or "\0" in workspace:
            raise Refused(400, "the workspace is an absolute path (or ~/..., or sshfs://[USER@]HOST/PATH)")
        args += ["--workspace", workspace]
    elif not names_workspace(options):
        # Without one the launcher takes the directory it runs in: this service's own, or the SSH login's HOME.
        raise Refused(400, "which workspace? Name the folder the agent works on (its /work), in the field or "
                           "with --workspace in the options")
    if as_given_on(host, runner):
        # The workspace is the one chosen here (or in the options): a project file in the directory the start
        # runs in (the web service's own, the SSH login's HOME) must not take the start over. Passed wherever
        # the host's sandbox-ai knows it (0.1.78, which brought that rule; an older one has neither); a host
        # whose version is not known yet (just added) is asked for it first.
        args.append("--workspaces-as-given")
    # What the start lacked and the page asked about (POST .../fix-plan): exactly those fixes, done by the start in
    # its terminal before it goes on (--fix-only ID); never --fix (everything unasked) from a page.
    fixes = strings(json.loads(query.get("fix") or "[]"), "fix", 32)
    for ident in fixes:
        if not FIX_ID.fullmatch(ident):
            raise Refused(400, "fix is a list of fix ids (KIND:NAME, as the fix plan names them)")
        args += ["--fix-only", ident]
    if any(word in ("--fix", "-fx") or word.startswith(("--fix-only", "-fo", "--fix=")) for word in options[
            :options.index("--") if "--" in options else len(options)]):
        raise Refused(400, "--fix and --fix-only are not options of the form: the page asks what the start lacks and "
                           "names the fixes itself")
    args += options
    older = newer_needed(host, args)  # an option value that host's sandbox-ai does not know (--ask allow)
    if older:
        raise older
    return args


def terminal_command(query, runner=None):
    """argv of a terminal the browser opens (QUERY: the WebSocket URL's parameters): attach to a start, a shell in a
    running one, or a new start of an agent (in its own terminal, detachable as every start)."""
    hosts = module("hosts")
    host = host_name(query.get("host", ""))
    kind = query.get("kind")
    # The page's terminal asks before a program's copy goes onto the clipboard (app.js: terminalCopy): a sandbox's
    # attach and shell on a host pass it on (here, bridge's own environment says it).
    asking = hosts.asking_terminal_env(host=host) if callable(getattr(hosts, "asking_terminal_env", None)) else None

    def in_terminal(args):
        return hosts.argv(host, args, tty=True, env=asking)
    if kind == "attach":
        return host, in_terminal(["attach", start_name(query.get("name"))])
    if kind == "shell":  # a shell of the human in a running start, under the agent's rules (sandbox-ai shell)
        args = ["shell", start_name(query.get("name"))]
        older = newer_needed(host, args)
        if older:
            raise older
        return host, in_terminal(args)
    if kind == "start":
        args = start_args(host, query, runner)
        return host, in_terminal(args)
    if kind == "update":
        # The host's update where sudo may ask for its password (hosts update said it wants one).
        version = query.get("version") or None
        if version is not None and not hosts.VERSION.fullmatch(version):
            raise Refused(400, "version is X.Y.Z", code="bad-version")
        which = query.get("installation") or None
        if which not in (None, "user", "system"):
            raise Refused(400, "installation is user or system")
        if host == hosts.LOCAL and which:  # (this machine: the installation this service runs from)
            raise Refused(400, "this machine updates the installation this service runs from")
        downgrade = query.get("allow_downgrade") == "1"  # (chosen on the page after the host refused an older one)
        try:
            return host, hosts.update_terminal(host, version, **({"installation_": which} if which else {}),
                                               **({"allow_downgrade": True} if downgrade else {}))
        except ValueError as exc:
            raise Refused(400, printable(exc)) from None
    if kind == "uninstall":
        # The host's uninstall where sudo may ask for its password (hosts uninstall said it wants one).
        if host == hosts.LOCAL:
            raise Refused(400, "this machine: sandbox-ai uninstall (in a terminal of its own)")
        if host not in hosts_file():
            raise Refused(404, "no such host", code="no-host", params={"host": host})
        if query.get("confirm") != "1":  # asked in the page first, as the uninstall route asks (host-uninstall)
            raise Refused(400, f"{NEEDS_CONFIRM['host-uninstall']}: confirm=1", confirm="host-uninstall")
        which = query.get("installation") or None
        if which not in (None, "user", "system"):
            raise Refused(400, "installation is user or system")
        flags = {key: query.get(key) == "1" for key in ("purge", "secrets", "mcp_data")}
        try:
            return host, hosts.uninstall_terminal(host, which, flags["purge"], flags["secrets"], flags["mcp_data"])
        except ValueError as exc:
            raise Refused(400, printable(exc)) from None
    if kind == "doctor-fix":  # a doctor check's fix that needs root: sudo asks for its password in this terminal
        return host, doctor_fix_argv(host, query.get("check"), query)
    if kind == "fix-root":  # a start's fix that needs root (a host package, the user's ID ranges): the same, from its plan
        return host, fix_root_argv(host, query.get("id"))
    if kind == "fix":  # what a resume lacks, chosen in the page (its plan's own sandbox-ai commands, one after the other)
        named = query.get("name")  # (the start whose resume's plan it is: its own fixes, B9)
        return host, fix_argv(host, query.get("ids"), start_name(named) if named not in (None, "") else None)
    if kind == "plan-fix":  # a fix of the plan that is sandbox-ai's own command, before a start that takes no --fix-only
        return host, plan_fix_argv(host, query.get("id"), query.get("step"))
    if kind == "mcp-login":
        # A remote MCP server's OAuth login (sandbox-ai mcp login NAME): the browser where this service is; for another
        # host's server the login runs here as well and its tokens go there (--host), as the app and the CLI do it.
        server = query.get("server")
        if not (isinstance(server, str) and MCP_NAME.fullmatch(server)):
            raise Refused(400, "server is an MCP server's name")
        if host != hosts.LOCAL and host not in hosts_file():
            raise Refused(404, "no such host", code="no-host", params={"host": host})
        args = ["mcp", "login", server, *(["--host", host] if host != hosts.LOCAL else [])]
        return hosts.LOCAL, hosts.argv(hosts.LOCAL, args, tty=True)
    if kind == "install":
        # The host's install where sudo may ask for its password (hosts install said it wants one): the local
        # sandbox-ai's hosts install in this terminal, which asks there (ssh -tt ... sudo).
        if host == hosts.LOCAL:
            raise Refused(400, "this machine installs with install.sh itself")
        if host not in hosts_file():
            raise Refused(404, "no such host", code="no-host", params={"host": host})
        if query.get("confirm") != "1":  # asked in the page first, as the install route asks (host-install)
            raise Refused(400, f"{NEEDS_CONFIRM['host-install']}: confirm=1", confirm="host-install")
        sudo = {"1": True, "0": False, None: None, "": None}.get(query.get("sudo"), "bad")
        if sudo == "bad":
            raise Refused(400, "sudo is 1, 0 or not given")
        choice = install_choice({key: query[key] for key in ("mode", "prefix", "source", "version") if query.get(key)}
                                | ({"sudo": sudo} if sudo is not None else {}))
        return host, hosts.argv(hosts.LOCAL, install_argv(host, choice, as_json=False), tty=True)
    args = tool_command(kind, query, runner)
    if args is None:
        raise Refused(400, "kind is attach, start, update, install, uninstall, login, plugins, build, trust-hooks, "
                           "team-start, demo-device, install-items, toolchain-update, outdated-update, outdated-follow, burp-extension, "
                           "ssh-watch, web-user, "
                           "doctor-fix, "
                           "fix-root, "
                           "fix, plan-fix or mcp-login")
    older = newer_needed(host, args)  # an option that host's sandbox-ai does not know: said, not run
    if older:
        raise older
    return host, in_terminal(args)


def terminal_confirmed(query, action, detail):
    """A terminal that NEEDS_CONFIRM ACTION: its query carries confirm=1 (the page asked first, naming the host)."""
    if query.get("confirm") != "1":
        raise Refused(400, f"{detail}: {NEEDS_CONFIRM[action]}: confirm=1", confirm=action)


def team_vpn_profiles(host, runner=None):
    """{name: {"profile", "type", "provider", "ephemeral"}} of `vpn list --json` on HOST (RUNNER: Api.runner's
    form, default hosts.run): what a new team's form offers, and what its --vpn and --member-vpn are checked against.
    An entry whose name is no profile name (agent_sandbox.VPN_PROFILE_NAME: never a leading "-") is left out.
    Refused when the listing fails."""
    runner = runner or (lambda name, args, timeout=120, input=None:
                        module("hosts").run(name, args, input=input, timeout=timeout))
    try:
        status, out, err = runner(host, ["vpn", "list", "--json"], timeout=30)
    except ValueError as exc:  # hosts.run: no such host, or hosts.json cannot be read
        raise Refused(400, printable(exc)[:600]) from None
    try:
        data = json.loads(out) if status == 0 else None
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, list):
        said = printable((err or out or "").strip())[-300:] or f"exit status {status}"
        raise Refused(502, f"the VPN profiles of {host} could not be listed: {said}", code="answer-unreadable",
                      params={"command": "sandbox-ai vpn list", "host": host})
    pattern, found = module("agent_sandbox").VPN_PROFILE_NAME, {}
    for entry in data:
        if not (isinstance(entry, dict) and isinstance(entry.get("profile"), str)
                and re.fullmatch(pattern, entry["profile"])):
            continue
        word = {key: printable(entry[key])[:32] if isinstance(entry.get(key), str) else "?"
                for key in ("type", "provider")}
        found[entry["profile"]] = {"profile": entry["profile"], **word, "ephemeral": entry.get("ephemeral") is True}
    return found


def team_vpn_args(host, agents, query, runner=None):
    """The VPN options of a team start from QUERY: vpn (the profile in front of every member), member_vpn (a JSON
    object {agent: profile}: another one for a member of AGENTS) and shared_openvpn (1: one OpenVPN profile in
    several members, confirmed). Each profile is one of HOST's (team_vpn_profiles, asked only when one is named);
    whether one may run in several members is team start's to say (vpn.sharing), with its own reason."""
    def profile_name(value):
        if not (isinstance(value, str) and re.fullmatch(module("agent_sandbox").VPN_PROFILE_NAME, value)):
            raise Refused(400, "a VPN profile name is 1-32 letters, digits, '_' or '-', starting with a letter or "
                               "digit")
        return value

    vpn = query.get("vpn") or None
    try:
        own = json.loads(query.get("member_vpn") or "{}")
    except (ValueError, RecursionError):
        own = None
    if not isinstance(own, dict) or not all(isinstance(value, str) for value in own.values()):
        raise Refused(400, "member_vpn is a JSON object {agent: profile}")
    for agent in own:
        if agent not in agents:
            raise Refused(400, f"member_vpn: {printable(agent)[:40]} is no member of this team ({', '.join(agents)})")
    own = {agent: profile_name(profile) for agent, profile in own.items() if profile}
    shared = {"1": True, "0": False, None: False, "": False}.get(query.get("shared_openvpn"), "bad")
    if shared == "bad":
        raise Refused(400, "shared_openvpn is 1 or 0")
    named = [profile_name(vpn)] if vpn is not None else []
    named += own.values()
    if named:
        known = team_vpn_profiles(host, runner)
        missing = next((profile for profile in named if profile not in known), None)
        if missing:
            raise Refused(400, f"no VPN profile {missing} on {host}", code="no-vpn-profile",
                          params={"host": host, "profile": missing})
    return [*([f"--vpn={vpn}"] if vpn else []), *[f"--member-vpn={agent}={profile}" for agent, profile in own.items()],
            *(["--allow-shared-openvpn"] if shared else [])]


TEAM_MEMBER_KEYS = {"model": "--member-model", "llm": "--member-llm", "mode": "--member-mode"}


def team_member_args(agents, query):
    """Each member's role and its own model, LLM server and mode from QUERY: roles (a JSON object {agent: text}) and
    member_options (a JSON object {agent: {model, llm, mode}}), for members of AGENTS: --role=AGENT=TEXT,
    --member-model=AGENT=MODEL ... Their values are team start's to check (team.check_roles, check_member_options);
    here only their shape and that they are strings of one line."""
    def json_object(key):
        try:
            value = json.loads(query.get(key) or "{}")
        except (ValueError, RecursionError):
            value = None
        if not isinstance(value, dict):
            raise Refused(400, f"{key} is a JSON object {{agent: ...}}")
        for agent in value:
            if agent not in agents:
                raise Refused(400, f"{key}: {printable(agent)[:40]} is no member of this team ({', '.join(agents)})")
        return value

    def line(value, what):
        if not isinstance(value, str) or not value.isprintable() or len(value) > 1000:
            raise Refused(400, f"{what} is one line of text (at most 1000 characters)")
        return value.strip()

    args = [f"--role={agent}={line(text, 'a role')}" for agent, text in json_object("roles").items()
            if line(text, "a role")]
    for agent, own in json_object("member_options").items():
        if not isinstance(own, dict) or set(own) - set(TEAM_MEMBER_KEYS):
            raise Refused(400, "member_options: {agent: {model, llm, mode}}")
        args += [f"{TEAM_MEMBER_KEYS[key]}={agent}={line(value, key)}" for key, value in own.items()
                 if line(value, key)]
    return args


def doctor_fix_argv(host, check, query=None):
    """The terminal of the fix of the doctor's check CHECK on HOST: the commands that host's own doctor gave for it in
    its last list this service got (DOCTOR_SEEN) - never what the browser sends. What needs root (a host package, the
    user's ID ranges, its systemd session), Podman or Homebrew: one after the other, where sudo asks; commands of
    sandbox-ai's own (a hint's `sandbox-ai packages update`): as that host's sandbox-ai (own_argv); the Git identity:
    its two `git config --global` commands with the name and address typed in the page (QUERY's name, email); a
    checkout: its own install.sh (audit r3, W6)."""
    seen = DOCTOR_SEEN.get(host)
    if not isinstance(check, str) or seen is None or time.monotonic() - seen[0] > DOCTOR_SEEN_FOR:
        raise Refused(409, "check the doctor of this host again first", code="doctor-again")
    fix = next((r["fix"] for r in seen[1] if isinstance(r, dict) and r.get("check") == check
                and isinstance(r.get("fix"), dict)), {})
    commands = fix.get("commands")
    if fix.get("kind") == "git-identity":
        return shell_argv(host, identity_commands(commands, query or {}))
    if fix.get("kind") == "install":
        return shell_argv(host, checkout_commands(commands))
    if plan_fix_steps({"commands": commands}):
        return own_argv(host, commands)
    return root_argv(host, commands)


GIT_IDENTITY_COMMANDS = [["git", "config", "--global", "user.name"], ["git", "config", "--global", "user.email"]]
IDENTITY_VALUE = re.compile(r"[^\x00-\x1f\x7f-]\S*(?: \S+)*")  # (one line, no option's first character)


def identity_commands(commands, query):
    """The doctor's two Git identity commands (exactly doctor.py's: never another program's) with QUERY's name and
    email as their one value each; Refused for another fix or a value that is not one printable line."""
    if commands != GIT_IDENTITY_COMMANDS:
        raise Refused(400, "this check has no fix to run here", code="doctor-no-fix")
    values = [query.get("name"), query.get("email")]
    if not all(isinstance(value, str) and 0 < len(value) <= 200 and value.isprintable()
               and IDENTITY_VALUE.fullmatch(value) for value in values):
        raise Refused(400, "name and email: one line each, up to 200 characters")
    return [[*command, value] for command, value in zip(commands, values)]


def checkout_commands(commands):
    """The doctor's fix of a checkout - `sh ROOT/install.sh --from ROOT`, ROOT an absolute path - and nothing else."""
    ok = isinstance(commands, list) and len(commands) == 1 and isinstance(commands[0], list) and len(commands[0]) == 4 \
        and all(isinstance(word, str) and word.isprintable() for word in commands[0])
    if ok:
        shell, script, option, root = commands[0]
        ok = shell == "sh" and option == "--from" and root.startswith("/") and "/../" not in root + "/" \
            and script == root.rstrip("/") + "/install.sh"
    if not ok:
        raise Refused(400, "this check has no fix to run here", code="doctor-no-fix")
    return commands


def shell_argv(host, commands):
    """COMMANDS (word lists this service checked itself), one after the other, as a terminal's argv on HOST: sh -c
    here, its ssh there (in sh whatever the login shell is)."""
    line = " && ".join(shlex.join(c) for c in commands)
    hosts = module("hosts")
    if host == hosts.LOCAL:
        return ["sh", "-c", line]
    entry = hosts.load().get(host)
    if entry is None:
        raise Refused(404, f"no host {printable(host)}", code="no-host", params={"host": host})
    return [*hosts.ssh_base(entry, tty=True), hosts.neutral_command(line)]


def own_argv(host, commands):
    """COMMANDS (each `sandbox-ai ...`) run as HOST's sandbox-ai in one terminal, one after the other; the first that
    fails ends it."""
    hosts = module("hosts")
    if host == hosts.LOCAL:
        return ["sh", "-c", " && ".join(shlex.join(hosts.argv(host, c[1:])) for c in commands)]
    entry = hosts.load().get(host)
    if entry is None:
        raise Refused(404, f"no host {printable(host)}", code="no-host", params={"host": host})
    # (each is that host's own sandbox-ai, found as every command of the page's is; several: one after the other in a
    # POSIX sh, whatever the login shell there is)
    lines = [hosts.remote_command(entry, c[1:]) for c in commands]
    return [*hosts.ssh_base(entry, tty=True), lines[0] if len(lines) == 1 else hosts.neutral_command(" && ".join(lines))]


def fix_root_argv(host, ident):
    """The terminal of a start's fix IDENT on HOST that needs root: the commands of that fix in the last fix plan this
    service got of that host (FIXES_SEEN) or in what a refused command of that host named as its fix (SAID_FIXES:
    seen_fix), never what the browser sends."""
    return root_argv(host, seen_fix(host, ident))


def fix_argv(host, ids, start=None):
    """The terminal that does the fixes IDS (ids, comma-separated) of the last fix plan this service got of HOST
    (FIXES_SEEN - never what the browser sends): each fix's own `sandbox-ai COMMAND ...` (own_fix_commands), run as
    that host's sandbox-ai, one after the other; the first that fails ends it. What asks (a license, a login) asks
    in this terminal. START: the start whose resume's plan it was (that plan's, kept for it), else the host's last."""
    seen = FIXES_SEEN.get((host, start)) if start is not None else FIXES_SEEN.get(host)
    wanted = [ident for ident in ids.split(",") if ident] if isinstance(ids, str) else []
    if not wanted or len(wanted) > 32 or not all(FIX_ID.fullmatch(ident) for ident in wanted):
        raise Refused(400, "ids: fix ids of the plan (KIND:NAME), comma-separated")
    if seen is None or time.monotonic() - seen[0] > DOCTOR_SEEN_FOR:
        raise Refused(409, "check what the start lacks again first", code="doctor-again")
    commands = []
    for ident in dict.fromkeys(wanted):
        if not own_fix_commands(seen[1].get(ident)):
            raise Refused(400, "this fix is not one to run here", code="doctor-no-fix")
        commands += seen[1][ident]
    return own_argv(host, commands)


def plan_fix_steps(item):
    """How many commands of sandbox-ai's own the fix ITEM of a plan has that a terminal of the page can run on that
    host (plan_fix_argv): 0 when it has none, another kind of command, or is this machine's to do ("here")."""
    commands = item.get("commands") if isinstance(item, dict) else None
    if not isinstance(commands, list) or not commands or item.get("here") or len(commands) > 8:
        return 0
    own = all(isinstance(c, list) and len(c) > 1 and c[0] == "sandbox-ai"
              and all(isinstance(w, str) and w and w.isprintable() for w in c) for c in commands)
    return len(commands) if own else 0


def plan_fix_argv(host, ident, step):
    """The terminal of step STEP of the fix IDENT of HOST's last fix plan (FIXES_SEEN, never what the browser sends):
    one command of sandbox-ai's own (sandbox-ai build codex, sandbox-ai mcp add ...), run on that host as its tools
    are - what a start with --fix-only would do itself, for a start that takes none (a team's)."""
    commands = seen_fix(host, ident)
    seen = FIXES_SEEN.get(host) or ()
    here = seen[2] if len(seen) > 2 else ()
    try:
        number = int(step or 0)
    except ValueError:
        number = -1
    if ident in here or not plan_fix_steps({"commands": commands}) or not 0 <= number < len(commands):
        raise Refused(400, "this fix has no command to run here", code="doctor-no-fix")
    hosts = module("hosts")
    try:
        return hosts.argv(host, commands[number][1:], tty=True)
    except ValueError as exc:
        raise Refused(400, printable(exc)) from None


def root_argv(host, commands):
    """COMMANDS (root, Podman or Homebrew commands, one after the other) as a terminal's argv on HOST: sh -c here, its
    ssh there; Refused (doctor-no-fix) for anything else."""
    if not commands or not isinstance(commands, list) or not all(
            isinstance(c, list) and c and c[0] in DOCTOR_FIX_WORDS
            and all(isinstance(w, str) and w and w.isprintable() for w in c) for c in commands):
        raise Refused(400, "this check has no fix to run here", code="doctor-no-fix")
    line = " && ".join(shlex.join(c) for c in commands)
    hosts = module("hosts")
    if host == hosts.LOCAL:
        return ["sh", "-c", line]
    entry = hosts.load().get(host)
    if entry is None:
        raise Refused(404, f"no host {printable(host)}", code="no-host", params={"host": host})
    # (there in sh whatever the login shell is, the usual tool folders after the host's own - hosts.PATH_HEAD, the
    # one place for the CLI, the app and this: ssh's PATH on a Mac has no /opt/homebrew/bin, "podman: command not
    # found")
    return [*hosts.ssh_base(entry, tty=True), hosts.neutral_command(line)]


def tool_command(kind, query, runner=None):
    """The sandbox-ai arguments of the interactive tools a terminal runs (None: no such kind): an agent's login (or
    its logout, asked first), the plugin store, an image build, a kit's hooks trusted (asked first; the command
    shows them and asks again) or revoked, the demo device. Every value is checked; nothing starts with "-"."""
    if kind == "login":
        agent = query.get("agent")
        if agent not in LOGIN_AGENTS:
            raise Refused(400, agent_words(LOGIN_AGENTS))
        logout = {"1": True, "0": False, None: False, "": False}.get(query.get("logout"), "bad")
        if logout == "bad":
            raise Refused(400, "logout is 1 or 0")
        if logout:
            terminal_confirmed(query, "login-logout", agent)
        make = {"1": True, "0": False, None: False, "": False}.get(query.get("make_setup_token"), "bad")
        if make == "bad" or (make and (agent != "claude" or logout)):
            raise Refused(400, "make_setup_token is 1 or 0, for claude's login only")
        if make:  # (claude setup-token run in a sandbox, the token it prints kept - dead-end round R17)
            return ["login", "claude", "--setup-token", "--make"]
        return ["login", *(["--logout"] if logout else []), agent]
    if kind == "wizard":
        # the project wizard, interactive in its terminal (review 5 W6): a new project file (it asks for the folder),
        # or that of PATH changed; it shows what it writes and trusts and asks there
        path = query.get("path") or ""
        return ["wizard", "edit", clean_path(path, "path")] if path else ["wizard", "new"]
    if kind == "plugins":
        agent = query.get("agent") or "claude"
        if agent not in PLUGIN_AGENTS:
            raise Refused(400, agent_words(PLUGIN_AGENTS))
        update = {"1": True, "0": False, None: False, "": False}.get(query.get("update"), "bad")
        if update == "bad":
            raise Refused(400, "update is 1 or 0")
        kits = [k for k in (query.get("kits") or "").split(",") if k]
        if len(kits) > 8 or not all(KIT_NAME.fullmatch(k) for k in kits):
            raise Refused(400, "kits: names of built-in kits, comma-separated")
        only = {"1": True, "0": False, None: False, "": False}.get(query.get("marketplaces_only"), "bad")
        if only == "bad":
            raise Refused(400, "marketplaces_only is 1 or 0")
        return ["plugins", *(["--update"] if update else []), *(["--marketplaces-only"] if only else []),
                *[f"--kit={k}" for k in kits], agent]
    if kind == "build":
        target = query.get("target")
        if not (isinstance(target, str) and BUILD_TARGET.fullmatch(target)):
            raise Refused(400, "target is codex, claude, opencode, opencode2, hermes, dsh, qwen, goose, openhands, nanobot, letta, pi, omp, all, team, cairn, artex, vpn, tor, browser "
                                "or a "
                                "variant's name")
        only = {"1": True, "0": False, None: False, "": False}.get(query.get("extension_only"), "bad")
        if only == "bad" or only and target in ("team", "vpn", "tor"):
            raise Refused(400, "extension_only is 1 or 0, and not for team, vpn or tor")
        # --pin VERSION (one agent's own version), --uv TAG, --node IMAGE (the base images): as build checks them
        pin, uv, node = (query.get(key) or "" for key in ("pin", "uv", "node"))
        if pin and not (re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", pin) and target in AGENTS):
            raise Refused(400, f"pin is X.Y.Z, for one agent's image ({', '.join(AGENTS)})")
        if uv and not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z._-]{0,127}", uv) or \
                node and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./:@_-]{0,255}", node):
            raise Refused(400, "uv is an image tag, node an image name (with a tag or an @sha256 digest)")
        if (uv or node) and target in ("vpn", "tor"):
            raise Refused(400, "uv and node are for the agents' images, not vpn or tor")
        more = [*(["--pin", pin] if pin else []), *(["--uv", uv] if uv else []), *(["--node", node] if node else [])]
        return ["build", *more, *(["--extension-only"] if only else []), *(["--variant"] if "@" in target else []),
                target]
    if kind == "trust-hooks":
        kit = query.get("kit")
        if not (isinstance(kit, str) and KIT_NAME.fullmatch(kit)):
            raise Refused(400, "kit is a kit's name (or default)")
        revoke = {"1": True, "0": False, None: False, "": False}.get(query.get("revoke"), "bad")
        agents = [a for a in (query.get("agents") or "").split(",") if a]
        if revoke == "bad" or not all(a in AGENTS for a in agents):
            raise Refused(400, "revoke is 1 or 0; agents: claude, codex, opencode (comma-separated)")
        if not revoke:
            terminal_confirmed(query, "kit-hooks-trust", kit)
        return ["kits", "trust-hooks", *[f"--agent={a}" for a in dict.fromkeys(agents)],
                *(["--revoke"] if revoke else []), "--", kit]
    if kind == "team-start":
        # sandbox-ai team start --agents=A,B[,...] --workspace=DIR [--vpn=PROFILE] [--member-vpn=AGENT=PROFILE]...
        # [--allow-shared-openvpn] NAME -- OPTIONS: the first agent leads; the options (as a start's: strings, never
        # a shell line) hold for every member
        name = query.get("team")
        if not (isinstance(name, str) and TEAM_NAME.fullmatch(name)):
            raise Refused(400, "a team's name is 1-20 of a-z, 0-9, '_' and '-', starting with a letter or digit",
                          code="bad-name", params={"what": "team"})
        agents, members = (query.get("agents") or "").split(","), team_agents()
        if len(agents) < 2 or len(set(agents)) != len(agents) or not set(agents) <= set(members):
            raise Refused(400, f"agents: two or more of {', '.join(members)}, comma-separated; the first leads")
        workspace = query.get("workspace") or ""
        if not workspace.startswith(("/", "~")) or "\0" in workspace:  # never the service's own directory (team's ".")
            raise Refused(400, "the shared workspace is an absolute path (or ~/...)")
        try:
            options = without_launcher_own(strings(json.loads(query.get("options") or "[]"), "options"))
        except (ValueError, RecursionError):
            raise Refused(400, "options is a JSON list of strings") from None
        hosts = module("hosts")
        host = host_name(query.get("host") or hosts.LOCAL)
        vpns = team_vpn_args(host, agents, query, runner)
        vpns += team_member_args(agents, query)
        # Every member's /work is the team's workspace (team.py passes --workspaces-as-given itself from 0.1.78 on;
        # a remote host of that version whose team.py is older gets it here).
        given = ["--workspaces-as-given"] if host != hosts.LOCAL and as_given_on(host, runner) else []
        # NAME after the options: 0.1.76 and 0.1.77 took everything after NAME as NAME's own (their team start
        # refused "--agents" then); this order works on every version, as the app's does.
        return ["team", "start", f"--agents={','.join(agents)}", f"--workspace={workspace}", *vpns, name,
                "--", *given, *options]
    if kind == "demo-device":
        port = query.get("port")
        if port not in (None, ""):
            port = whole(port, "port", 1024, 65535)
        return ["demo-device", "start", *([f"--port={port}"] if port not in (None, "") else [])]
    if kind == "toolchain-update":
        # sandbox-ai toolchain update NAME[@LINE]: the newest version of that line (its catalog's signature checked
        # there), asked in this terminal (a licence too)
        line = query.get("line")
        if not (isinstance(line, str) and TOOLCHAIN_LINE.fullmatch(line)):
            raise Refused(400, "line is NAME or NAME@LINE (jdk@17, python@3.12)")
        return ["toolchain", "update", line, *(["--unsigned"] if query.get("unsigned") == "1" else [])]
    if kind == "outdated-update":
        # sandbox-ai outdated --update --yes: everything the Outdated list names taken in this terminal - MCP servers,
        # toolchains, and each image built again, where the builds' progress is seen (the page asked first)
        # only=KINDS (mcp, toolchain, image): those kinds alone - the Images page's Rebuild outdated (only=image)
        only = query.get("only") or ""
        if only and not set(only.split(",")) <= {"mcp", "toolchain", "image"}:
            raise Refused(400, "only is a comma-separated list of mcp, toolchain, image")
        # (--background: a process of its own there, only followed in this terminal - the page's terminal closed
        # ends the following, never the update; a host before it: as before - live bug 2026-12-29)
        return ["outdated", "--update", "--yes", *([f"--only={only}"] if only else []),
                *(["--background"] if follows_updates(query.get("host") or module("hosts").LOCAL) else [])]
    if kind == "outdated-follow":
        # sandbox-ai outdated --follow: the update of what runs there that goes on now (one started in a terminal
        # closed since, the app's, another page's), followed in this terminal to its end
        return ["outdated", "--follow"]
    if kind == "update-rollback":
        # sandbox-ai update --rollback: that host's version before, in this terminal (sudo asks there for a system
        # installation); running=1: also while sandboxes, sessions or MCP servers run (the page asked) - R11
        if query.get("running") not in (None, "", "1"):
            raise Refused(400, "running is 1 or absent")
        return ["update", "--rollback", *(["--while-running"] if query.get("running") == "1" else [])]
    if kind == "burp-extension":
        # sandbox-ai mcp burp extension --as NAME: the jar for your Burp written again from the server's image now (the
        # Outdated list's Burp row: it was a command to copy - dead-end round 2, W16)
        name = query.get("name")
        if not (isinstance(name, str) and MCP_NAME.fullmatch(name)):
            raise Refused(400, "name is an MCP server's name")
        return ["mcp", "burp", "extension", "--as", name]
    if kind == "ssh-watch":
        # sandbox-ai ssh-keys watch [--type] RUN SESSION: an SSH session of a running sandbox live in this terminal,
        # from its start; with type=1 what is typed goes into it (recorded as yours; Ctrl-] ends it) - the app's Watch
        # and Watch and type (weekly review 2026-12-27 R3-A, B13: the page had only Type… and End…)
        run, session = query.get("run"), query.get("session")
        typing = {"1": True, "0": False, None: False, "": False}.get(query.get("type"), "bad")
        if not (isinstance(run, str) and SSH_RUN.fullmatch(run)) or not (
                isinstance(session, str) and SSH_SESSION.fullmatch(session)) or typing == "bad":
            raise Refused(400, "run: a run's name; session: s0001 ...; type: 1 or 0")
        return ["ssh-keys", "watch", *(["--type"] if typing else []), run, session]
    if kind == "web-user":
        # sandbox-ai web user add|reset NAME: a login of that host's web interface, its password and TOTP app typed in
        # this terminal, never through the page (the Hosts page's Web logins; dead-end R09)
        action, name = query.get("action"), query.get("name")
        if action not in ("add", "reset") or not (isinstance(name, str) and USER_NAME.fullmatch(name)):
            raise Refused(400, "action: add or reset; name: a login's name (lower-case letters, digits, '_', '.', '-')")
        return ["web", "user", action, name]
    if kind == "install-items":
        # sandbox-ai install ITEM...: each item's own command (build, mcp add, toolchain add) in this terminal, its
        # questions asked there (a pending MCP server's build); signed entries only (install.py)
        items = [i for i in (query.get("items") or "").split(",") if i]
        if not items or len(items) > INSTALL_ITEMS_LIMIT or not all(INSTALL_ITEM.fullmatch(i) for i in items):
            raise Refused(400, f"items: 1 to {INSTALL_ITEMS_LIMIT} of KIND:NAME (image:claude, mcp:duckduckgo, "
                               "toolchain:go, preset:python), comma-separated")
        return ["install", *dict.fromkeys(items)]
    return None


# --- WebSocket (RFC 6455) ---------------------------------------------------------------------------------

def unmask(data, mask):
    key = (mask * (len(data) // 4 + 1))[:len(data)]
    return (int.from_bytes(data, "big") ^ int.from_bytes(key, "big")).to_bytes(len(data), "big")


class WebSocket:
    """A server end over a connected (TLS) socket: frames from the browser must be masked; fragmented
    messages are put together; ping is answered; a message larger than FRAME_LIMIT closes with 1009."""

    def __init__(self, stream, hang_up=None):
        self.stream, self.send_lock, self.closed = stream, threading.Lock(), False
        self.hang_up = hang_up  # ends the connection when the browser does not answer a close

    def read_exact(self, count):
        data = b""
        while len(data) < count:
            chunk = self.stream.read(count - len(data))
            if not chunk:
                raise ConnectionError("closed")
            data += chunk
        return data

    def receive(self):
        """(opcode, payload) of the next message (1 text, 2 binary, 8 close)."""
        message, kind = b"", None
        while True:
            first, second = self.read_exact(2)
            fin, opcode, masked, length = first & 0x80, first & 0x0F, second & 0x80, second & 0x7F
            if first & 0x70 or not masked:
                self.close(1002)
                raise ConnectionError("protocol error")
            if length == 126:
                (length,) = struct.unpack(">H", self.read_exact(2))
            elif length == 127:
                (length,) = struct.unpack(">Q", self.read_exact(8))
            if length > FRAME_LIMIT or len(message) + length > FRAME_LIMIT:
                self.close(1009, f"a message larger than {FRAME_LIMIT >> 20} MiB")
                raise ConnectionError("message too big")
            mask = self.read_exact(4)
            payload = unmask(self.read_exact(length), mask) if length else b""
            if opcode >= 8:  # control frames: never fragmented, at most 125 bytes
                if not fin or length > 125:
                    self.close(1002)
                    raise ConnectionError("protocol error")
                if opcode == 9:
                    self.send(payload, 10)
                    continue
                if opcode == 10:
                    continue
                if opcode == 8:
                    self.close(1000)
                    return 8, payload
                self.close(1002)
                raise ConnectionError("protocol error")
            if opcode == 0 and kind is None or opcode in (1, 2) and kind is not None or opcode > 2:
                self.close(1002)
                raise ConnectionError("protocol error")
            kind = kind or opcode
            message += payload
            if fin:
                return kind, message

    def send(self, payload, opcode=2):
        """One frame; nothing after the close frame (opcode 8, sent once) or a failed write. Checked under the send
        lock: checked before it, another thread's frame could follow the close frame, or a second close frame."""
        header = bytes([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header += bytes([length])
        elif length < 1 << 16:
            header += bytes([126]) + struct.pack(">H", length)
        else:
            header += bytes([127]) + struct.pack(">Q", length)
        with self.send_lock:
            if self.closed:
                return
            if opcode == 8:
                self.closed = True
            try:
                self.stream.write(header + payload)
                self.stream.flush()
            except (OSError, ValueError):
                self.closed = True

    def close(self, code=1000, reason=""):
        """A close frame with CODE and REASON, which the page shows (UTF-8, cut to the 123 bytes a frame has); only
        the first one is sent."""
        text = reason.encode()[:123].decode(errors="ignore").encode()
        self.send(struct.pack(">H", code) + text, 8)


# What a refused terminal says in its close frame (123 bytes): "refused:CODE:HOST:VALUE" for a refusal with a code -
# the page says it in its own words and offers its fix, then opens the same terminal again (a host too old: its
# version; too many terminals: how many; a VPN profile, an image: its name) - else "refused: TEXT".
REFUSAL_VALUE = {"host-too-old": "version", "too-many-terminals": "count", "no-vpn-profile": "profile",
                 "image-missing": "target", "secrets-missing": "names"}


def refusal_reason(exc):
    code = getattr(exc, "code", None)
    if not code:
        return f"refused: {exc}"
    params = getattr(exc, "params", None) or {}
    return f"refused:{code}:{params.get('host', '')}:{params.get(REFUSAL_VALUE.get(code, ''), '')}"


def terminal_size(query):
    """(cols, rows) of a terminal's WebSocket URL parameters: 1-1000 each, else 100 and 30."""
    def one(key, default):
        value = query.get(key) or ""
        return min(1000, max(1, int(value))) if re.fullmatch(r"[0-9]{1,6}", value) else default
    return one("cols", 100), one("rows", 30)


def bridge(ws, argv, cols=100, rows=30, alive=None, every=2.0, clock=time.monotonic, used=None):
    """ARGV in a terminal of its own, its output to WS (binary frames), WS's binary frames to its input, and
    {"resize": [cols, rows]} as text frames; ends when either side does. The command's process group gets SIGHUP
    at the end: an attach then simply detaches, the start runs on. USED() is called when the user types (at most
    once a second): typing is use of the session, the output is not."""
    pid, master = pty.fork()
    if pid == 0:  # the child: the command, in the new terminal
        try:
            # (the page asks before a program's copy goes onto the clipboard: this machine's attach passes it on;
            # a choice of the service's environment stays - terminal_command)
            os.environ.setdefault("SANDBOX_AI_TERMINAL_FILTER", "clipboard")
            os.execvp(argv[0], argv)
        finally:
            os._exit(127)
    # From here on the child is always ended and reaped. MASTER is closed by the last of the two threads that use
    # it: closed earlier, its number could be another connection's by the time the other thread reads or writes.
    users, users_lock, ending, reader = [2], threading.Lock(), threading.Event(), None

    def let_go():
        with users_lock:
            users[0] -= 1
            last = users[0] == 0
        if last:
            with contextlib.suppress(OSError):
                os.close(master)

    checked, pinged, typed = [clock()], [clock()], [None]

    def gone():
        """True once ALIVE says the session ended (logout, its idle or 12-hour limit, its user removed or reset):
        an open terminal ends with it. Asked every EVERY seconds, not at each key."""
        if alive is None or clock() - checked[0] < every:
            return False
        checked[0] = clock()
        return not alive()

    def write(data):
        """DATA to the command's input, False when that cannot be: it ended, or it takes nothing for WS_DEADLINE
        seconds (a blocking write would hold this thread, and so the terminal, for as long as it reads nothing)."""
        view, since = memoryview(data), clock()
        while view:
            if ws.closed:
                return False
            try:
                view = view[os.write(master, view):]
                since = clock()
            except BlockingIOError:
                if clock() - since > WS_DEADLINE:
                    return False
                ready_fds((), [master], 0.5)
            except OSError:
                return False
        return True

    def output():
        try:
            while True:
                try:
                    ready = ready_fds([master], (), 0.5)[0]
                    if ws.closed or ending.is_set():
                        break
                    if gone():
                        ws.close(1008, SESSION_ENDED)
                        break
                    if clock() - pinged[0] >= WS_PING:  # a browser that is still there answers (the read deadline)
                        pinged[0] = clock()
                        ws.send(b"", 9)
                    if not ready:
                        continue
                    try:
                        data = os.read(master, 65536)
                    except BlockingIOError:
                        continue
                except (OSError, ValueError):
                    break
                if not data:
                    break
                ws.send(data, 2)
            ws.close(1000)
            if ws.hang_up:  # the browser answers the close at once; if not, the connection ends anyway
                threading.Timer(3, ws.hang_up).start()
        finally:
            let_go()

    try:
        os.set_blocking(master, False)
        set_size(master, min(1000, max(1, int(cols))), min(1000, max(1, int(rows))))
        reader = threading.Thread(target=output, daemon=True)
        reader.start()
        while not ws.closed:
            try:
                kind, payload = ws.receive()
            except (ConnectionError, OSError):
                break
            if kind == 8:
                break
            if gone():
                ws.close(1008, SESSION_ENDED)
                break
            if kind == 2:
                if not write(payload):
                    break
                if used is not None and payload and (typed[0] is None or clock() - typed[0] >= 1):
                    typed[0] = clock()
                    used()
            elif kind == 1:
                with contextlib.suppress(ValueError, TypeError, KeyError, OverflowError, RecursionError):
                    message = json.loads(payload)
                    cols, rows = (int(v) for v in message["resize"])
                    if 1 <= cols <= 1000 and 1 <= rows <= 1000:
                        set_size(master, cols, rows)
    finally:
        ending.set()
        kill_noted(pid, signal.SIGHUP, "the web interface", "its terminal was closed")
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(pid, signal.SIGHUP)
        if reader is None:
            let_go()  # the output thread's share: it never started
        else:
            reader.join(5)
        let_go()
        with contextlib.suppress(ChildProcessError):
            for _ in range(50):
                if os.waitpid(pid, os.WNOHANG)[0]:
                    break
                time.sleep(0.1)
            else:
                kill_noted(pid, signal.SIGKILL, "the web interface", "its terminal's processes did not end within 5 s "
                           "of SIGHUP")
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(pid, signal.SIGKILL)
                os.waitpid(pid, 0)


def kill_noted(pid, sig, who, why):
    """The kill of a terminal's process group PID, kept in kills.jsonl (lifesigns.record_kill: `sandbox-ai why` says
    it of a supervisor that ran in that terminal); never in its way."""
    with contextlib.suppress(Exception):  # noqa: BLE001
        module("lifesigns").record_kill(pid, sig, who, why, group=True)


def set_size(fd, cols, rows):
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))


# --- the HTTP service -------------------------------------------------------------------------------------

# --- files through the service (audit r3 W4, R11): an upload is streamed into a private file here, a download ---------
# straight from the command that writes it - neither is ever a request's JSON body (BODY_LIMIT, 1 MiB).
UPLOAD_LIMIT = 16 << 30     # the largest file an upload takes (said up front: GET /api/uploads)
BUNDLE_UPLOAD_LIMIT = 64 << 20  # the largest board bundle (JSON) taken from an upload: board-import's "upload"
UPLOAD_RESERVE = 256 << 20  # what stays free on the service's disk beyond an upload
UPLOAD_KEPT = 1800          # seconds an uploaded file waits for what it was sent for (its import, its place)
UPLOAD_IDLE = 60            # seconds an upload or a download may stand still
UPLOAD_CHUNK = 1 << 20
DOWNLOAD_SECONDS = 4 * 3600  # the longest a download's command may run
UPLOAD_ID = re.compile(r"[A-Za-z0-9_-]{20,64}")
UPLOADS, UPLOADS_LOCK = {}, threading.Lock()  # {id: {"path", "when", "user", "bytes"}}
STREAM_UPLOAD = re.compile(r"/api/uploads")
STREAM_ARCHIVE = re.compile(r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/session-archive")
STREAM_FILE = re.compile(r"/api/hosts/(?P<host>[^/]+)/folder-file")
STREAM_SERVICE = re.compile(r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/service-file")  # (a capture)
STREAM_TAKE = re.compile(r"/api/downloads/(?P<id>[^/]+)")
DOWNLOADS, DOWNLOADS_LOCK = {}, threading.Lock()  # {id: a started download (start_download)}
DOWNLOAD_WAIT = 60  # seconds a prepared download waits for the browser to fetch it


def upload_dir():
    """The service's folder for uploads on their way (0700, below its state folder)."""
    path = state_dir() / "uploads"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)
    return path


def upload_room():
    """The bytes an upload may have now: UPLOAD_LIMIT, or what the service's disk has free beyond UPLOAD_RESERVE."""
    info = os.statvfs(upload_dir())
    return max(0, min(UPLOAD_LIMIT, info.f_bavail * info.f_frsize - UPLOAD_RESERVE))


def sweep_uploads(everything=False, now=None):
    """Remove the uploads nobody used within UPLOAD_KEPT seconds - EVERYTHING: all of them, and every file of the
    folder (the service's start and end: nothing of an earlier run stays)."""
    now = time.monotonic() if now is None else now
    with UPLOADS_LOCK:
        gone = [ident for ident, entry in UPLOADS.items() if everything or now - entry["when"] > UPLOAD_KEPT]
        paths = [UPLOADS.pop(ident)["path"] for ident in gone]
    if everything:
        with contextlib.suppress(OSError):
            paths += [entry.path for entry in os.scandir(upload_dir()) if entry.is_file(follow_symlinks=False)]
    paths = sorted(set(paths))
    for path in paths:
        with contextlib.suppress(OSError):
            os.unlink(path)
    return len(paths)


PARTIALS = {}  # {reading thread: the .part file it writes now} (receive_upload; drop_partial)


def drop_partial(reader):
    """The half file the thread READER is writing (receive_upload) is removed now: its read is being cut off (the
    Reaper, before it shuts the connection down), or ended early. Nothing to do when it writes none."""
    path = PARTIALS.pop(reader, None)
    if path:
        with contextlib.suppress(OSError):
            os.unlink(path)


def receive_upload(read, size, user):
    """SIZE bytes from READ(n) into a new private file (0600) of the uploads folder: (its id, its size). Refused -
    before a byte is read - when it is larger than an upload may be (upload-too-large) or than the disk has room for
    (no-space); what arrived of one that ended early is removed."""
    sweep_uploads()
    if size > UPLOAD_LIMIT:
        raise Refused(413, f"an upload is at most {UPLOAD_LIMIT} bytes", code="upload-too-large",
                      params={"limit": UPLOAD_LIMIT, "size": size})
    room = upload_room()
    if size > room:
        raise Refused(507, f"the service's disk has room for {room} bytes, the file has {size}", code="no-space",
                      params={"free": room, "size": size})
    ident = secrets.token_urlsafe(24)
    path = upload_dir() / f"{ident}.part"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    got, reader = 0, threading.get_ident()
    PARTIALS[reader] = str(path)
    try:
        with os.fdopen(fd, "wb") as stream:
            while got < size:
                chunk = read(min(UPLOAD_CHUNK, size - got))
                if not chunk:
                    raise Refused(400, "the upload ended before all of it arrived: nothing was kept")
                stream.write(chunk)
                got += len(chunk)
    except BaseException:
        PARTIALS.pop(reader, None)
        with contextlib.suppress(OSError):
            os.unlink(path)
        raise
    if PARTIALS.pop(reader, None) is None:  # (cut off at its deadline as the last piece came: removed already)
        raise Refused(400, "the upload ended before all of it arrived: nothing was kept")
    with UPLOADS_LOCK:
        UPLOADS[ident] = {"path": str(path), "when": time.monotonic(), "user": user, "bytes": got}
    return ident, got


def uploaded(ident, user=None):
    """The file of the upload IDENT (its path), kept a while longer; Refused (upload-gone) when the service has none
    of that id (used, dropped, older than UPLOAD_KEPT, another login's: USER, or the login of the request this thread
    answers)."""
    sweep_uploads()
    user = user if user is not None else getattr(REQUEST, "user", None)
    with UPLOADS_LOCK:
        entry = UPLOADS.get(ident) if isinstance(ident, str) and UPLOAD_ID.fullmatch(ident) else None
        if entry is None or (user is not None and entry["user"] != user) or not os.path.isfile(entry["path"]):
            raise Refused(404, "the uploaded file is not kept any more: choose the file again", code="upload-gone")
        entry["when"] = time.monotonic()
        return entry["path"]


def drop_upload(ident, user=None):
    """The upload IDENT removed (True), if it is there and of USER (or of the login of the request this thread
    answers): another login's stays."""
    user = user if user is not None else getattr(REQUEST, "user", None)
    with UPLOADS_LOCK:
        entry = UPLOADS.get(ident) if isinstance(ident, str) else None
        if entry is not None and (user is None or entry["user"] == user):
            UPLOADS.pop(ident, None)
        else:
            entry = None
    if entry:
        with contextlib.suppress(OSError):
            os.unlink(entry["path"])
    return entry is not None


def start_download(api, host, args, filename, kind):
    """The command of a download started (api.streamer) and read up to its first bytes: {"process", "first", "said",
    "reader", "killer", "filename", "kind", "host"}. One that ends without a byte is the Refused of its failure
    (Api.failed: its words, and the code of why)."""
    process = api.streamer(host, args)
    said = []  # (what the command says of itself, its first 64 KiB: never part of the file)

    def listen():
        for piece in iter(lambda: process.stderr.read(4096), b""):
            if len(said) < 16:
                said.append(piece)
    reader = threading.Thread(target=listen, daemon=True)
    reader.start()
    killer = threading.Timer(DOWNLOAD_SECONDS, process.kill)
    killer.daemon = True
    killer.start()
    ready = {"process": process, "first": b"", "said": said, "reader": reader, "killer": killer,
             "filename": filename, "kind": kind, "host": host}
    try:
        ready["first"] = process.stdout.read1(UPLOAD_CHUNK)  # (what is there, not a whole piece: a slow start)
        if not ready["first"]:
            status = process.wait()
            reader.join(5)
            raise api.failed(host, args, status or 1, "", b"".join(said).decode("utf-8", "replace"))
    except BaseException:
        end_download(ready)
        raise
    return ready


def end_download(ready):
    """A download's command ended (its process group: an SSH relay with it) and its pipes closed."""
    process = ready["process"]
    for timer in (ready["killer"], ready.get("waiting")):
        if timer is not None:
            timer.cancel()
    if process.poll() is None:
        with contextlib.suppress(OSError):
            os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(OSError):
                os.killpg(process.pid, signal.SIGKILL)
    for stream in (process.stdout, process.stderr):
        with contextlib.suppress(OSError):
            stream.close()


def keep_download(ready):
    """A started download kept for the browser to fetch (GET /api/downloads/ID) within DOWNLOAD_WAIT seconds: its
    id. One nobody fetches is ended."""
    ident = secrets.token_urlsafe(24)

    def forget():
        with DOWNLOADS_LOCK:
            kept = DOWNLOADS.pop(ident, None)
        if kept:
            end_download(kept)
    ready["waiting"] = threading.Timer(DOWNLOAD_WAIT, forget)
    ready["waiting"].daemon = True
    with DOWNLOADS_LOCK:
        DOWNLOADS[ident] = ready
    ready["waiting"].start()
    return ident


def take_download(ident):
    """The kept download IDENT, once; Refused (upload-gone) when there is none of that id (fetched, or ended)."""
    with DOWNLOADS_LOCK:
        ready = DOWNLOADS.pop(ident, None) if UPLOAD_ID.fullmatch(ident or "") else None
    if ready is None:
        raise Refused(404, "that download is not kept any more: ask for it again", code="upload-gone")
    ready["waiting"].cancel()
    return ready


def download_name(name, default):
    """NAME as a download's file name: its last part, letters, digits, '.', '_' and '-' (anything else '_')."""
    kept = re.sub(r"[^A-Za-z0-9._-]", "_", str(name).rsplit("/", 1)[-1])[-120:].lstrip(".-")
    return kept or default


class Service:
    """Everything but the sockets: the HTTP handler hands each request to handle() (tests call it directly)."""

    def __init__(self, names, api=None, limiter=None, sessions=None, terminal=None):
        self.names = {name.lower() for name in names}  # what the Host header may say
        self.api, self.limiter = api or Api(), limiter or Limiter()
        self.login_lock = threading.Lock()
        self.sessions = sessions or Sessions()
        self.terminal = terminal or (lambda query: terminal_command(query, runner=self.api.runner))

    @staticmethod
    def cookie(headers):
        for part in (headers.get("Cookie") or "").split(";"):
            key, _, value = part.strip().partition("=")
            if key == COOKIE:
                return value
        return None

    def host_ok(self, headers):
        host = (headers.get("Host") or "").strip().lower()
        return bool(host) and host in self.names

    def reached_at(self, sockname):
        """The address a connection reached (its socket's own, SOCKNAME): an address of this machine, which a
        browser there names as it is - one of this service's names from then on (dead-end R28: a Mac's browser at the
        machine's LAN address got 421 "start the service with --hostname NAME"; the names of a service listening on
        every address were only what this machine's name resolves to). Never a name: DNS rebinding comes with a name
        of the attacker's, while an address in the Host header is the origin the browser itself was given."""
        try:
            address = ipaddress.ip_address(str(sockname[0]).split("%", 1)[0])
            port = int(sockname[1])
        except (ValueError, TypeError, IndexError):
            return
        if address.version == 6 and address.ipv4_mapped:
            address = address.ipv4_mapped
        if address.is_unspecified:
            return
        shown = str(address) if address.version == 4 else f"[{address}]"
        new = {f"{shown}:{port}", *([shown] if port == 443 else [])}
        if not new <= self.names:
            self.names = self.names | new  # (a new set: a request's thread reads the one it got)

    def console_allowed(self, headers):
        """A request to a console proxy (artex_web_proxy, a port of its own beside this one): one of this service's
        names (any port) and a live session of it."""
        host = (headers.get("Host") or headers.get("host") or "").strip().lower()
        bare = {name.rsplit(":", 1)[0] if not name.endswith("]") else name for name in self.names}
        if not host or host.rsplit(":", 1)[0] not in bare:
            return False
        try:
            return self.sessions.current(self.cookie({"Cookie": headers.get("Cookie") or headers.get("cookie")}),
                                         load_users()) is not None
        except ValueError:
            return False

    def same_origin(self, headers):
        origin = headers.get("Origin")
        if origin is None:
            referer = headers.get("Referer") or ""
            parsed = urllib.parse.urlsplit(referer)
            origin = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme else None
        return origin is not None and origin.lower() == "https://" + (headers.get("Host") or "").lower()

    def stream_session(self, method, headers):
        """The session of a streamed request (an upload, a download), checked as respond() checks a request: the
        service's name, a live login, and for an upload this page's origin and its CSRF token. A download is a
        navigation of the page (the cookie is SameSite=Strict: no other site's link carries it) - one a browser
        says comes from elsewhere (Sec-Fetch-Site) is refused all the same."""
        if not self.host_ok(headers):
            raise Refused(421, "unknown host name; start the service with --hostname NAME for it")
        try:
            users = load_users()
        except ValueError as exc:
            raise users_unreadable(exc) from None
        session = self.sessions.current(self.cookie(headers), users, touch=True)
        if session is None:
            raise Refused(401, "log in", code="login-needed")
        if method != "GET":
            if not self.same_origin(headers):
                raise Refused(403, "a change must come from this page", code="not-this-page")
            if not hmac.compare_digest(headers.get("X-CSRF-Token") or "", session["csrf"]):
                raise Refused(403, "the page is out of date: reload it", code="page-outdated")
        elif (headers.get("Sec-Fetch-Site") or "same-origin").lower() not in ("same-origin", "none"):
            raise Refused(403, "a download must come from this page", code="not-this-page")
        return session

    def upload(self, headers, read, address):
        """PUT /api/uploads: the request's body (READ(n), Content-Length bytes) kept as a private file here -
        {"upload": its id, "bytes", "kept_seconds"}; the page then names the id where a route takes one (a session's
        import, a file's place in a sandbox's folder), which removes it."""
        session = self.stream_session("PUT", headers)
        lengths = headers.get_all("Content-Length") if hasattr(headers, "get_all") else [headers.get("Content-Length")]
        if headers.get("Transfer-Encoding") or headers.get("Content-Length") is None or len(set(lengths or [])) > 1:
            raise Refused(400, "send one Content-Length")
        length = headers.get("Content-Length").strip()
        size = int(length) if re.fullmatch(r"[0-9]{1,19}", length) else -1
        if size <= 0:
            raise Refused(400, "an upload is a file with something in it")
        ident, got = receive_upload(read, size, session["user"])
        LOG.info("webui", f"{session['user']} from {address}: uploaded {got} bytes")
        audit("action", user=session["user"], address=address, method="PUT", path="/api/uploads", body={"bytes": got})
        return self.json(200, {"upload": ident, "bytes": got, "kept_seconds": UPLOAD_KEPT})

    def download(self, target, headers, address):
        """(host, the sandbox-ai words whose standard output is the file, its name, its media type) of a download:
        GET .../starts/NAME/session-archive?confirm=1[&with_workspace=1] - sandbox-ai session export NAME - on that
        host (asked in the page first: session-export) - or GET .../folder-file?root=DIR&name=NAME - sandbox-ai
        folder get --root DIR -- NAME there (a file of a folder a sandbox was given)."""
        session = self.stream_session("GET", headers)
        parts = urllib.parse.urlsplit(target)
        query = dict(urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
        archive, single = STREAM_ARCHIVE.fullmatch(parts.path), STREAM_FILE.fullmatch(parts.path)
        service = STREAM_SERVICE.fullmatch(parts.path)
        host = host_name(urllib.parse.unquote((archive or single or service)["host"]))
        if host != module("hosts").LOCAL and host not in hosts_file():
            raise Refused(404, "no such host", code="no-host", params={"host": host})
        if service:  # a file a service of the start wrote (sandbox-ai service files): its name as listed there
            name, wanted = start_name(urllib.parse.unquote(service["name"])), query.get("name") or ""
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,23}-\d{8}-\d{6}/[A-Za-z0-9._-]{1,200}", wanted):
                raise Refused(400, "name is a file as sandbox-ai service files names it (FOLDER/FILE)")
            args = ["service", "get", "--to", "-", "--", name, wanted]
            filename, kind = download_name(wanted, "file"), "application/vnd.tcpdump.pcap" \
                if re.search(r"\.pcap\d*$", wanted) else "application/octet-stream"
        elif archive:
            name = start_name(urllib.parse.unquote(archive["name"]))
            if query.get("confirm") != "1":  # asked in the page first, as the export's route asks
                raise Refused(400, f"{NEEDS_CONFIRM['session-export']}: confirm=1", confirm="session-export")
            if query.get("with_workspace") not in (None, "", "0", "1"):
                raise Refused(400, "with_workspace is 1 or 0")
            args = ["session", "export", name, "-", *(["--with-workspace"] if query.get("with_workspace") == "1" else [])]
            filename, kind = f"{download_name(name, 'session')}.tar.gz", "application/gzip"
        else:
            root, name = clean_path(query.get("root"), "the folder"), folder_name(query.get("name"))
            args = ["folder", "get", "--root", root, "--", name]
            filename, kind = download_name(name, "file"), "application/octet-stream"
        audit("action", user=session["user"], address=address, method="GET", path=parts.path,
              body={key: value for key, value in query.items() if key in ("root", "name", "with_workspace")})
        return host, args, filename, kind

    def handle(self, method, target, headers, body, address):
        """(status, headers, body bytes) of one request. Every answer to a request of a live session says how long
        it lives without use (X-Session-Idle-Left, seconds; the page's background polls do not count as use) and at
        most (X-Session-Lifetime-Left): the page warns before the end and offers to stay logged in."""
        seen = []
        try:
            status, out_headers, data = self.respond(method, target, headers, body, address, seen)
        except Exception as exc:  # noqa: BLE001 - an error nobody expected: a 500 with its kind, never no answer
            LOG.error("webui", f"{method} {urllib.parse.urlsplit(target).path} failed unexpectedly (500)", exc)
            LOG.debug("webui", "where: " + " <- ".join(
                f"{Path(frame.filename).name}:{frame.lineno} {frame.name}"
                for frame in reversed(__import__("traceback").extract_tb(exc.__traceback__)[-6:])))
            with contextlib.suppress(Exception):  # noqa: BLE001 - the audit never fails
                audit("error", address=address, method=method, path=urllib.parse.urlsplit(target).path,
                      why=f"{type(exc).__name__}: {printable(exc)[:300]}")
            return self.error(500, f"the service failed: {type(exc).__name__}")
        if seen and self.sessions.get(self.cookie(headers), touch=False) is seen[0]:
            idle, lifetime = self.sessions.left(seen[0])
            out_headers = [*out_headers, ("X-Session-Idle-Left", str(idle)),
                           ("X-Session-Lifetime-Left", str(lifetime))]
        return status, out_headers, data

    def respond(self, method, target, headers, body, address, seen):
        if not self.host_ok(headers):
            return self.error(421, "unknown host name; start the service with --hostname NAME for it")
        path = urllib.parse.urlsplit(target).path
        if method == "GET" and not path.startswith("/api/"):
            return self.static(path, headers)
        session = None
        try:
            try:
                users = load_users()
            except ValueError as exc:
                raise users_unreadable(exc) from None
            # The page's polls (approvals, the running starts) say X-Background: 1. They are no use of the page by
            # its user: a tab left open would otherwise keep its session from ever reaching its idle limit.
            session = self.sessions.current(self.cookie(headers), users,
                                            touch=(headers.get("X-Background") or "").strip() != "1")
            if method != "GET":
                if not self.same_origin(headers):
                    raise Refused(403, "a change must come from this page", code="not-this-page")
                if (headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
                    raise Refused(415, "send JSON")
            data = None
            if body:
                try:
                    data = json.loads(body)
                except (ValueError, UnicodeDecodeError, RecursionError):  # nested too deep: RecursionError
                    raise Refused(400, "invalid JSON") from None
            if path == "/api/login" and method == "POST":
                return self.login(data if isinstance(data, dict) else {}, address)
            if session is None:
                raise Refused(401, "log in", code="login-needed")
            seen.append(session)
            if method != "GET" and not hmac.compare_digest(headers.get("X-CSRF-Token") or "", session["csrf"]):
                raise Refused(403, "the page is out of date: reload it", code="page-outdated")
            if path == "/api/me":
                return self.json(200, {"user": session["user"], "csrf": session["csrf"],
                                       "version": self.version(), "terminals": vendored()})
            if path == "/api/me/totp" and method == "POST":
                return self.add_totp(session, data if isinstance(data, dict) else {}, headers, address)
            if path == "/api/logout" and method == "POST":
                self.sessions.drop(self.cookie(headers))
                audit("logout", user=session["user"], address=address)
                return self.json(200, {"ok": True}, [("Set-Cookie", self.set_cookie("", 0))])
            REQUEST.address = address
            REQUEST.user = session["user"]  # (an upload is its login's: uploaded, drop_upload)
            # The page in its Debug mode (X-Debug: 1): the commands of this request say their notes of what worked
            # too (launchlog.note: a risk you chose, where to look, what was kept), which the page then shows.
            REQUEST.notes = (headers.get("X-Debug") or "").strip() == "1"
            result = self.api.dispatch(method, path, data)
            if method != "GET":
                LOG.info("webui", f"{session['user']} from {address}: {method} {path}: done")
                audit("action", user=session["user"], address=address, method=method, path=path,
                      body=redacted(data))
            return self.json(200, result)
        except Refused as exc:  # (an action whose command failed - 500 and up - a warning; a refusal a note)
            LOG.log("DEBUG" if method == "GET" else "WARNING" if exc.status >= 500 else "INFO", "webui",
                    f"{session['user'] if session else 'nobody logged in'} from {address}: {method} {path}: refused "
                    f"({exc.status}): {printable(exc)[:300]}")
            if method != "GET" and session is not None:
                audit("refused", user=session["user"], address=address, method=method, path=path, why=str(exc))
            params = exc.params
            if exc.code == "secrets-locked" and "host" not in params:  # (the host the request was for: Unlock… there)
                found = re.match(r"/api/hosts/([^/?]+)/", path)
                params = {**params, "host": printable(found.group(1))[:64] if found else "local"}
            return self.error(exc.status, str(exc), confirm=exc.confirm, code=exc.code, params=params)
        # What no route turned into a Refused: an answer all the same.
        except (OSError, ValueError, RecursionError) as exc:
            why = printable(f"{type(exc).__name__}: {exc}")[:600]
            LOG.warning("webui", f"{method} {path} failed (500): {why}")
            with contextlib.suppress(OSError):
                audit("failed", user=session and session["user"], address=address, method=method, path=path, why=why)
            return self.error(500, f"the service could not do that: {why}")

    def login(self, data, address):
        user, password, code = data.get("user"), data.get("password"), data.get("code")
        if not all(isinstance(v, str) and 0 < len(v) <= 1024 for v in (user, password)) or \
                not (isinstance(code, str) and len(code) <= 1024):
            raise Refused(400, "user, password and code are needed")  # (a login without TOTP: an empty code)
        # ADDRESS is the socket's peer (Handler.answer): no X-Forwarded-For is read, there is no trusted proxy to
        # take it from, and a header any client can send would let it choose the address it is throttled as.
        # (an IPv6 client by its /64, as its connections are counted: address_key - each address of the /64 it has
        # whole had a throttle of its own, FREE tries every one)
        where = address_key(address)
        local = (f"address:{where}", f"address-user:{where}|{user}")
        # One login check at a time: parallel tries all passed wait() before any failure was counted, so each got a
        # full password and TOTP check (thousands of codes per lockout). scrypt makes one check take ~0.1 s.
        with self.login_lock:
            return self._login(user, password, code, local, f"user:{user}", address)

    def _login(self, user, password, code, local, user_key, address):
        """LOCAL: the keys of this address (and of this address with this user), whose wait is always kept; USER_KEY
        throttles the user from every address. Only that one may not lock the user out: whoever knows the name could
        keep it locked. While it waits, a try is still checked, but each failure then locks its address at once (one
        guess per address and wait, not FREE), and the right password with its code gets in."""
        wait = self.limiter.wait(*local)
        if wait:
            audit("login-throttled", user=printable(user)[:64], address=address)
            return self.error(429, f"too many failed logins: try again in {int(wait) + 1} seconds",
                              [("Retry-After", str(int(wait) + 1))], code="too-many-logins",
                              params={"seconds": str(int(wait) + 1)})
        user_waits = self.limiter.wait(user_key) > 0
        ok, counter, record, second = False, None, None, False
        try:
            with users_locked() as users:
                record = users.get(user) if USER_NAME.fullmatch(user) else None
                ok = check_password(password, (record or {}).get("password"))
                second = bool(ok and record.get("totp"))  # False: a login you made without TOTP (--no-totp)
                kept = (user, str(record.get("totp"))) if second else None  # (a new TOTP secret: counted anew)
                used = max((value for value in (record.get("totp_counter") if ok else None, TOTP_USED.get(kept))
                            if isinstance(value, int)), default=None)
                counter = (check_totp(record["totp"], code, used) if second else
                           "password only") if ok else None
                if second and counter is not None:
                    record["totp_counter"] = TOTP_USED[kept] = counter
        except ValueError as exc:
            raise users_unreadable(exc) from None
        except OSError as exc:
            # (users.json - its TOTP counter - not written: a full disk. The code is kept as used in this process
            # (TOTP_USED), the login goes on: the storage check behind it frees the disk - disk-full audit)
            if counter is None and not ok:
                raise Refused(507, f"the service cannot read its logins: {exc.strerror or exc}",
                              code="users-unreadable") from None
            LOG.warning("webui", f"{printable(user)[:64]}: the login's TOTP counter was not written (users.json)",
                        exc)
        if not ok or counter is None:
            self.limiter.failed(*local, at_least=self.limiter.free if user_waits else 0)
            self.limiter.failed(user_key)
            audit("login-failed", user=printable(user)[:64], address=address, **({"user_throttled": True}
                                                                                  if user_waits else {}))
            raise Refused(401, "wrong user, password or code", code="login-wrong")
        self.limiter.succeeded(*local, user_key)
        token = self.sessions.new(user, address, user_fingerprint(record))
        audit("login", user=user, address=address, **({} if second else {"second_factor": False}))
        session = self.sessions.get(token)
        return self.json(200, {"user": user, "csrf": session["csrf"], "second_factor": second},
                         [("Set-Cookie", self.set_cookie(token, LIFETIME))])

    def add_totp(self, session, data, headers, address):
        """POST /api/me/totp: a TOTP app for the login of this session, made without one (--no-totp), from the page
        (it named `web user reset NAME` on the server: audit r9). {"password"} - its password again - gives {"uri",
        "secret"}, kept with this session for TOTP_ADD_FOR seconds; {"password", "code"} - the app's code for it -
        saves it (the password stays), ends this session (the record changed: every session of the login ends) and
        the page logs in again with a code. Wrong passwords are throttled as logins are."""
        user, password, typed = session["user"], data.get("password"), data.get("code")
        if not (isinstance(password, str) and 0 < len(password) <= 1024) or \
                not (typed is None or isinstance(typed, str) and len(typed) <= 16):
            raise Refused(400, "password (and then the app's code) are needed")
        where = address_key(address)
        keys = (f"address:{where}", f"address-user:{where}|{user}", f"user:{user}")
        with self.login_lock:
            wait = self.limiter.wait(*keys)
            if wait:
                raise Refused(429, f"too many wrong passwords: try again in {int(wait) + 1} seconds",
                              code="too-many-logins", params={"seconds": str(int(wait) + 1)})
            try:
                with users_locked() as users:
                    record = users.get(user)
                    if not check_password(password, (record or {}).get("password")):
                        self.limiter.failed(*keys)
                        audit("totp-add-failed", user=user, address=address)
                        raise Refused(403, "wrong password", code="login-wrong")
                    self.limiter.succeeded(*keys)
                    if record.get("totp"):
                        raise Refused(409, f"{user} has a TOTP app already", code="totp-there", params={"user": user})
                    pending = session.get("totp_pending")
                    if typed is None:
                        secret = new_totp_secret()
                        session["totp_pending"] = (secret, time.monotonic())
                        return self.json(200, {"uri": otpauth_uri(user, secret), "secret": secret})
                    if not pending or time.monotonic() - pending[1] > TOTP_ADD_FOR:
                        raise Refused(409, "the secret shown is not kept any more: show it again",
                                      code="totp-secret-gone")
                    counter = check_totp(pending[0], typed.strip(), None)
                    if counter is None:
                        raise Refused(400, "that code does not match (the newest code of the entry just added)",
                                      code="login-wrong")
                    record["totp"], record["totp_counter"] = pending[0], counter
            except ValueError as exc:
                raise users_unreadable(exc) from None
        self.sessions.drop(self.cookie(headers))
        audit("user-totp-added", user=user, address=address)
        return self.json(200, {"done": True}, [("Set-Cookie", self.set_cookie("", 0))])

    def claim_terminal(self, session):
        """One of the session's TERMINALS_PER_SESSION terminals, checked and counted at once (False: none left);
        two browser tabs opening terminals at the same moment must not both pass the check."""
        with self.sessions.lock:
            if session["terminals"] >= TERMINALS_PER_SESSION:
                return False
            session["terminals"] += 1
            return True

    def release_terminal(self, session):
        with self.sessions.lock:
            session["terminals"] -= 1

    @staticmethod
    def set_cookie(token, age):
        return f"{COOKIE}={token}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age={age}"

    def websocket(self, target, headers, address):
        """(argv, session) for a terminal WebSocket at TARGET, or Refused."""
        if not self.host_ok(headers):
            raise Refused(421, "unknown host name")
        if not self.same_origin(headers):
            raise Refused(403, "a terminal must come from this page", code="not-this-page")
        try:
            users = load_users()
        except ValueError as exc:
            raise users_unreadable(exc) from None
        session = self.sessions.current(self.cookie(headers), users)
        if session is None:
            raise Refused(401, "log in", code="login-needed")
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(target).query))
        if not hmac.compare_digest(query.get("csrf", ""), session["csrf"]):
            raise Refused(403, "the page is out of date: reload it", code="page-outdated")
        try:
            host, argv = self.terminal(query)
        except (ValueError, RecursionError) as exc:  # options: JSON nested too deep is a RecursionError
            raise Refused(400, printable(exc)[:300]) from None
        installing = getattr(self.api, "installing", {})
        if query.get("kind") == "install" and host in installing:  # one install per host: the route's runs now
            since = round(time.monotonic() - installing[host])
            raise Refused(409, f"sandbox-ai is being installed on {host} (for {since} s): wait for its end",
                          code="busy", params={"host": host})
        if session["terminals"] >= TERMINALS_PER_SESSION:
            raise Refused(429, f"at most {TERMINALS_PER_SESSION} terminals at once", code="too-many-terminals",
                              params={"count": TERMINALS_PER_SESSION})
        # What runs: a start's agent, workspace and options too (terminal_command checked them; strings only).
        started = {}
        if query.get("kind") in ("start", "team-start"):
            try:
                options = redacted(json.loads(query.get("options") or "[]"))
            except (ValueError, RecursionError):
                options = printable(query.get("options"))[:500]
            started = {"agent": query.get("agent") or query.get("agents"), "workspace": query.get("workspace"),
                       "options": options}
        audit("terminal", user=session["user"], address=address, host=host,
              kind=query.get("kind"), name=query.get("name") or query.get("team") or query.get("agent")
              or query.get("target") or query.get("kit"), **started)
        return argv, session

    @staticmethod
    @functools.lru_cache(maxsize=1)
    def version():
        """The launcher's __version__, read off its line (as main.py's --version does): loading agent_sandbox for
        it cost the service 12 MiB and 70 ms at the page's first /api/me (performance round 0.2.91, web). Read
        once, as the module was loaded once: the version of the service that runs."""
        if "agent_sandbox" in _modules:
            return _modules["agent_sandbox"].__version__
        try:
            with open(HERE / "agent_sandbox.py", encoding="utf-8") as source:  # (1.1 MB; the line is near the top)
                for line in source:
                    if line.startswith("__version__ = "):
                        return line.rstrip("\n").split('"')[1]
        except (OSError, IndexError, UnicodeDecodeError):
            pass
        return None  # (the page works without it)

    def static(self, path, headers=None):
        name = "index.html" if path in ("/", "/index.html") else path[len("/static/"):] \
            if path.startswith("/static/") else None
        if name in STATIC_FILES:
            file, kind = STATIC / name, STATIC_FILES[name]
        elif name and name.startswith("lang/") and name[len("lang/"):] in LANGUAGE_FILES:
            file, kind = STATIC / name, LANGUAGE_FILES[name[len("lang/"):]]
        elif name and name.startswith("fonts/") and name[len("fonts/"):] in FONT_FILES:
            file, kind = STATIC / name, FONT_FILES[name[len("fonts/"):]]
        elif name and name.startswith("vendor/") and name[len("vendor/"):] in VENDOR_FILES:
            file, kind = vendor_dir() / name[len("vendor/"):], VENDOR_FILES[name[len("vendor/"):]]
        else:
            return self.error(404, "not found")
        try:
            data = file.read_bytes()
        except OSError:
            return self.error(404, "not found")
        # no-cache: the browser asks each time, and an unchanged file is answered with 304 and no body (xterm.js
        # alone is about 300 KB per terminal view; without an ETag it was sent again on every page load).
        tag = '"' + hashlib.sha256(data).hexdigest()[:32] + '"'
        if headers is not None and tag in [t.strip() for t in str(headers.get("If-None-Match") or "").split(",")]:
            return 304, [("ETag", tag), ("Cache-Control", "no-cache")], b""
        return 200, [("Content-Type", kind), ("Cache-Control", "no-cache"), ("ETag", tag)], data

    def json(self, status, data, extra=()):
        return status, [("Content-Type", "application/json"), ("Cache-Control", "no-store"), *extra], \
            json.dumps(data).encode()

    def error(self, status, message, extra=(), confirm=None, code=None, params=None):
        """{"error": MESSAGE}, "confirm": the NEEDS_CONFIRM action a refusal names (the page asks for it), and "code"
        with its "params": which common refusal it is (ERROR_CODES), for the page's own words."""
        return self.json(status, {"error": message, **({"confirm": confirm} if confirm else {}),
                                  **({"code": code, "params": params or {}} if code else {})}, extra)


# Fields whose values the audit log leaves out, by their exact name (lower case, "-" as "_"), and names ending in
# "_" and one of SECRET_ENDINGS. Not a search for "key" in a name: a defaults change ({"key": "telemetry"}) and the
# like must stay readable in the log.
SECRET_FIELDS = {"password", "passphrase", "passwd", "code", "otp", "totp", "secret", "token", "csrf", "cookie",
                 "authorization", "api_key", "apikey", "auth_key", "private_key", "secret_key", "access_token",
                 "refresh_token", "client_secret", "session",
                 # the text of a file the page sends on (vpn add: a WireGuard or OpenVPN configuration with its
                 # private key, Tor's bridge lines - review 092 web r1)
                 "file_text", "bridges_text"}
SECRET_ENDINGS = ("password", "secret", "token", "api_key", "private_key")


def secret_field(name):
    name = str(name).lower().replace("-", "_")
    return name in SECRET_FIELDS or name.endswith(tuple("_" + ending for ending in SECRET_ENDINGS))


# A URL's query (or fragment) parameter that carries a secret, in any text the audit log keeps: a pasted login
# callback's OAuth code, an MCP server's or an LLM provider's ?api_key= (review 092 security r2).
SECRET_QUERY = re.compile(r"(?i)([?&#;](?:code|token|access_token|id_token|refresh_token|api_key|apikey|key|secret|"
                          r"client_secret|password|passwd|sig|signature|auth)=)[^&#;\s\"']*")


def redacted(data):
    """DATA for the audit log: the values of fields that hold secrets (secret_field) replaced, and in every text the
    values of a URL's secret parameters (SECRET_QUERY)."""
    if isinstance(data, dict):
        return {k: "***" if secret_field(k) else redacted(v) for k, v in data.items()}
    if isinstance(data, list):
        return [redacted(v) for v in data[:64]]
    return data if not isinstance(data, str) else SECRET_QUERY.sub(r"\1***", data[:500])


# xterm.js for the terminals (MIT): the versions and SRI hashes the desktop app pins (its vendor/xterm.json).
XTERM = {"@xterm/xterm": ("6.0.0", "sha512-TQwDdQGtwwDt+2cgKDLn0IRaSxYu1tSUjgKarSDkUM0ZNiSRXFpjxEsvc/Zgc5kq5omJ+V0a8/kI"
                                   "M2WD3sMOYg==", {"package/lib/xterm.js": "xterm.js", "package/css/xterm.css":
                                                    "xterm.css", "package/LICENSE": "LICENSE.xterm"}),
         "@xterm/addon-fit": ("0.11.0", "sha512-jYcgT6xtVYhnhgxh3QgYDnnNMYTcf8ElbxxFzX0IZo+vabQqSPAjC3c1wJrKB5E19Vw"
                                        "Qei89QCiZZP86DCPF7g==", {"package/lib/addon-fit.js": "addon-fit.js",
                                                                 "package/LICENSE": "LICENSE.addon-fit"})}


def artex_forward_argv(host, local, port):
    """`ssh -N -L 127.0.0.1:LOCAL:127.0.0.1:PORT` to HOST with its own SSH settings (its key, port and known hosts), on
    a connection of its own: the forward to ARTEX's console there (hosts run --artex-tunnel's)."""
    hosts = module("hosts")
    entry = hosts.load().get(host)
    if entry is None:
        raise ValueError(f"no host {printable(host)}")
    base = list(hosts.ssh_base(entry, tty=False))
    cut = base.index("--")
    return [*base[:cut], "-N", "-o", "ExitOnForwardFailure=yes", "-o", "ControlMaster=no", "-o", "ControlPath=none",
            "-L", f"127.0.0.1:{int(local)}:127.0.0.1:{int(port)}", *base[cut:]]


def vendor_dir():
    """Where `sandbox-ai web vendor` puts xterm.js (outside the installation, which updates replace)."""
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai" / "web-vendor"


def vendor(fetch=None, out=print):
    """xterm.js and its fit add-on from registry.npmjs.org, each tarball checked against its pinned SHA-512
    before a file of it is used; only the listed files are taken from it."""
    import io
    import tarfile
    import urllib.request
    fetch = fetch or (lambda url: urllib.request.urlopen(url, timeout=60).read(16 << 20))
    target = vendor_dir()
    for package, (version, integrity, files) in XTERM.items():
        url = f"https://registry.npmjs.org/{package}/-/{package.split('/')[-1]}-{version}.tgz"
        data = fetch(url)
        algorithm, _, expected = integrity.partition("-")
        if base64.b64encode(hashlib.new(algorithm, data).digest()).decode() != expected:
            raise ValueError(f"{package} {version}: the download does not match its pinned {algorithm}")
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for member, name in files.items():
                entry = archive.getmember(member)
                if not entry.isfile() or entry.size > 8 << 20:
                    raise ValueError(f"{package}: {member} is not a plain file")
                write_private(target / name, archive.extractfile(entry).read())
        out(f"{package} {version}: checked, in {target}")
    return target


def vendored():
    return all((vendor_dir() / name).is_file() for name in VENDOR_FILES)


def loopback_address(address):
    """ADDRESS (a client's) is this machine's loopback (127.0.0.0/8, ::1, ::ffff:127.x)."""
    try:
        ip = ipaddress.ip_address(str(address).split("%", 1)[0])
    except ValueError:
        return False
    return ip.is_loopback or (ip.version == 6 and ip.ipv4_mapped is not None and ip.ipv4_mapped.is_loopback)


class Reaper:
    """Deadlines for whole reads, not single ones: a socket's timeout bounds each recv, so a client that sends a byte
    just before every timeout keeps one readline (or a TLS handshake) going without end. A socket armed here is shut
    down once its deadline passes (one thread for all of them), which ends whatever read waits on it."""

    def __init__(self):
        self.due, self.condition, self.thread, self.before = {}, threading.Condition(), None, {}

    @contextlib.contextmanager
    def bounded(self, sock, deadline, before=None):
        """Within the block, SOCK is shut down at DEADLINE (time.monotonic()); TimeoutError when it was (or the block
        ended after it). BEFORE(): run right before the shutdown - what the cut-off read must have removed by the
        time the other end sees the connection end (an upload's half file: the reading thread removed it only a
        moment after the browser was told, 2026-12-26). Never raises into the reaper."""
        with self.condition:
            self.due[sock] = deadline
            if before is not None:
                self.before[sock] = before
            if self.thread is None:
                self.thread = threading.Thread(target=self.run, name="web-deadlines", daemon=True)
                self.thread.start()
            self.condition.notify()
        try:
            yield
        except (OSError, ValueError):
            if time.monotonic() >= deadline:
                raise TimeoutError("the request took too long to arrive") from None
            raise
        finally:
            with self.condition:
                self.due.pop(sock, None)
                self.before.pop(sock, None)
        if time.monotonic() >= deadline:  # cut off while reading: what was read is no whole request
            raise TimeoutError("the request took too long to arrive")

    def run(self):
        while True:
            with self.condition:
                now = time.monotonic()
                expired = [sock for sock, deadline in self.due.items() if deadline <= now]
                hooks = [self.before.pop(sock, None) for sock in expired]
                for sock in expired:
                    del self.due[sock]
                if not expired:
                    soonest = min(self.due.values(), default=None)
                    self.condition.wait(None if soonest is None else max(0.01, soonest - now))
                    continue
            for sock, hook in zip(expired, hooks):
                if hook is not None:
                    with contextlib.suppress(Exception):  # noqa: BLE001 - a hook never stops
                        hook()
                with contextlib.suppress(OSError):
                    # the plain socket's shutdown (an SSLSocket's own would drop its TLS state under its reader)
                    socket.socket.shutdown(sock, socket.SHUT_RDWR)


REAPER = Reaper()


def address_key(address):
    """What one client's connections are counted under (Server.per_address): its IPv4 address (also when written
    IPv4-mapped), or the /64 of its IPv6 address, which one client usually has whole."""
    try:
        ip = ipaddress.ip_address(str(address).split("%", 1)[0])
    except ValueError:
        return str(address)
    if ip.version == 6 and ip.ipv4_mapped is not None:
        return str(ip.ipv4_mapped)
    if ip.version == 6 and not ip.is_loopback:
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


class Deadline:
    """A reader of the connection's file (RFILE) that ends at DEADLINE (time.monotonic()) whatever the per-read
    timeout: every read waits at most what is left, none starts once it is over, and the connection is shut down when
    it passes during one (Reaper): TimeoutError."""

    def __init__(self, rfile, connection, deadline, before=None):
        self.rfile, self.connection, self.deadline, self.before = rfile, connection, deadline, before

    def bounded(self, read, *args):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("the request took too long to arrive")
        before = self.connection.gettimeout()
        self.connection.settimeout(min(left, before) if before else left)
        try:
            with REAPER.bounded(self.connection, self.deadline, self.before):
                return read(*args)
        finally:
            with contextlib.suppress(OSError):
                self.connection.settimeout(before)

    def readline(self, *args):
        return self.bounded(self.rfile.readline, *args)

    def read(self, *args):
        return self.bounded(self.rfile.read, *args)


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "sandbox-ai", ""
    service = None  # set by serve()
    # TCP_NODELAY (socketserver sets it in setup): what is written goes out at once. With Nagle's algorithm a small
    # piece waited for the browser's ACK of the one before, which the browser's system holds back (40 ms on Linux, up
    # to 200 ms on Windows): a terminal's output frame behind the frame before it, an answer's body behind its headers.
    disable_nagle_algorithm = True

    def setup(self):
        handshake = getattr(self.request, "do_handshake", None)
        if handshake is not None:  # TLS, in this connection's thread, bounded: never the accept loop's
            self.request.settimeout(HEAD_DEADLINE)
            with REAPER.bounded(self.request, time.monotonic() + HEAD_DEADLINE):  # the whole handshake
                handshake()
        # Seconds the idle connection is kept: GUEST_KEEPALIVE until a request shows a session (keep_alive); a
        # terminal sets its own (WS_DEADLINE: it may be quiet for long, its browser answers the pings).
        self.timeout = GUEST_KEEPALIVE
        super().setup()
        with contextlib.suppress(OSError, AttributeError):  # (a socket gone already: its request fails on its own)
            self.service.reached_at(self.connection.getsockname())

    def keep_alive(self, headers):
        """KEEPALIVE seconds for the next request once this one carried a live session or made one (a login's
        Set-Cookie with HEADERS), else GUEST_KEEPALIVE."""
        tokens = [self.service.cookie(self.headers)] + [
            value.split(";")[0].partition("=")[2] for key, value in headers
            if key == "Set-Cookie" and value.startswith(COOKIE + "=")]
        known = any(token and self.service.sessions.get(token, touch=False) for token in tokens)
        with contextlib.suppress(OSError):
            self.connection.settimeout(KEEPALIVE if known else GUEST_KEEPALIVE)

    def log_message(self, format, *args):  # noqa: A002 - the audit log has what matters
        pass

    def handle_one_request(self):
        """One request: the idle wait for its first byte is the connection's keep-alive time; from that byte on, its
        request line and headers have HEAD_DEADLINE seconds in all (however slowly they arrive)."""
        original = self.rfile
        peek = getattr(original, "peek", None)
        if peek is not None:
            try:
                peek(1)
            except (OSError, ValueError):  # idle too long, or gone
                self.close_connection = True
                return
        self.rfile = Deadline(original, self.connection, time.monotonic() + HEAD_DEADLINE)
        try:
            super().handle_one_request()
        finally:
            self.rfile = original

    def parse_request(self):
        """The headers, still within HEAD_DEADLINE of the request's first byte (handle_one_request); the request is
        then read and answered from the connection itself (its body has a deadline of its own)."""
        head = self.rfile
        try:
            return super().parse_request()
        finally:
            self.rfile = head.rfile if isinstance(head, Deadline) else head

    def send(self, status, headers, body):
        """The answer in one write: its status line and headers (which http.server writes when they end) are taken
        into a buffer and go out with the body. In two writes the body waited for the browser's ACK of the headers
        (Nagle's algorithm; see disable_nagle_algorithm): every request of the page took 42 ms and more, on this
        machine itself, and was two TLS records."""
        wire, self.wfile = self.wfile, io.BytesIO()
        try:
            self.send_response(status)
            for key, value in [*headers, ("Content-Length", str(len(body))), ("Content-Security-Policy", CSP),
                               ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                               ("X-Frame-Options", "DENY"), ("Cross-Origin-Opener-Policy", "same-origin"),
                               ("Strict-Transport-Security", "max-age=31536000")]:
                self.send_header(key, value)
            self.end_headers()
            head = self.wfile.getvalue()
        finally:
            self.wfile = wire
        self.wfile.write(head if self.command == "HEAD" else head + body)

    def answer(self):
        length = self.headers.get("Content-Length")
        # A body this service does not read (chunked) or whose length is not one ends the connection with the
        # refusal: kept open, its bytes were read as the next request (a reverse proxy in front: another request's).
        if self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            self.send(*self.service.error(411, "send a Content-Length"))
            return
        if len(set(self.headers.get_all("Content-Length") or [])) > 1 or \
                length is not None and not re.fullmatch(r"[0-9]{1,19}", length.strip()):
            self.close_connection = True
            self.send(*self.service.error(400, "one Content-Length, a number of bytes"))
            return
        size = int(length or 0)
        if not 0 <= size <= BODY_LIMIT:
            self.send(*self.service.error(413, "too big"))
            self.close_connection = True
            return
        body = Deadline(self.rfile, self.connection, time.monotonic() + BODY_DEADLINE).read(size) if size else b""
        status, headers, data = self.service.handle(self.command, self.path, self.headers, body,
                                                    self.client_address[0])
        self.send(status, headers, data)
        self.keep_alive(headers)

    def do_GET(self):  # noqa: N802
        if (self.headers.get("Upgrade") or "").lower() == "websocket":
            return self.upgrade()
        path = urllib.parse.urlsplit(self.path).path
        if STREAM_ARCHIVE.fullmatch(path) or STREAM_FILE.fullmatch(path) or STREAM_SERVICE.fullmatch(path) or \
                STREAM_TAKE.fullmatch(path):
            return self.download()
        self.answer()

    def do_PUT(self):  # noqa: N802
        if STREAM_UPLOAD.fullmatch(urllib.parse.urlsplit(self.path).path):
            return self.upload()
        self.answer()

    do_POST = do_DELETE = do_PATCH = answer  # noqa: N815

    def refuse(self, exc):
        """A streamed request's refusal as the service's JSON; the connection ends (a body may be unread)."""
        self.close_connection = True
        if isinstance(exc, Refused):
            self.send(*self.service.error(exc.status, str(exc), confirm=exc.confirm, code=exc.code, params=exc.params))
        else:
            LOG.warning("webui", f"{self.command} {urllib.parse.urlsplit(self.path).path} failed (500): "
                                 f"{printable(f'{type(exc).__name__}: {exc}')[:300]}")
            self.send(*self.service.error(500, f"the service could not do that: {type(exc).__name__}"))

    def upload(self):
        """PUT /api/uploads: the body streamed into a private file (Service.upload); each piece has UPLOAD_IDLE
        seconds to arrive, however long the whole takes."""
        reader = threading.get_ident()

        def read(count):
            # (at the deadline the half file goes before the connection is cut: drop_partial)
            return Deadline(self.rfile, self.connection, time.monotonic() + UPLOAD_IDLE,
                            before=lambda: drop_partial(reader)).read(count)
        try:
            answer = self.service.upload(self.headers, read, self.client_address[0])
        except (Refused, OSError, ValueError) as exc:  # (a timeout, a full disk: said, and what arrived removed)
            return self.refuse(exc)
        self.send(*answer)
        self.keep_alive(answer[1])

    def download(self):
        """A download: the command's standard output sent as it comes (chunked), nothing kept here. A command that
        fails before its first byte is a refusal with its words; one that fails later ends the connection without
        the closing chunk - the browser says the download failed, never a file cut short. With prepare=1 the answer
        is {"download": an id, "name"} once the first bytes are there: the page hears a refusal as one, then hands
        GET /api/downloads/ID to the browser - the same run of the command (a session's export pauses the session
        for its snapshot: never run twice for one download)."""
        parts = urllib.parse.urlsplit(self.path)
        taken = STREAM_TAKE.fullmatch(parts.path)
        try:
            if taken:
                self.service.stream_session("GET", self.headers)
                ready = take_download(taken["id"])
            else:
                host, args, filename, kind = self.service.download(self.path, self.headers, self.client_address[0])
                ready = start_download(self.service.api, host, args, filename, kind)
        except (Refused, OSError, ValueError) as exc:
            return self.refuse(exc)
        if not taken and dict(urllib.parse.parse_qsl(parts.query)).get("prepare") == "1":
            answer = self.service.json(200, {"download": keep_download(ready), "name": ready["filename"]})
            self.send(*answer)
            return self.keep_alive(answer[1])
        process = ready["process"]
        try:
            self.close_connection = True
            self.connection.settimeout(UPLOAD_IDLE)
            self.send_response(200)
            for key, value in (("Content-Type", ready["kind"]),
                               ("Content-Disposition", f'attachment; filename="{ready["filename"]}"'),
                               ("Transfer-Encoding", "chunked"), ("Cache-Control", "no-store"),
                               ("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff"),
                               ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY"),
                               ("Strict-Transport-Security", "max-age=31536000")):
                self.send_header(key, value)
            self.end_headers()
            chunk = ready["first"]
            while chunk:
                self.wfile.write(b"%x\r\n" % len(chunk) + chunk + b"\r\n")
                chunk = process.stdout.read(UPLOAD_CHUNK)
            if process.wait() == 0:
                self.wfile.write(b"0\r\n\r\n")
            else:
                ready["reader"].join(5)
                LOG.warning("webui", f"download of {printable(ready['filename'])} from {ready['host']} ended early: "
                                     f"{printable(b''.join(ready['said']).decode('utf-8', 'replace'))[-300:]}")
            self.wfile.flush()
        except (OSError, ValueError):  # the browser went away, or stood still for UPLOAD_IDLE seconds
            pass
        finally:
            end_download(ready)

    def upgrade(self):
        key = self.headers.get("Sec-WebSocket-Key") or ""
        try:
            good = self.headers.get("Sec-WebSocket-Version") == "13" and len(base64.b64decode(key, validate=True)) == 16
        except ValueError:
            good = False
        if not good:  # a broken handshake, from anyone: a plain refusal, never a WebSocket
            self.close_connection = True
            self.send(*self.service.error(400, "a WebSocket version 13 handshake is needed"))
            return
        try:
            argv, session = self.service.websocket(self.path, self.headers, self.client_address[0])
            # The limit counted at once with its check, under the lock: tabs opening terminals at the same moment
            # all passed websocket()'s check.
            if not self.service.claim_terminal(session):
                raise Refused(429, f"at most {TERMINALS_PER_SESSION} terminals at once", code="too-many-terminals",
                              params={"count": TERMINALS_PER_SESSION})
        except Exception as exc:  # noqa: BLE001 - refused with an answer, before anything runs
            self.close_connection = True
            status = exc.status if isinstance(exc, Refused) else 400 if isinstance(exc, ValueError) else 500
            if status in (401, 403, 421, 503) or not isinstance(exc, Refused):
                # No WebSocket for a browser that is not logged in, another page or name, a broken handshake.
                self.send(*self.service.error(status, str(exc) if status != 500 else type(exc).__name__))
                return
            # Logged in, from this page, but not this terminal (a query that is not one, too many terminals): the
            # WebSocket opens only to say why in its close frame, as a browser shows a refused handshake as code
            # 1006 and nothing more.
            self.accept_websocket(key)
            ws = WebSocket(Stream(self.rfile, self.wfile))
            # (a host too old for an option: its name and version, which the page offers to update, then the same
            # terminal again)
            ws.close(1008, refusal_reason(exc))
            with contextlib.suppress(OSError, ConnectionError, ValueError):
                self.connection.settimeout(3)
                ws.receive()  # the browser's answer to the close
            return
        try:
            self.close_connection = True
            self.accept_websocket(key)
            cols, rows = terminal_size(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query)))
            token = self.service.cookie(self.headers)
            sessions = self.service.sessions
            # A terminal may be quiet for long, its browser is not: it answers the pings. Nothing heard for
            # WS_DEADLINE seconds (a browser that is gone), or output not taken for that long (one that reads
            # nothing: the send lock is never held longer), ends the terminal.
            self.connection.settimeout(WS_DEADLINE)
            with contextlib.suppress(OSError):
                self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)

            def alive():
                try:
                    users = load_users()
                except ValueError:  # users.json became unreadable: no session holds any more
                    return False
                return sessions.current(token, users, touch=False) is session
            bridge(WebSocket(Stream(self.rfile, self.wfile), hang_up=self.hang_up), argv, cols, rows, alive=alive,
                   used=lambda: sessions.get(token, touch=True))
        finally:
            self.service.release_terminal(session)

    def accept_websocket(self, key):
        accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.wfile.flush()

    def hang_up(self):
        with contextlib.suppress(OSError):
            self.connection.shutdown(socket.SHUT_RDWR)


class Stream:
    """The handler's reader and writer as one stream for WebSocket."""

    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer

    def read(self, count):
        return self.reader.read1(count) if hasattr(self.reader, "read1") else self.reader.read(count)

    def write(self, data):
        self.writer.write(data)

    def flush(self):
        self.writer.flush()


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64
    # Connections refused since the log said so last, when that was, the last of them (address, why, counted_as) and
    # the timer that says them when REFUSED_EVERY ends (say_refused); OUT: the service's output. THREAD, TIMER and
    # CLOCK: the tests' own stand-ins can take their place.
    refused, refused_said, refused_last, refused_timer, out = 0, None, None, None, None
    thread, timer, clock = threading.Thread, threading.Timer, staticmethod(time.monotonic)

    def __init__(self, address, context, ipv6=False, limit=None):
        self.address_family = socket.AF_INET6 if ipv6 else socket.AF_INET
        self.context = context
        self.limit = MAX_CONNECTIONS if limit is None else limit
        self.per_address = MAX_PER_ADDRESS
        self.active, self.active_lock, self.by_address = 0, threading.Lock(), {}
        super().__init__(address, Handler)

    def process_request(self, request, client_address):
        """A thread for the connection, while fewer than LIMIT are served and its address holds fewer than
        PER_ADDRESS of them: else it is closed at once. The accept loop never waits for a free place, a flood of
        connections cannot start threads without bound, and one address cannot take every place."""
        raw = client_address[0] if isinstance(client_address, tuple) else str(client_address)
        address = address_key(raw)
        with self.active_lock:
            # This machine's own address shares one count: the browser here (and a reverse proxy) is not capped.
            full = self.active >= self.limit or (not loopback_address(address)
                                                 and self.by_address.get(address, 0) >= self.per_address)
            if full and self.active >= self.limit:
                # who holds the places (BY_ADDRESS has at most LIMIT entries: cheap)
                most = sorted(self.by_address.items(), key=lambda item: (-item[1], item[0]))[:3]
                why = (f"{self.active} connections open already (at most {self.limit} at once"
                       + ("; most from " + ", ".join(f"{key}: {count}" for key, count in most) if most else "")
                       + ")")
                counted = None
            elif full:
                held = f"{self.per_address} connection" + ("" if self.per_address == 1 else "s")
                why = f"{address} holds {held} already (at most {self.per_address} for one address)"
                counted = address
            else:
                self.active += 1
                self.by_address[address] = self.by_address.get(address, 0) + 1
        if full:
            self.shutdown_request(request)
            self.say_refused(raw, why, counted)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.finished(address)
            raise

    def say_refused(self, address, why, counted_as=None):
        """A connection closed for want of a place said in the audit log and the service's output, not only as a dropped
        connection in the browser: ADDRESS (the connection's own, as every event of the log has it), WHY, COUNTED_AS
        (what its address's share was counted under, when that share was the reason) and the count of all refused
        since the last line. At most one line every REFUSED_EVERY seconds: those refused within it are said when it
        ends (one timer), what is left at server_close(). Written from a thread of its own (a write may wait for the
        log's lock): the accept loop never waits, and a thread that cannot start loses no count."""
        with self.active_lock:
            self.refused += 1
            self.refused_last = (address, why, counted_as)
            if self.refused_timer is not None:
                return  # said when the window ends
            now, before = self.clock(), self.refused_said
            if before is None or now - before >= REFUSED_EVERY:
                count, self.refused, self.refused_said, timer = self.refused, 0, now, None
            else:
                count, timer = None, self.timer(REFUSED_EVERY - (now - before), self.flush_refused)
                timer.daemon = True
                self.refused_timer = timer
        try:
            if timer is not None:
                timer.start()
            else:
                self.thread(target=self.write_refused, args=(address, why, counted_as, count), daemon=True).start()
        except RuntimeError:  # no thread to be had (a flood): the count waits for the next line
            with self.active_lock:
                if timer is not None:
                    if self.refused_timer is timer:
                        self.refused_timer = None
                else:
                    self.refused += count
                    if self.refused_said == now:
                        self.refused_said = before

    def flush_refused(self):
        """The line about the connections refused since the last one, if any (the window's timer, server_close)."""
        with self.active_lock:
            self.refused_timer = None
            count, last = self.refused, self.refused_last
            if not count or last is None:
                return
            self.refused, self.refused_said = 0, self.clock()
        self.write_refused(*last, count)

    def write_refused(self, address, why, counted_as, count):
        with contextlib.suppress(Exception):  # noqa: BLE001 - the audit never fails
            audit("connection-refused", address=address, why=why, **({"counted_as": counted_as} if counted_as else {}),
                  refused_since_last=count)
        if self.out is not None:
            with contextlib.suppress(Exception):  # noqa: BLE001 - its line never fails
                more = f" ({count} connections refused since the last such line)" if count > 1 else ""
                self.out(f"sandbox-ai web: refused a connection from {address}: {why}{more}")

    def server_close(self):
        """Closed: what was refused since the last line is said now (the window's timer would come too late)."""
        try:
            with self.active_lock:
                timer, self.refused_timer = self.refused_timer, None
            if timer is not None:
                timer.cancel()
            self.flush_refused()
        finally:
            super().server_close()

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.finished(address_key(client_address[0] if isinstance(client_address, tuple) else str(client_address)))

    def finished(self, address=None):
        with self.active_lock:
            self.active -= 1
            if address is not None:
                left = self.by_address.get(address, 1) - 1
                if left > 0:
                    self.by_address[address] = left
                else:
                    self.by_address.pop(address, None)

    def get_request(self):
        sock, address = super().get_request()
        # The handshake runs in the connection's own thread (Handler.setup): here, one client that never says
        # hello would hold every other one up.
        try:
            wrapped = self.context.wrap_socket(sock, server_side=True, do_handshake_on_connect=False)
        except (ssl.SSLError, OSError):
            sock.close()
            raise
        return wrapped, address

    def handle_error(self, request, client_address):  # noqa: D102 - a broken client is no news
        pass


# --- the certificate --------------------------------------------------------------------------------------

def cert_files():
    return config_dir() / "cert.pem", config_dir() / "key.pem"


def make_certificate(names, renew=False):
    """The service's own certificate (EC P-256, 825 days) for NAMES, made with openssl unless it exists."""
    cert, key = cert_files()
    if cert.is_file() and key.is_file() and not renew:
        return cert, key
    config_dir().mkdir(mode=0o700, parents=True, exist_ok=True)
    alt = []
    for name in sorted(set(names)):
        try:
            alt.append(f"IP:{ipaddress.ip_address(name.strip('[]'))}")
        except ValueError:
            alt.append(f"DNS:{name}")
    temporary = key.with_name(f".key.{os.getpid()}.pem")
    old = os.umask(0o077)
    try:
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                        "-nodes", "-keyout", str(temporary), "-out", str(cert), "-days", "825",
                        "-subj", "/CN=sandbox-ai web", "-addext", "subjectAltName=" + ",".join(alt),
                        "-addext", "extendedKeyUsage=serverAuth"],
                       check=True, capture_output=True, text=True)
    except FileNotFoundError:
        raise ValueError("openssl is needed to make the certificate (or pass --cert and --key)") from None
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"openssl failed: {exc.stderr.strip()[-300:]}") from None
    finally:
        os.umask(old)
    os.replace(temporary, key)
    return cert, key


def certificate_names(cert):
    """The names (DNS: lower case) and addresses the certificate CERT is for (its subjectAltName, read with openssl),
    or None when they cannot be read."""
    try:
        done = subprocess.run(["openssl", "x509", "-in", str(cert), "-noout", "-ext", "subjectAltName"],
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    found = set()
    for entry in done.stdout.replace("\n", ",").split(","):
        kind, _, value = entry.strip().partition(":")
        if kind == "DNS":
            found.add(value.strip().lower())
        elif kind in ("IP Address", "IP"):
            with contextlib.suppress(ValueError):
                found.add(str(ipaddress.ip_address(value.strip())))
    return found


def unnamed_by(cert, names):
    """Which of NAMES (service_names': a name, an address, an IPv6 address in brackets) the certificate CERT does not
    name, sorted ([] when it names them all or its names cannot be read)."""
    found = certificate_names(cert)
    if found is None:
        return []
    missing = []
    for name in names:
        bare = name.strip("[]")
        try:
            key = str(ipaddress.ip_address(bare))
        except ValueError:
            key = bare.lower().rstrip(".")
        if key not in found:
            missing.append(name)
    return sorted(missing)


def fingerprint(cert):
    der = ssl.PEM_cert_to_DER_cert(Path(cert).read_text())
    digest = hashlib.sha256(der).hexdigest().upper()
    return ":".join(digest[i:i + 2] for i in range(0, len(digest), 2))


def context_for(cert, key):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    context.set_alpn_protocols(["http/1.1"])
    return context


def parse_listen(value):
    host, sep, port = value.rpartition(":")
    if not sep or not port.isdigit() or not 0 <= int(port) <= 65535:  # 0: any free port
        raise ValueError(f"--listen {value}: ADDRESS:PORT, e.g. 127.0.0.1:8443 or [::]:8443")
    host = host.strip("[]") or "127.0.0.1"
    ipaddress.ip_address(host)
    return host, int(port)


def service_names(host, port, extra):
    names = {"localhost", "127.0.0.1", "[::1]", host if ":" not in host else f"[{host}]", *extra}
    if ipaddress.ip_address(host).is_unspecified:
        names |= {socket.gethostname(), socket.getfqdn()}
        # its mDNS name (Bonjour, Avahi: what a Mac's browser finds it by on the LAN - dead-end R28); .local is never a
        # name of the Internet's DNS (RFC 6762), so no page elsewhere can point it here
        short = socket.gethostname().split(".")[0]
        if short:
            names.add(f"{short}.local")
        with contextlib.suppress(OSError):
            names |= {info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None)}
    # An IPv6 address as a browser's Host header names it: in brackets ("[fd00::7]:8443"; an address found here or
    # given as --hostname fd00::7 was compared as "fd00::7:8443", which no browser sends - refused with 421).
    names = {f"[{name}]" if ":" in name and not name.startswith("[") else name for name in names if name}
    return names, {f"{name}:{port}" for name in names}


def serve(listen=DEFAULT_LISTEN, hostnames=(), cert=None, key=None, out=print, ready=None):
    host, port = parse_listen(listen)
    if not load_users():
        raise ValueError("no login yet: sandbox-ai web user add NAME")
    names, with_port = service_names(host, port, hostnames)
    cert_given, unnamed = bool(cert or key), []
    if cert or key:
        if not (cert and key):
            raise ValueError("--cert and --key go together")
    else:
        cert, key = make_certificate(names)
        # Made at the first start, for the names of then: a name given (or found) later is not in it, and a browser
        # there says the name does not match. Said, with the command that makes one for every name (no new one
        # unasked: its fingerprint, which you trusted, would change).
        unnamed = unnamed_by(cert, names)
    context = context_for(cert, key)
    server = Server((host, port), context, ipv6=":" in host)
    server.out = out
    actual = server.server_address[1]
    names, with_port = service_names(host, actual, hostnames)
    Handler.service = Service(with_port | (names if actual == 443 else set()))
    Handler.service.api.artex_proxies = module("artex_web_proxy").Proxies(
        host, actual, context, Handler.service.console_allowed, artex_forward_argv, COOKIE, module("hosts").LOCAL,
        socket.AF_INET6 if ":" in host else socket.AF_INET)
    previous = {}
    try:
        if threading.current_thread() is threading.main_thread():
            # SIGTERM (systemd, kill) and SIGHUP (its terminal closed) end it as Ctrl-C does, through the clean-up
            # below: they ended the process at once, and listen.json stayed with its port (the launcher refused
            # --allow-host-port for that port while another process had the PID). Installed before listen.json is
            # written, and inside the try: a signal right after the write still removes it.
            def ended(signum, _frame):
                raise SystemExit(128 + signum)
            for sig in (signal.SIGTERM, signal.SIGHUP):
                previous[sig] = signal.signal(sig, ended)
        write_private(listen_file(), json.dumps({"address": host, "port": actual, "pid": os.getpid()}).encode())
        audit("serve", address=host, port=actual)
        shown = host if ":" not in host else f"[{host}]"
        # The address it listens on, not "localhost": a browser tries ::1 first, and whatever another user of this
        # machine had listening on [::1]:PORT (only 127.0.0.1:PORT is this one's) got the password and the TOTP code
        # (behind a certificate warning, clicked through for a service of its own). The certificate names both.
        out(f"sandbox-ai web: https://{shown}:{actual}/")
        out(f"  certificate SHA-256 {fingerprint(cert)}")
        for line in no_totp_warnings(load_users(), listen):
            out(line)
        if unnamed and not cert_given:
            renew = ["sandbox-ai", "web", "cert", "--renew", "--listen", listen,
                     *[word for name in hostnames for word in ("--hostname", name)]]
            out(f"warning: the certificate does not name {printable(', '.join(unnamed))}: a browser there says the "
                f"name does not match; {printable(shlex.join(renew))} makes one that does (a new fingerprint to "
                "trust)")
        # Into a log or a pipe (nohup, systemd, | tee) at once: Python buffers a non-terminal's output, and the
        # service runs until it ends (-I: PYTHONUNBUFFERED is not read) - the address, the fingerprint and the
        # warning about logins without TOTP stayed unseen.
        with contextlib.suppress(OSError, ValueError, AttributeError):
            sys.stdout.flush()
        sweep_uploads(everything=True)  # (nothing an earlier run was still sent stays)
        if ready:
            ready(server)
        server.serve_forever()
    finally:
        with contextlib.suppress(OSError):
            sweep_uploads(everything=True)  # (an upload still waiting for its import: removed with the service)
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        with contextlib.suppress(OSError):
            listen_file().unlink()
        WEB_WATCH["asked"] = None  # (its keeper stops)
        module("approvals").end_heartbeat()  # no page here watches the questions any more
        Handler.service.api.artex_proxies.close_all()  # (their SSH forwards end with them)
        server.server_close()


# --- the command line -------------------------------------------------------------------------------------

def ask(prompt, from_stdin):
    if from_stdin:
        line = sys.stdin.readline()
        if not line:
            raise ValueError("standard input ended")
        return line.rstrip("\n")
    if not typing_possible():  # (a script, the app, `hosts run` without a terminal: getpass ended in a traceback)
        raise ValueError("no terminal to type the password on: give --stdin (the password twice, then the TOTP "
                         "app's code, one per line on standard input)")
    return getpass.getpass(prompt)


def typing_possible():
    """A password can be typed here: standard input is a terminal."""
    try:
        return sys.stdin is not None and sys.stdin.isatty()
    except (AttributeError, ValueError):
        return False


CODE_TRIES = 3  # times the TOTP app's code is asked on a terminal before nothing is saved


def no_totp_warnings(users, listen):
    """The lines `web serve` says at its start about the logins without TOTP (USERS: load_users()), louder when it
    listens beyond this machine (LISTEN: ADDRESS:PORT); [] when every login has TOTP."""
    names = sorted(name for name, record in users.items() if isinstance(record, dict) and not record.get("totp"))
    if not names:
        return []
    host, _ = parse_listen(listen)
    wide = not loopback_address(host.strip("[]"))
    return [f"warning: login{'s' if len(names) > 1 else ''} without a second factor (TOTP): {', '.join(names)}"
            + (" - and this service listens beyond this machine: anyone who reaches it and learns a password gets "
               "in (the page offers a TOTP app after the login)" if wide else
               " (the page offers a TOTP app after the login)")]


NO_TOTP_RISK = ("a login without a second factor: whoever learns its password can do everything this service does - "
                "terminals in the sandboxes, starts, approvals - here and on every host of sandbox-ai hosts")


def enrol(name, from_stdin, out, totp=True, read_password=None, read=None, check=None, terminal=None):
    """A password and a TOTP secret for NAME, the secret confirmed with a code; TOTP False (--no-totp, your choice):
    the password only, with the warning of what that means. On a terminal a code that does not match is asked
    again (CODE_TRIES times: the app's next code), not the end of the command. READ_PASSWORD, READ, CHECK, TERMINAL:
    for tests (getpass, input, check_totp, typing_possible)."""
    read_password = read_password or (lambda prompt: ask(prompt, from_stdin))
    password = read_password("Password (12 characters or more): ")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"the password needs {MIN_PASSWORD} characters or more")
    if read_password("Again: ") != password:
        raise ValueError("the two passwords differ")
    if not totp:
        # (in the warning's colour - folded on a terminal by main's FittedOut: review R4)
        out(module("textout").style(f"warning: {name}: {NO_TOTP_RISK} (add it later: sandbox-ai web user reset {name})",
                                    "warn"))
        return {"password": hash_password(password), "totp": None, "totp_counter": None,
                "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    secret, counter = totp_enrolled(name, from_stdin, out, read, check, terminal)
    return {"password": hash_password(password), "totp": secret, "totp_counter": counter,
            "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def totp_enrolled(name, from_stdin, out, read=None, check=None, terminal=None):
    """(secret, counter) of a new TOTP app for NAME: its otpauth URI shown once, then its code asked for (on a
    terminal CODE_TRIES times); ValueError when no code matched (nothing is saved)."""
    secret = new_totp_secret()
    out("Add this to your TOTP app (it is shown only now):")
    out(f"  {otpauth_uri(name, secret)}")
    out(f"  or the secret {secret} (SHA1, 6 digits, 30 seconds)")
    sys.stdout.flush()  # shown before the code is asked for, also through a pipe
    terminal = (not from_stdin and typing_possible()) if terminal is None else terminal
    read = read or (lambda prompt: ask(prompt, True) if from_stdin else input(prompt))
    for attempt in range(CODE_TRIES if terminal else 1):
        counter = (check or check_totp)(secret, read("Code from the app: ").strip(), None)
        if counter is not None:
            break
        if terminal and attempt + 1 < CODE_TRIES:
            out("that code does not match (the newest code of the entry just added; the clocks must agree): once more")
    if counter is None:
        raise ValueError("that code does not match: nothing was saved"
                         + ("" if terminal else f", try again (sandbox-ai web user add {name})"))
    return secret, counter


def users_private_offered(out):
    """users.json readable by others (load_users refuses it): on a terminal asked once, made private (chmod 600) and
    the command goes on (audit r9: it ended with "chmod 600 it"). Writable by others is never fixed here: a login
    in it may be planted - the refusal stays, as it does without a terminal."""
    path = users_file()
    try:
        mode = path.stat().st_mode
    except OSError:
        return
    if not mode & 0o077 or mode & 0o022 or not typing_possible():
        return
    fixes = module("fixes")
    if fixes.answer(f"{path} is readable by others (its password hashes and TOTP secrets): make it private now "
                    "(chmod 600)? [Y/n]") not in fixes.YES[:5]:
        return
    path.chmod(0o600)
    audit("users-made-private")
    out(f"made {path} private")


def totp_offered(out):
    """`web serve` on a terminal: each login without TOTP is offered its TOTP app once (default no: it was your
    choice), its password kept; elsewhere only the warning at the start (audit r9: it named `web user reset`)."""
    if not typing_possible():
        return
    fixes = module("fixes")
    for name, record in sorted(load_users().items()):
        if not isinstance(record, dict) or record.get("totp"):
            continue
        if fixes.answer(f"login {name} has no second factor: add a TOTP app to it now? [y/N]") not in fixes.YES[1:5]:
            continue
        secret, counter = totp_enrolled(name, False, out)
        with users_locked() as current:
            if isinstance(current.get(name), dict):
                current[name].update(totp=secret, totp_counter=counter)
        audit("user-totp-added", user=name)
        out(f"{name} has a TOTP app now")


def free_listen_offered(listen, exc):
    """`web serve` whose address is in use (or a port below 1024 not its own): on a terminal the next free port is
    offered once - the new ADDRESS:PORT, or None (no terminal, declined, none free): the refusal as before (audit r9:
    it said "choose another with --listen")."""
    if getattr(exc, "errno", None) not in (errno.EADDRINUSE, errno.EACCES) or not typing_possible():
        return None
    try:
        host, port = parse_listen(listen)
    except ValueError:
        return None
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as probe:  # (it was the address: another OSError is no question)
        try:
            probe.bind((host, port))
        except OSError as again:
            if again.errno != exc.errno:
                return None
        else:
            return None
    first = int(DEFAULT_LISTEN.rsplit(":", 1)[1]) if exc.errno == errno.EACCES and port < 1024 else port + 1
    for candidate in range(max(first, 1024), min(max(first, 1024) + 100, 65536)):
        with socket.socket(family, socket.SOCK_STREAM) as probe:
            try:
                probe.bind((host, candidate))
            except OSError:
                continue
        other = f"{f'[{host}]' if ':' in host else host}:{candidate}"
        why = "is in use" if exc.errno == errno.EADDRINUSE else "is not yours to listen on"
        fixes = module("fixes")
        return other if fixes.answer(f"{listen} {why}: listen on {other} instead? [Y/n]") in fixes.YES[:5] else None
    return None


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def cli(argv, out=print):
    parser = argparse.ArgumentParser(prog="sandbox-ai web", formatter_class=help_style,
                                     description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    user = commands.add_parser("user", help="the logins", formatter_class=help_style,
                               description="The logins of the web interface: a password and a TOTP app each.")
    users = user.add_subparsers(dest="action", required=True)
    for action, text in (("add", "a login: a password (12 characters or more) and a TOTP app"),
                         ("remove", "forget a login"), ("reset", "a new password and TOTP app for a login")):
        sub = users.add_parser(action, help=text)
        sub.add_argument("name")
        if action != "remove":
            sub.add_argument("--stdin", action="store_true", help="read the password twice and the code from "
                                                                  "standard input, one per line")
            sub.add_argument("--no-totp", dest="no_totp", action="store_true",
                             help="the password only, without a TOTP app (your choice; warned about here, in the "
                                  "list, when the service starts and at each login)")
    users.add_parser("list", help="the logins")
    commands.add_parser("vendor", help="download xterm.js for the terminals (pinned, checked)")
    run = commands.add_parser("serve", help="run the service")
    run.add_argument("--listen", default=DEFAULT_LISTEN, metavar="ADDRESS:PORT", help="the address and port to listen on")
    run.add_argument("--hostname", action="append", default=[], metavar="NAME",
                     help="a further name the browser uses for this machine (repeatable)")
    run.add_argument("--cert", type=Path, help="the TLS certificate (PEM) to serve with")
    run.add_argument("--key", type=Path, help="the TLS private key (PEM) of that certificate")
    cert = commands.add_parser("cert", help="the certificate's fingerprint")
    cert.add_argument("--renew", action="store_true", help="make a new certificate even if the current one is still valid")
    cert.add_argument("--listen", default=DEFAULT_LISTEN, metavar="ADDRESS:PORT", help="the address and port to listen on")
    cert.add_argument("--hostname", action="append", default=[], metavar="NAME", help="a name the certificate is valid for (repeatable)")
    a = parser.parse_args(argv)
    if a.command in ("user", "serve"):
        users_private_offered(out)
    if a.command == "user":
        if a.action == "list":
            t = module("textout")
            users = sorted(load_users().items())
            if not users:  # (on standard error: the app and the web read standard output as the list, as team list)
                print(t.style("no logins", "muted", t.colour_enabled(sys.stderr)), file=sys.stderr)
            for name, record in users:  # (these lines as they are: the app and the web read them)
                out(f"{name}  since {record.get('created', '?')}"
                    + ("" if record.get("totp") else "  " + t.style("(no TOTP)", "warn")))
            return 0
        if not USER_NAME.fullmatch(a.name):
            raise ValueError("a user name is 1-32 lowercase letters, digits, '_', '.' or '-', starting with a letter")
        if a.action == "remove":
            with users_locked() as current:
                if current.pop(a.name, None) is None:
                    raise ValueError(f"no user {a.name}")
            audit("user-removed", user=a.name)
            out(f"removed {a.name} (sessions of the running service end at their next request)")
            return 0
        exists = a.name in load_users()
        if a.action == "add" and exists:
            # (asked on a terminal and done here: the reset is the same command with another word - audit r3, C7)
            if a.stdin or not typing_possible() or module("fixes").answer(
                    f"user {a.name} exists: give it a new password now (sandbox-ai web user reset {a.name})? [y/N]") \
                    not in module("fixes").YES[1:5]:
                raise ValueError(f"user {a.name} exists; sandbox-ai web user reset {a.name} gives it a new password")
            a.action = "reset"
        if a.action == "reset" and not exists:
            # (asked on a terminal and made here: the add is the same questions - dead-end R18, the mirror of add)
            if a.stdin or not typing_possible() or module("fixes").answer(
                    f"no user {a.name}: add it now? [y/N]") not in module("fixes").YES[1:5]:
                raise ValueError(f"no user {a.name}" + (f"; sandbox-ai web user add {a.name} makes it"
                                                         if not typing_possible() or a.stdin else ""))
            a.action = "add"
        record = enrol(a.name, a.stdin, out, totp=not a.no_totp)
        with users_locked() as current:
            current[a.name] = record
        audit("user-" + ("added" if a.action == "add" else "reset"), user=a.name,
              **({"second_factor": False} if a.no_totp else {}))
        out(f"{'added' if a.action == 'add' else 'reset'} {a.name}")
        return 0
    if a.command == "vendor":
        vendor(out=out)
        return 0
    if a.command == "cert":
        host, port = parse_listen(a.listen)
        made, _ = make_certificate(service_names(host, port, a.hostname)[0], renew=a.renew)
        out(f"{module('textout').home_short(made)}: SHA-256 {fingerprint(made)}")
        return 0
    if not load_users():
        first_login(out)
    totp_offered(out)
    try:
        serve(a.listen, a.hostname, a.cert, a.key, out)
    except OSError as exc:
        other = free_listen_offered(a.listen, exc)
        if other is None:
            raise
        serve(other, a.hostname, a.cert, a.key, out)
    return 0


def first_login(out):
    """`web serve` without a login: on a terminal asked once, made right here (its name, password and TOTP app as
    `web user add` asks them), and the service starts; elsewhere refused with the command for a run without a
    terminal (audit r3, C7: it named `web user add NAME` and ended)."""
    fixes = module("fixes")
    if not typing_possible() or fixes.answer("no login yet: add one now? [Y/n]") not in fixes.YES[:5]:
        raise ValueError("no login yet: sandbox-ai web user add NAME (without a terminal: sandbox-ai web user add "
                         "NAME --stdin, the password twice and the TOTP app's code on standard input)")
    name = input("Name (lowercase letters, digits, '_', '.' or '-'): ").strip()
    if not USER_NAME.fullmatch(name):
        raise ValueError("a user name is 1-32 lowercase letters, digits, '_', '.' or '-', starting with a letter")
    record = enrol(name, False, out)
    with users_locked() as current:
        current[name] = record
    audit("user-added", user=name)
    out(f"added {name}")


def main(argv=None):
    try:
        return cli(sys.argv[1:] if argv is None else argv)
    except ValueError as exc:
        print(f"sandbox-ai web: {printable(exc)}", file=sys.stderr)
        return 2
    except EOFError:  # (a question at the end of standard input: never a traceback)
        print("sandbox-ai web: standard input ended before the answer: run it in a terminal, or give --stdin with "
              "every line it asks for", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    except OSError as exc:
        if exc.errno in (errno.EADDRINUSE, errno.EACCES):
            listen = next((word for word in (sys.argv[1:] if argv is None else argv) if ":" in word), DEFAULT_LISTEN)
            why = "is in use (another service?)" if exc.errno == errno.EADDRINUSE else \
                "is not yours to listen on (a port below 1024 needs root)"
            print(f"sandbox-ai web: the address {printable(listen)} {why}: choose another with --listen "
                  "ADDRESS:PORT", file=sys.stderr)
            return 1
        raise
