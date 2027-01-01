# Part 2 of 3 of sandbox/sessions.py: not a module. sessions.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of sessions.py.


def start(a, argv):
    """Entry point for every interactive start (named a.start_name) and for `--session NAME`: a stopped session
    of that name restarts, else a new one begins (in a directory of its own: KEY)."""
    if a.session is None:
        key = new_key(a.start_name)
    else:
        try:
            key = resolve(a.session)
        except ValueError:
            key = new_key(a.session)
    created = not session_dir(key).exists()
    try:
        with session_lock(key, create=True):
            try:
                result = start_locked(a, argv, key)
            except BaseException:
                if created:
                    discard_unready(key)
                raise
    except Locked as exc:
        # Another command starts (or stops) it right now - the first Start's terminal, still waiting for an image or
        # a VPN: said with what is seen there, and on a terminal the same agent's session is attached once its
        # terminal is there (attach waits for it) instead of "try again in a moment" and an exit status of 1.
        return start_while_locked(a, key, exc)
    except BaseException:
        # A start that failed before anything was saved leaves no empty, unlisted directory behind.
        if created and not (session_dir(key) / "session.json").exists():
            shutil.rmtree(session_dir(key), ignore_errors=True)
        raise
    if created and not result and getattr(a, "preset_bridge", None):
        # The bridge its preset proposes: the new session is up, before this terminal attaches to it (asked here, made
        # on the human's yes; said as a command without a terminal). Never for a session that was there already.
        launcher().propose_preset_bridge(a, load(key).get("name") or key)
    # Attached after the lock is released: stop/pause from another terminal must work meanwhile.
    return result if result else attach_if_terminal(key)


def start_while_locked(a, key, locked):
    """A start of the session KEY while another command holds its lock (LOCKED: session_lock's refusal): a session
    of the same agent that runs in tmux is attached on a terminal (attach waits until its terminal is there);
    everything else is refused with what is seen there (busy_text) - or with LOCKED's own words while nothing can be
    read of it yet."""
    try:
        data = load(key)
        state = status(key, data)
    except (OSError, ValueError):
        raise locked from None
    shown = launcher().printable(display(key, data))
    if state == "running" and data.get("agent") == a.agent and not foreground(data) and \
            sys.stdin.isatty() and sys.stdout.isatty():
        print(f"agent-sandbox: session {shown} is being started by another command: attaching to it (it keeps the "
              "options it was started with)", file=sys.stderr)
        return attach(key)
    if state == "stopped":
        raise locked from None
    raise ValueError(f"{busy_text(key, data, state, a.agent)}. Another command is starting or stopping it right now; "
                     "try again in a moment") from None


def discard_unready(key):
    """A new session whose first start failed before it ever ran (its supervisor ended before the terminal was
    ready): removed again, so that the same start can simply be repeated - with other options too - instead of a
    stopped session of that name that `--session NAME` or `resume` would start again with the options that failed
    (its history stays). A session that ran once, or still runs, stays. The data volumes its supervisor's run made
    (ARTEX's, kept with the session by default; a --service's keep=yes) go with it: its key is free again, and the
    next session that gets it must not find them."""
    try:
        data = load(key)
    except (OSError, ValueError):
        return False
    if data.get("ready") or status(key, data) != "stopped":
        return False
    LOG.info("session", f"{display(key, data)}: not kept, its first start failed")
    # ARTEX's data it made itself (OWNER_LABEL: never one an earlier session of that key left) goes too; one that
    # cannot be listed stays (sandbox-ai artex data list shows it, and no new session takes it over).
    own = [entry["volume"] for entry in artex_volumes_of(key)
           if entry.get("owner") is not None and entry.get("owner") == data.get("volume_id")]
    remove_session_dir(key)
    forget_service_volumes(key, delete=own)
    print(f"agent-sandbox: {launcher().printable(display(key, data))} was not kept: its first start failed (repeat "
          "the start once the reason is fixed)", file=sys.stderr)
    return True


def check_start_folder(name, data, read=None, terminal=None):
    """The folder the kept start NAME was started in (its cwd: its relative paths and project file are read from
    there) is there: else a ValueError that says which and what to do - not "[Errno 2] No such file or directory"."""
    folder = data.get("cwd")
    if not isinstance(folder, str) or Path(folder).is_dir():
        return
    shown, path = launcher().printable(display(name, data)), launcher().printable(folder)
    fixes = launcher().FIXES
    if (fixes.on_terminal() if terminal is None else terminal) and fixes.answer(
            f"{shown} was started in {path}, which is not there any more (moved or deleted?): make it again, empty, "
            "and go on? [y/N]", read) in fixes.YES[1:5]:
        # (asked once, No first - an empty folder is not the project it was; dead-end audit sweep, S33)
        Path(folder).mkdir(parents=True, exist_ok=True)
        return
    raise ValueError(f"{shown} was started in {path}, which is not there any more (moved or deleted?): put it back "
                     f"(or make it again, empty: mkdir -p {shlex.quote(path)}), then: sandbox-ai resume {shown}; or "
                     f"remove the start: sandbox-ai delete {shown} --yes")


def check_servers(name, data, last_config=False, read=None, terminal=None, run_command=None):
    """The MCP servers the session's saved options name (--mcp) are defined here, as its next start will look for
    them (its project file included - as its last start read it with LAST_CONFIG): else a ValueError that names the
    missing ones and how to resume without them - before anything starts, instead of a supervisor that fails with
    "Unknown MCP server" in its log. On a terminal it is not left at that (dead-end round 9, slice 2): what adds them
    from the catalogs (the start's own fixes, launcher.mcp_fixes) is asked about and done, else - No first, it starts
    without a tool it had - whether to resume it without them: they are dropped from DATA's options, which its start
    keeps (resume --drop-option). READ, TERMINAL, RUN_COMMAND: for tests."""
    a, document = effective(data, name) if last_config else effective(data)
    if a is None or not a.mcp:
        return  # the launcher reports what cannot be read
    l = launcher()
    servers = l.load_mcp_module().definitions(document)
    missing = [server for server in dict.fromkeys(a.mcp) if server not in servers]
    if not missing:
        return
    a.project_document = document
    shown = l.printable(display(name, data))
    drops = " ".join(f"--drop-option mcp={l.printable(server)}" for server in missing)
    message = (f"{shown} cannot start: its saved options name MCP servers that are not defined on this machine. "
               f"{l.unknown_mcp_message(a, missing, servers)}")
    fixes = l.FIXES
    if fixes.on_terminal() if terminal is None else terminal:
        items = [item for item in l.mcp_fixes(a, l.load_mcp_module(), missing) if item.get("commands")]
        if items:
            with contextlib.suppress(ValueError):  # (declined or failed: the choice below, then the refusal)
                fixes.resolve(message, items, terminal=True, read=read, printable=l.printable,
                              about=f"the session {shown}", again="resume it", flag=None,
                              **({"run_command": run_command} if run_command else {}))
            servers = l.load_mcp_module().definitions(document)
            missing = [server for server in missing if server not in servers]
            if not missing:
                return
        if fixes.choice_asked(f"{shown}: resume it without {', '.join(map(l.printable, missing))} (dropped from its "
                              "saved options)", read=read, terminal=True):
            data["options"], _ = changed_options({**data, "name": display(name, data)}, (),
                                                 [f"mcp={server}" for server in missing])
            return
    raise ValueError(f"{message}. Resume it without them: sandbox-ai resume {shown} {drops}")


def start_locked(a, argv, key=None):
    name = key or a.session
    directory = session_dir(name)
    if (directory / "session.json").exists() and a.session is None:
        # Taken between the check of the name and now (another start of the same name).
        raise ValueError(f"The name {launcher().printable(a.start_name)} was taken meanwhile; choose another")
    if (directory / "session.json").exists():
        data = load(name)
        state = status(name, data)
        LOG.info("session", f"{display(name, data)}: start asked while it is {state}")
        if state == "orphaned":
            stop_orphaned(name, data)  # asked to start it again: its pod first (said), then as any stopped one
            data, state = load(name), status(name, load(name))
        shown = launcher().printable(display(name, data))
        terminal = terminal_state(name, data) if state == "running" else (None, "")
        if state == "running" and terminal[0] == "ended" and data.get("agent") == a.agent and not foreground(data):
            # Listed as running without an agent: its tmux session has ended (the agent and its shell window) while
            # its supervisor still runs. There is nothing to attach to and it does not end by itself - a start of
            # that name used to "attach" to it and end in "has no agent any more". Stopped (its state is kept), then
            # started again as any stopped session.
            print(f"agent-sandbox: session {shown} runs without an agent ({ended_why(tmux_ended(name) or {})}; "
                  f"{seen_text(name, data, state, terminal)}): it is stopped and started again", file=sys.stderr)
            stop_locked(name, 30, f"a new start of {display(name, data)} (it ran without an agent)")
            data = load(name)
            state = status(name, data)
            terminal = terminal_state(name, data) if state == "running" else (None, "")
        if state == "running" and data.get("agent") == a.agent and not foreground(data) and \
                terminal[0] != "missing" and sys.stdin.isatty() and sys.stdout.isatty():
            # Started again while it runs (the app's Start with the name of a running session, a second terminal):
            # its terminal is opened instead of an error and an exit status of 1 - start() attaches once the lock
            # is released. A script (no terminal) still gets the error.
            print(f"agent-sandbox: session {shown} runs already: attaching to it (it keeps the options it was "
                  "started with)", file=sys.stderr)
            return 0
        if state == "paused" and data.get("agent") == a.agent and not foreground(data) and \
                resume_asked(f"Session {shown} is paused", "attach", directory=session_dir(name)):
            # (a start under the name of its own paused session: continued after one question - start() attaches; a
            # canary's pause: that question named it, No first - fixes.canary_gate)
            return resume_locked(name, canary=True)[0]
        if data.get("agent") == a.agent and not foreground(data) and (
                state == "orphaned" or state == "running" and terminal[0] == "missing") and stop_asked(
                f"Session {shown} is " + ("orphaned (its supervisor is gone while its pod still runs)"
                                          if state == "orphaned" else "running without a terminal to attach to")):
            # (only a stop and a new start give it a terminal again: asked once, done here - audit r3, C8)
            stop_locked(name, 30, f"a new start of {display(name, data)} (it was {state} without a terminal)")
            data = load(name)
            state = status(name, data)
            terminal = terminal_state(name, data) if state == "running" else (None, "")
        if state != "stopped":
            raise ValueError(busy_text(name, data, state, a.agent, terminal))
        transfer_refused(name, data, "started")  # (its copy or move reads its state: R3-1)
        if data["agent"] != a.agent:
            raise ValueError(f"Session {shown} belongs to {data['agent']}, not {a.agent}")
        options, agent_args = split_argv(argv)
        if (options and options != data["options"]) or agent_args:
            # A restart reuses the saved options and continues the last conversation.
            ignored = (options if options != data["options"] else []) + (["--", *agent_args] if agent_args else [])
            given = launcher().printable(shlex.join(ignored))
            print(f"agent-sandbox: warning: session {shown} keeps the options it was created with "
                  f"({launcher().printable(shlex.join(data['options'])) or 'none'}); ignored now: {given or 'none'}. "
                  f"Use a new session name for other options, or change its own: sandbox-ai resume {shown} "
                  "OPTIONS (it continues its conversation with them).", file=sys.stderr)
        # (it ended or was stopped with a canary's pause on it: as resume_locked asks)
        answered_canary = canary_gate(name, "start it again")
        print(f"agent-sandbox: resuming stopped session {shown} with its saved options", file=sys.stderr)
        check_start_folder(name, data)
        check_servers(name, data)
        review_home(name, data)
        if answered_canary:
            canary_answered(name)
        document = getattr(a, "project_document", None) or {}
        return launch(name, data, restart_args(data, document.get("agent_args", []), bool(a.binary)), a)
    options, agent_args = split_argv(argv)
    # A HOME folder of yours (--state-dir, the command line's or the project file's): it is the session's HOME, kept
    # in its options as an absolute path (its resumes use it, whatever the project file says by then), and the
    # session keeps none of its own beside it (a HOME of its own would be given last, and win).
    home = getattr(a, "state_dir", None)
    if home:
        home = str(Path(os.path.normpath(Path(home).expanduser().absolute())))
        options = [*drop_option(options, "--state-dir"), "--state-dir", home]
    keep = not home and (a.session is not None or bool(getattr(a, "keep_home", False)))
    for path in (directory, *([directory / "home"] if keep else []), directory / "tmux"):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.chmod(0o700)
    data = {"agent": a.agent, "options": options, "agent_args": agent_args, "backend": a.backend,
            "podman_url": a.podman_url, "cwd": os.getcwd(), "created": now(), "volume_id": volume_id(),
            # A remote /work (sshfs://): its source, not the mount point of a run
            "workspace": (getattr(a, "remote_given", None) or {}).get(a.workspace, a.workspace),
            "cwd_project": getattr(a, "cwd_project", None),
            "ready": False, "name": a.session if a.session is not None else a.start_name,
            "project": launcher().project_label(a), "keep": keep or bool(home), "mode": "tmux",
            # Your own HOME folder (review 2026-12-02 r3-1): the session is kept all the same, its resumes use it
            **({"own_home": home} if home else {})}
    claim_name(name, data["name"], data)  # refused if a start of the same name saved its own meanwhile
    LOG.info("session", f"{data['name']}: a new session of {a.agent} in {directory}")
    return launch(name, data, agent_args, a, event="start")


def terminal_words(terminal):
    """TERMINAL (terminal_state's pair, (None, "") for a session that does not run) in words."""
    word, detail = terminal
    return {"ready": "its terminal is there",
            "starting": "it is still starting, its terminal is not there yet" + (f" (at: {detail})" if detail else ""),
            "missing": "it has no terminal to attach to (its start made none)",
            "ended": "its tmux session has ended, its agent with it"}.get(word, "")


def seen_text(name, data, state, terminal=None):
    """What sandbox-ai saw of the session NAME (DATA: its session.json) that is STATE, in one line: whose it is, how
    it runs (in tmux or in the foreground), its supervisor's PID and that it runs, and how far its terminal is
    (TERMINAL: terminal_state's pair; read here when None). What a refused start and `session status` say - never
    only "is running"."""
    if terminal is None:
        terminal = terminal_state(name, data) if state == "running" else (None, "")
    fore = foreground(data)
    who = "launcher" if fore else "supervisor"
    pid = data.get("pid") if isinstance(data.get("pid"), int) else None
    parts = [f"a session of {printable(str(data.get('agent')))}",
             "in the foreground of its own terminal or script (no tmux)" if fore else "in tmux"]
    if state in ("running", "paused"):
        parts.append(f"its {who} (PID {pid}) runs" + (", paused" if state == "paused" else ""))
    elif state == "orphaned":
        parts.append(f"its {who} is gone, its pod still runs")
    else:
        parts.append(f"its {who} does not run")
    if state == "running" and not fore and terminal_words(terminal):
        parts.append(terminal_words(terminal))
    return ", ".join(parts)


def busy_text(name, data, state, agent, terminal=None):
    """Why a start of AGENT under the name of the session NAME, which is STATE (not stopped), is refused: what
    sandbox-ai saw there (seen_text) and what helps - attach, continue, stop it, or another name. Before, every case
    said "is running; attach with: sandbox-ai attach NAME": also for a session of another agent, and for one in
    the foreground or without a terminal, where that attach is refused too."""
    if terminal is None:
        terminal = terminal_state(name, data) if state == "running" else (None, "")
    shown = launcher().printable(display(name, data))
    saw = f" (seen: {seen_text(name, data, state, terminal)})"
    other = "start under another name (--session NAME)"
    theirs = launcher().printable(str(data.get("agent")))
    if state == "paused":
        return (f"Session {shown} is paused; continue it with: sandbox-ai resume {shown}"
                + (f" - it is a session of {theirs}, not {agent}: for {agent}, {other}" if theirs != agent else "")
                + saw)
    if state == "orphaned":
        return (f"Session {shown} is orphaned: its supervisor is gone while its pod still runs; stop it: sandbox-ai "
                f"stop {shown}, then start it again" + saw)
    if foreground(data):
        return (f"Session {shown} is {state} in the foreground of another terminal or script (a task, no terminal, "
                f"or --no-tmux): there is no terminal to attach to; it ends with its task, or stop it: sandbox-ai "
                f"stop {shown}, or {other}" + saw)
    if theirs != agent:
        return (f"Session {shown} is {state} with {theirs}, not {agent}; attach with: sandbox-ai attach {shown}, stop "
                f"it first: sandbox-ai stop {shown}, or {other}" + saw)
    if terminal[0] == "missing":
        return (f"Session {shown} is {state} without a terminal to attach to; stop it: sandbox-ai stop {shown}, then "
                f"start it again" + saw + (f". The end of its log:\n{terminal[1]}" if terminal[1] else ""))
    return (f"Session {shown} is {state}; attach with: sandbox-ai attach {shown} (this start has no terminal to "
            "attach it to)" + saw)


def details(name, data=None, probe=True):
    """What a start of the session NAME would meet, for `session status NAME --json` and the app's check before a
    start: {"name", "id", "agent", "state", "foreground", "supervisor": {"pid", "alive"}, "terminal" (terminal_state:
    ready, starting, missing, ended; None when it does not run), "terminal_log" or "terminal_step", "relay" (PROBE:
    whether its terminal relay answers a connection; None when not asked or not running in tmux), "pod", "pod_live"
    (PROBE: Podman's word, None when it gave none), "run", "started", "created", "workspace", "home" (kept, own - a folder
    of yours - or discarded), "login" (its HOME holds its agent's login file: a start of it needs no other), "attachable",
    "attach_why" (starts.attach_why's word), "ended" (why its tmux session ended, in words), "seen" (seen_text)}."""
    data = load(name) if data is None else data
    state = status(name, data)
    fore = foreground(data)
    terminal = terminal_state(name, data) if state == "running" else (None, "")
    ended = tmux_ended(name) if state == "running" and not fore else None
    pod = data.get("pod") if isinstance(data.get("pod"), str) else None
    relay = pod_live = None
    if probe and state == "running" and not fore:
        relay = terminal_listening(name, data) if terminal[0] in ("ready", "ended") else False
    if probe and pod and data.get("backend") == "podman" and state in ("running", "paused", "orphaned"):
        url = data.get("podman_url") if isinstance(data.get("podman_url"), str) else None
        with contextlib.suppress(Exception):  # (Podman's own trouble is no answer: None)
            pod_live = liveness().pod_live(pod, url)
    login = False
    target = auth_target(data.get("agent"))
    if target and keeps_home(data):
        with contextlib.suppress(OSError):
            path = home_dir(name, data) / target
            login = path.is_file() and not path.is_symlink() and path.stat().st_size > 0
    entry = {"kind": "run" if fore else "session", "state": state,
             "attachable": state in ("running", "orphaned") and not fore and terminal[0] not in ("missing", "ended"),
             **({"terminal": terminal[0]} if state == "running" else {})}
    started = data.get("started")
    at_limit = []  # what it keeps working at the limit of (load_watch.py through the monitor's live record)
    if state in ("running", "paused") and isinstance(data.get("run"), str):
        with contextlib.suppress(Exception):  # (no monitor record read: its status says no warning)
            at_limit = starts().module("monitor").load_of(data["run"])
    return {"name": display(name, data), "id": name, "agent": data.get("agent"), "state": state, "foreground": fore,
            "load": at_limit,
            "supervisor": {"pid": data.get("pid") if isinstance(data.get("pid"), int) else None,
                           "alive": state in ("running", "paused")},
            "terminal": terminal[0],
            **({"terminal_log": terminal[1]} if terminal[0] in ("missing", "ended") else {}),
            **({"terminal_step": terminal[1]} if terminal[0] == "starting" and terminal[1] else {}),
            "relay": relay, "pod": pod, "pod_live": pod_live,
            "run": data.get("run") if isinstance(data.get("run"), str) else None,
            "started": started if isinstance(started, str) else None, "created": data.get("created"),
            "workspace": data.get("workspace"), "home": "own" if own_home(data) else "kept" if keeps_home(data) else "discarded", "login": login,
            "attachable": entry["attachable"], "attach_why": starts().attach_why(entry),
            "ended": ended_why(ended) if ended else None, "seen": seen_text(name, data, state, terminal)}


def show_status(name, as_json=False, out=print):
    """`sandbox-ai session status NAME [--json]`: what is there under that name right now (details)."""
    found = details(name)
    if as_json:
        out(json.dumps(found, indent=2))
        return 0
    t = textout()
    # (its name and state as the heading, its facts as aligned fields - before: "NAME: STATE - SEEN" and prose lines;
    # printable: this module's, the launcher's own - tests/test_performance_cli.py keeps both the same)
    out(t.style(printable(found["name"]), "accent") + "  " + t.state(str(found["state"])))
    fields = [("seen", printable(found["seen"])),
              ("attach", "sandbox-ai attach " + printable(found["name"]) if found["attachable"] else
               t.style(f"no ({found['attach_why']})", "muted"))]
    if found["relay"] is False and found["terminal"] == "ready":
        fields.append(("terminal", t.style("its relay does not answer a connection", "warn")))
    if found["pod_live"] is False and found["state"] in ("running", "paused"):
        fields.append(("pod", t.style(f"Podman lists no running container of {printable(str(found['pod']))}",
                                      "warn")))
    if found["ended"]:
        fields.append(("ended", found["ended"]))
    words = {"memory": "memory", "swap": "swap", "cpu": "CPU"}
    for item in found.get("load") or []:  # (80 % or more of a limit for most of the last 10 minutes; 95 %: red)
        argv = item.get("argv") if isinstance(item.get("argv"), list) and (len(item["argv"]) == 4 or len(
            item["argv"]) == 5 and item["argv"][4] == "--keep") else None  # (--keep: a kept start's, 0.2.92)
        fields.append(("at limit", t.style(f"{words.get(item.get('resource'), '?')} {item.get('percent') or 0:.0f} %",
                                           "bad" if item.get("level") == "critical" else "warn")
                       + (f"; raise it: sandbox-ai limits {printable(found['name'])} {printable(argv[2])} "
                          f"{printable(argv[3])}" + (" --keep" if len(argv) == 5 else "") if argv else
                          "; run fewer things at once in it")))
    t.fields(fields, out=out)
    for key in ("terminal_log", "terminal_step"):
        if found.get(key):
            out(t.style(f"  {'the end of its log' if key == 'terminal_log' else 'at'}:", "bold"))
            out("    " + found[key].replace("\n", "\n    "))
    return 0


def textout():
    """textout.py, loaded once (the layout of every command's tables)."""
    loaded = globals().get("_textout_of_sessions")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout_of_sessions", HERE / "textout.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        globals()["_textout_of_sessions"] = loaded
    return loaded


def session_options(name, drop=(), dry_run=False, as_json=False, out=print):
    """`sandbox-ai session options NAME [--drop-option OPTION[=VALUE]]...`: the saved options of the session NAME
    (long forms, as resume reads them), and with DROP the options taken out of them - kept for its later starts, as
    `resume --drop-option` keeps them, but without starting it (DRY_RUN: only said). A running session runs on with
    what it has. What its project file sets is not among them. 0, or ValueError (nothing changed)."""
    key = resolve(name)
    with session_lock(key):
        data = load(key)
        state = status(key, data)
        shown = display(key, data)
        l = launcher()
        options = l.canonical_options(list(data["options"]))
        changes, written = [], False
        if drop:
            options, changes = changed_options({**data, "name": shown}, (), drop)
            if not dry_run:
                save(key, {**data, "options": options})
                written = True
        found = {"session": shown, "state": state, "options": options, "changes": changes, "saved": written}
    if as_json:
        out(json.dumps(found, indent=2))
        return 0
    t = textout()
    # (its name and state as the heading, its saved options one per line - before: all of them in one line)
    out(t.style(l.printable(shown), "accent") + "  " + t.state(str(state)) + "  " + t.style("saved options", "muted"))
    for option in grouped_options(options) or [t.style("none", "muted")]:
        out(f"  {l.printable(option)}")
    for line in changes:
        out(f"  {l.printable(line)}" + ("" if dry_run else ", kept for its later starts"))
    if drop and dry_run:
        out(t.style("  nothing was saved (--dry-run)", "muted"))
    elif written and state in ("running", "paused"):
        t.paragraph(f"{l.printable(shown)} is {state}: it runs on with what it has; its next start has the changed "
                    "options", out=out, indent=2)
    shadowed_warning(key, shown)
    return 0


def shadowed_warning(key, shown):
    """On standard error: what in the Claude session KEY's HOME, workspace or new shells wins over its login file - no
    option of its own, so its options alone would not show it (user 2026-12-30, l4mp3; auth review R5) -, with the
    command that takes it out. Nothing when nothing wins (or it is not read)."""
    found = []
    with contextlib.suppress(Exception):  # noqa: BLE001 - its login not read: its options are what was asked
        spec = importlib.util.spec_from_file_location("sandbox_ai_session_login_of_sessions", HERE / "session_login.py")
        sl = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sl)
        sl._modules["launcher"] = launcher()
        located = sl.inspect().locate(key)
        if located.get("agent") == "claude":
            found = sl.all_shadows(located, "claude")
    if found:
        what = ", ".join(dict.fromkeys(launcher().printable(sl.shadow_text(shadow)) for shadow in found[:4]))
        name = launcher().printable(shown)
        print(textout().message(f"warning: {what} wins over its login (no option of its): sandbox-ai login give {name} "
                                "--unshadow"), file=sys.stderr)


def grouped_options(options):
    """OPTIONS (long forms) as a person reads them: each option with its value on one line ("--allow-host x")."""
    found = []
    for value in options:
        if found and not str(value).startswith("-") and found[-1].startswith("--") and " " not in found[-1] and \
                "=" not in found[-1]:
            found[-1] += f" {value}"
        else:
            found.append(str(value))
    return found


def resume_asked(said, then, read=None, terminal=None, directory=None):
    """A command that needs a running session met one that is stopped or paused (SAID: "Session NAME is stopped
    (why)"): on a terminal asked once (fixes.resume_asked; with --fix not asked). True: resume it and go on. False without
    a terminal or declined: the refusal with `sandbox-ai resume NAME` stands (dead-end audit r2, C9)."""
    return launcher().FIXES.resume_asked(said, then, read=read, terminal=terminal,  # (the one question: fixes.py)
                                          directory=directory)


def stop_asked(said, read=None, terminal=None):
    """A start met its own session in a state only a stop and a new start leave (SAID: "Session NAME is orphaned",
    "... running without a terminal to attach to"): on a terminal asked once - "... stop it and start it again?
    [y/N]" (No first: a stop ends what still runs in it). False without a terminal or declined: the refusal with
    `sandbox-ai stop NAME` stands."""
    fixes = launcher().FIXES
    if not (fixes.on_terminal() if terminal is None else terminal):
        return False
    return fixes.answer(f"{said}: stop it and start it again? [y/N]", read) in fixes.YES[1:5]


def attach(name):
    data = load(name)
    state = status(name, data)
    shown = launcher().printable(display(name, data))
    if foreground(data) and state != "stopped":
        raise ValueError(f"{shown} runs without tmux (a task, no terminal, or --no-tmux): there is no terminal to "
                         f"attach to; it ends with its task, or with: sandbox-ai stop {shown}")
    if state == "orphaned":
        print(f"agent-sandbox: error: {shown} runs without its supervisor: its terminal is reached, but approvals, "
              f"net allow and workspace add are not; "
              f"{liveness().orphan_text(shown, orphan_end(name, data), orphan_cause(name, data))}", file=sys.stderr)
    elif state != "running":
        ended = tmux_ended(name) if state == "stopped" else None  # why its last run ended, when its guard said so
        said = f"Session {shown} is {state}" + (f" ({ended_why(ended)})" if ended else "")
        if state in ("stopped", "paused") and resume_asked(said, "attach", directory=session_dir(name)):
            # (asked once on this terminal: a stopped one starts again and is attached by its resume, a paused one
            # is thawed and attached here)
            result = resume(name, canary=True)  # (a canary's pause: resume_asked named it, and got a yes)
            return result if result or state == "stopped" else attach(name)
        if state == "paused":  # (the human's pause or a canary's: fixes.paused_refusal)
            raise launcher().FIXES.paused_refusal(session_dir(name), shown, "attach")
        raise ValueError(f"{said}; resume it with: sandbox-ai resume {shown}")
    ended = tmux_ended(name)
    if ended is not None and state == "running":  # its tmux session is gone: nothing to attach to
        if agentless_asked(name, data, ended, "attach"):  # (stopped and started again: its resume attaches)
            return resume(name, canary=True)
        raise ValueError(no_agent(name, data, ended))
    # Only terminal bytes cross: the tmux client runs inside the sandbox, so
    # nothing the agent's tmux server requests can execute on the host.
    tmux_options_now(name, data)
    activity_event(name, "attach")
    said = bytearray()  # the end of what came (tmux's last words: "no sessions" when its session is gone)
    try:
        for again in (False, True):
            try:
                if launcher().machine_record(data):
                    wait_for_machine_terminal(name, data, shown)
                    attach_machine(data)
                else:
                    socket_path = relay_socket(session_dir(name), data)
                    wait_for_terminal(name, data, socket_path, shown)
                    launcher().attach_client(str(socket_path), said=said)
                break
            except RuntimeError as exc:
                # Its relay's socket is there and nobody listens (or it went): the sandbox has ended - right after
                # its start too - while its supervisor still cleans up, listed as running. Said, never the errno.
                if getattr(exc, "relay_errno", None) not in (errno.ECONNREFUSED, errno.ENOENT) or again:
                    raise
                gone = relay_gone(name, data, shown)  # (None once its relay answers again: attached once more)
                if gone is not None:
                    return gone  # (started again when asked: its resume attached)
    finally:
        activity_event(name, "detach")
    return after_attach(name, bytes(said))


TMUX_OPTIONS_WAIT = 5  # seconds an attach waits for its session's tmux to take the options (tmux_options_now)


def tmux_options_now(name, data, runner=None):
    """Before an attach to the running session NAME (DATA): its tmux server takes the runtime's options again
    (runtime.TMUX_ATTACH_OPTIONS: the same each time) - a session started before an option was known gets it
    without a restart (0.2.88's: no Copy to the clipboard bar, the user 2026-12-28). Through the session's shell relay
    (`sandbox-ai shell NAME -- tmux ...`, nothing logged as a shell of the human's): inside the sandbox, nothing of it
    runs on the host. A relay that is not there (a start before 0.1.97), refuses or hangs: the attach goes on as
    before, said in launcher.log only. RUNNER: a Mac's podman exec (tests)."""
    l = launcher()
    command = ["tmux", *l.RUNTIME.TMUX_ATTACH_OPTIONS]
    try:
        if l.machine_record(data):
            (runner or subprocess.run)(
                l.machine_exec(data, ["--internal-shell-client", relay_inside(data, "shell"), "pipe", *command],
                               interactive=False),
                stdin=subprocess.DEVNULL, capture_output=True, timeout=TMUX_OPTIONS_WAIT, check=False)
            return
        socket_path = relay_socket(session_dir(name), data, "shell")
        if not os.path.lexists(socket_path):
            return
        failed = []

        def give():
            with open(os.devnull, "r+b") as null:
                try:
                    l.shell_client(str(socket_path), command, stdin=null.fileno(), stdout=null.fileno(),
                                   stderr=null.fileno())
                except (OSError, RuntimeError, ValueError) as exc:
                    failed.append(exc)
        giving = threading.Thread(target=give, daemon=True)  # (a relay that hangs keeps no attach waiting)
        giving.start()
        giving.join(TMUX_OPTIONS_WAIT)
        if failed or giving.is_alive():
            LOG.debug("session", f"{display(name, data)}: its tmux did not take the options again: "
                                 f"{failed[0] if failed else 'no answer'}")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        LOG.debug("session", f"{display(name, data)}: its tmux did not take the options again: {exc}")


RELAY_GONE_WAIT = ENDING_WAIT  # seconds an attach waits for the end of a session whose relay refused it


def agentless_asked(name, data, ended, then, said=None):
    """The running session NAME has no agent any more (its tmux session ENDED, its sandbox runs on): on a terminal
    asked once - Yes first, nothing of the agent runs any more; with --fix without asking - and stopped (its state
    kept), so that its resume starts it again and THEN goes on, as a start of that name does unasked. False without a
    terminal or declined: the refusal with its lines stands (dead-end round 9, slice 2)."""
    said = said or f"{launcher().printable(display(name, data))} has no agent any more ({ended_why(ended)})"
    if not launcher().FIXES.resume_asked(said, then, verb="stop it and start it again", directory=session_dir(name)):
        return False
    stop(name, 30, f"a new start of {display(name, data)} (it ran without an agent)", canary=True)
    return status(name, load(name)) == "stopped"


SHELL_AGAIN = object()  # relay_gone's word to shell(): the session was started again - its shell is opened anew


def started_for_shell(name):
    """The session NAME started again for a shell (its relay had gone; the human said yes): resumed without attaching
    - the shell is what was asked for -, as shell() resumes a stopped one. SHELL_AGAIN, or the resume's failed exit
    status (dead-end round R12)."""
    with session_lock(name):
        result, _ = resume_locked(name, canary=True)
    return result or SHELL_AGAIN


def relay_gone(name, data, shown, wait=None, clock=time.monotonic, sleep=time.sleep, kind="attach"):
    """The terminal relay of the running session NAME (DATA) refused the attach: its sandbox has ended - also right
    after its start (its guard failed once the relay's socket was published) - and its supervisor still cleans up
    (an MCP server each to let go: minutes with many). Waits for that end (RELAY_GONE_WAIT seconds at most, said
    once) and raises ValueError with what became of it - error first: that it ended and why, its last words (the
    end of its log), what to do. Returns when the relay answers again (the caller attaches once more). KIND: the
    relay that refused (attach, shell: `sandbox-ai shell`)."""
    wait = RELAY_GONE_WAIT if wait is None else wait
    listening = (lambda: machine_relay_listening(data)) if launcher().machine_record(data) else \
        (lambda: relay_listening(relay_socket(session_dir(name), data, kind)))
    deadline = clock() + wait
    told = False
    seen = log_tail(session_dir(name))  # (kept: a first start that failed is removed with its log as it ends)
    while alive(name, data) and tmux_ended(name) is None:
        if listening():
            return
        seen = log_tail(session_dir(name)) or seen
        if clock() >= deadline:
            tail = log_tail(session_dir(name))
            # (stopped and started again when asked - its resume attaches; dead-end round 9, slice 2)
            if kind == "attach" and agentless_asked(name, data, None, "attach", said=f"{shown} has no terminal ("
                                                    "its sandbox has ended or hangs, its supervisor still runs)"):
                return resume(name, canary=True)
            if kind == "shell" and agentless_asked(name, data, None, "open the shell", said=f"{shown} has no "
                                                   "terminal (its sandbox has ended or hangs, its supervisor still "
                                                   "runs)"):
                return started_for_shell(name)
            raise ValueError(f"{shown} has no terminal: its sandbox has ended or hangs, its supervisor still runs"
                             + (f". Its last words:\n{tail}\n" if tail else ". ")
                             + f"End it: sandbox-ai stop {shown}; then: sandbox-ai resume {shown}")
        if not told:
            print(f"agent-sandbox: {shown}: its terminal is gone; waiting for the end of its sandbox…",
                  file=sys.stderr, flush=True)
            told = True
        sleep(READY_PROBE_POLL)
    ended = tmux_ended(name)
    if ended is not None and alive(name, data):
        if kind == "attach" and agentless_asked(name, data, ended, "attach"):
            return resume(name, canary=True)
        raise ValueError(no_agent(name, data, ended))
    result = exit_status(name, data)
    tail = log_tail(session_dir(name)) or seen
    why = ended_why(ended) if ended else (f"exit status {result}" if result is not None else "")
    if kind == "attach" and resume_asked(f"{shown} has ended" + (f" ({why})" if why else ""), "attach",
                                         directory=session_dir(name)):
        return resume(name, canary=True)
    if kind == "shell" and keeps_home(data) and resume_asked(f"{shown} has ended" + (f" ({why})" if why else ""),
                                                             "open the shell", directory=session_dir(name)):
        return started_for_shell(name)
    raise ValueError(f"{shown} has ended" + (f" ({why})" if why else "")
                     + (f". Its last words:\n{tail}\n" if tail else ". ")
                     + f"Start it again: sandbox-ai resume {shown}")


def wait_for_terminal(name, data, socket_path, shown, timeout=READY_TIMEOUT, clock=time.monotonic,
                      sleep=time.sleep, ready=None):
    """Until SOCKET_PATH, the terminal relay of the running session NAME, is there: a session still starting (its
    image built, its MCP servers or VPN coming up) is running before its terminal is - attaching then said "relay
    not reachable: No such file or directory" although the session list said running. Waits while its supervisor
    runs, saying so once - as long as its start goes on (start_watch: a start through Tor takes minutes), TIMEOUT
    seconds at least; a supervisor that ended meanwhile is said with the end of its log. READY: whether the relay
    answers (a Mac: its socket is in podman machine's VM, probed there; None: SOCKET_PATH is there)."""
    ready = ready or socket_path.exists
    if ready():
        return
    if socket_path is not None and (session_dir(name) / START_DONE).exists():
        # Its start is over (its terminal was ready once): a relay gone now is no start to wait for - its sandbox
        # ends, or its relay went (relay_gone says which), never "still starting" for READY_TIMEOUT (weekly review
        # 2026-12-27, B22; a Mac's wait_for_machine_terminal knew START_DONE, this machine's did not).
        raise launcher().RUNTIME.RelayUnreachable(f"the terminal relay of {shown} is gone", errno.ENOENT)
    print(f"agent-sandbox: {shown} is still starting; waiting for its terminal (as long as its start goes on)…",
          file=sys.stderr, flush=True)
    deadline = clock() + timeout
    try:
        cap = start_cap(effective(data)[0], timeout)
    except Exception:  # noqa: BLE001 - (a session whose options no longer parse: its start says why)
        cap = None
    watch = start_watch(session_dir(name), clock, cap)
    seen = ""  # (kept: a first start that failed is removed with its log as it ends)
    while not ready():
        watch.look()
        seen = log_tail(session_dir(name)) or seen
        if not alive(name, data):
            log = log_tail(session_dir(name)) or seen
            raise RuntimeError(f"Session {shown} ended while it started" + (f":\n{log}" if log else ""))
        over = watch.over(clock() > deadline)
        if over:
            raise RuntimeError(f"Session {shown} has no terminal after {int(watch.waited())} s: {watch.why(over)}; "
                               f"see {session_dir(name) / 'supervisor.log'}")
        sleep(READY_PROBE_POLL)


def wait_for_machine_terminal(name, data, shown):
    """macOS: wait_for_terminal for the relay in podman machine's VM - a session still starting (its image, MCP
    servers or Tor coming up) is listed running before its container is there: attaching then printed podman's "no
    container with name or ID" and that its terminal was gone. Once its start is over (START_DONE) nothing is probed:
    a relay that refuses then is relay_gone's."""
    if (session_dir(name) / START_DONE).exists():
        return
    wait_for_terminal(name, data, None, shown, ready=lambda: machine_relay_listening(data))


TERMINAL_PATIENCE = START_IDLE  # seconds a start without its terminal may say nothing before it counts as having none


def terminal_state(name, data, clock=time.time):
    """Whether the running session NAME (DATA: its session.json) has its terminal: ("ready", "") once its terminal
    relay is there; ("starting", "") while its start goes on - it began less than READY_TIMEOUT ago, or its supervisor
    wrote to supervisor.log within TERMINAL_PATIENCE seconds (an image built, MCP servers, a VPN coming up); else
    ("missing", TAIL): it runs without a terminal to attach to, TAIL the last lines of its supervisor.log (starting:
    the step it is at, start_step); ("ended", TAIL): its tmux session has ended - the agent and its shell window -
    while its sandbox still runs (tmux_ended). Files only
    (never Podman, never a process); on a Mac (the relay in podman machine's VM) and for a start in the foreground:
    ("ready", "")."""
    if foreground(data) or (sys.platform == "darwin" and data.get("backend") == "podman"
                            and not data.get("podman_url")):
        return "ready", ""
    directory = session_dir(name)
    if tmux_ended(name) is not None:  # its tmux session is gone, its sandbox not (yet): no agent, nothing to attach
        return "ended", log_tail(directory)
    if relay_socket(directory, data).exists():
        return "ready", ""
    now_ = clock()
    try:
        began = utc_seconds(str(data.get("started") or ""))
    except (TypeError, ValueError, OverflowError):
        began = 0
    try:
        said = (directory / "supervisor.log").stat().st_mtime
    except OSError:
        said = 0
    if now_ - began < READY_TIMEOUT or now_ - said < TERMINAL_PATIENCE:
        step = start_step(directory)
        LOG.changed(("terminal", name), ("starting", step), "session",
                    f"{display(name, data)}: still starting, no terminal yet (began {now_ - began:.0f} s ago, its "
                    f"supervisor last wrote {now_ - said:.0f} s ago)" + (f"; at: {step}" if step else ""), "DEBUG")
        return "starting", step
    tail = log_tail(directory)
    LOG.changed(("terminal", name), "missing", "session",
                f"{display(name, data)}: runs without a terminal to attach to (began {now_ - began:.0f} s ago, its "
                f"supervisor silent for {now_ - said:.0f} s); the end of its supervisor.log: {LOG.tail(tail)}",
                "WARNING")
    return "missing", tail


def start_step(directory):
    """The step a session's start is at: the last of its supervisor's progress lines (progress.PHASES) in its
    supervisor.log, without the prefix; "" when none was said yet."""
    found = ""
    for line in log_tail(directory, lines=40).splitlines():
        text = line[len("agent-sandbox: "):] if line.startswith("agent-sandbox: ") else ""
        if text and progress_module().phase_of(text):
            found = text
    return found[:200]


def utc_seconds(text):
    """Seconds since the epoch of TEXT (YYYY-MM-DDTHH:MM:SSZ, as now() writes it), else ValueError - without the
    calendar module (sandbox-ai list, which the app polls, loads nothing heavy: test_performance_cli)."""
    found = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})Z", text)  # (time.strptime loads it)
    if not found:
        raise ValueError(f"not a time: {text!r}")
    year, month, day, hour, minute, second = map(int, found.groups())
    if not (1 <= month <= 12 and 1 <= day <= 31 and hour < 24 and minute < 60 and second < 62):
        raise ValueError(f"not a time: {text!r}")
    year -= month <= 2
    era = year // 400
    of_era = year - era * 400
    of_year = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    days = era * 146097 + of_era * 365 + of_era // 4 - of_era // 100 + of_year - 719468
    return days * 86400 + hour * 3600 + minute * 60 + second


def log_tail(directory, lines=8, limit=2000):
    """The last LINES lines of DIRECTORY's supervisor.log (printable, at most LIMIT characters), "" when there is none."""
    try:
        with open(directory / "supervisor.log", "rb") as log:
            log.seek(0, os.SEEK_END)
            log.seek(max(0, log.tell() - 16384))
            text = log.read().decode(errors="replace")
    except OSError:
        return ""
    kept = [printable(line.rstrip()) for line in text.splitlines() if line.strip()][-lines:]
    return "\n".join(kept)[-limit:]


PODMAN_EXEC_FAILED = 125  # podman exec's own failure (no such container: the sandbox has ended)


def attach_machine(data, runner=None):
    """macOS: attach this terminal to the session's relay in podman machine's VM: the same dumb byte pipe as on
    Linux (runtime.attach_client), run in the container by podman exec, which carries the keys, the screen and the
    window size. Nothing of the sandbox runs on the Mac."""
    tty = sys.stdin.isatty() and sys.stdout.isatty()
    command = launcher().machine_exec(data, ["--internal-attach-client", relay_inside(data)], tty=tty)
    try:
        done = (runner or subprocess.run)(command, check=False)
    except OSError as exc:
        raise RuntimeError(f"Session terminal relay not reachable: podman exec did not run ({exc.strerror or exc})") \
            from None
    runtime = launcher().RUNTIME
    # Nobody listens on its relay, or its container is gone (podman exec: 125, "no container with name or ID": the
    # sandbox ended while its supervisor still cleans up): attach says what became of it.
    if done.returncode == runtime.ATTACH_UNREACHABLE or (
            done.returncode == PODMAN_EXEC_FAILED and not machine_relay_listening(data, runner=runner)):
        raise runtime.RelayUnreachable("Session terminal relay not reachable in podman machine", errno.ECONNREFUSED)
    if done.returncode != 0:
        raise RuntimeError(f"Session terminal relay not reachable through podman machine (podman exec: status "
                           f"{done.returncode})")
    return 0


def shell(name, command=(), tty=None):
    """`sandbox-ai shell NAME [-- COMMAND ...]`: a shell (or COMMAND) of the human in the running session NAME, under
    exactly the rules of the agent: the sandbox's shell relay starts it inside the agent's confinement (runtime.py
    relay_shell: its user, /work, environment, firewall, proxy and CA, no capability, its mounts only). Nothing of the
    sandbox runs on the host: only bytes and the exit status cross, which is returned. TTY: a terminal there (None:
    when this one has one, stdin and stdout)."""
    data = load(name)
    state = status(name, data)
    l = launcher()
    shown = l.printable(display(name, data))
    if foreground(data) and state != "stopped":
        raise ValueError(f"{shown} runs without tmux (a task, no terminal, or --no-tmux): it has no shell relay to "
                         f"open a shell through; it ends with its task, or with: sandbox-ai stop {shown}")
    if state == "orphaned":
        print(f"agent-sandbox: error: {shown} runs without its supervisor: a shell is opened, but approvals, net "
              f"allow and workspace add are not reached; {liveness().orphan_text(shown, orphan_end(name, data), orphan_cause(name, data))}",
              file=sys.stderr)
    elif state != "running":
        if state in ("stopped", "paused") and resume_asked(f"Session {shown} is {state}", "open the shell",
                                                                directory=session_dir(name)):
            with session_lock(name):  # (resumed without attaching: the shell is what was asked for)
                result, _ = resume_locked(name, canary=True)  # (a canary's pause: named in the question above)
            if result:
                return result
            data = load(name)
            state = status(name, data)
        if state == "paused":  # (the human's pause or a canary's: fixes.paused_refusal)
            raise l.FIXES.paused_refusal(session_dir(name), shown, "open the shell")
        if state != "running":
            raise ValueError(f"Session {shown} is {state}; resume it with: sandbox-ai resume {shown}")
    tty = (sys.stdin.isatty() and sys.stdout.isatty()) if tty is None else bool(tty)
    command = [str(word) for word in command]
    machine = l.machine_record(data)
    directory = session_dir(name) / "tmux"
    # (a Mac: the sockets are in podman machine's VM, so the session's record says whether its start made the relay;
    # a start with sealed relays always has it)
    if (not data.get("shell_relay") if machine or sealed_relays(data) else
            not os.path.lexists(directory / "shell.sock") and os.path.lexists(directory / "attach.sock")):
        raise ValueError(f"{shown} was started by a sandbox-ai before 0.1.97, whose sandbox has no shell relay: "
                         f"use its tmux window \"shell\" (sandbox-ai attach {shown}, then Ctrl-b 1), or restart it "
                         f"to get one: sandbox-ai resume {shown} --restart")
    activity_event(name, "shell", command=command)
    result = None
    try:
        for again in (False, True):
            try:
                if machine:
                    wait_for_machine_terminal(name, data, shown)  # (a session still starting)
                    result = shell_machine(data, command, tty)
                else:
                    paused = session_dir(name) / "paused"
                    socket_path = relay_socket(session_dir(name), data, "shell")
                    wait_for_terminal(name, data, socket_path, shown)  # (a session still starting: its relay comes)
                    result = l.shell_client(
                        str(socket_path), command, tty=tty,
                        watch=lambda: f"agent-sandbox: {shown} is paused: this shell waits until it is resumed "
                                      f"(sandbox-ai resume {shown}, in another terminal)" if paused.exists() else None)
                break
            except RuntimeError as exc:  # its relay refused (the sandbox ended): said as attach says it, no errno
                if getattr(exc, "relay_errno", None) not in (errno.ECONNREFUSED, errno.ENOENT) or again:
                    raise
                gone = relay_gone(name, data, shown, kind="shell")
                if gone is SHELL_AGAIN:  # (started again after one question: its new relay)
                    return shell(name, command, tty)
                if gone is not None:
                    return gone
    finally:
        activity_event(name, "shell-end", status=result)
    if result == l.RUNTIME.SHELL_NO_STATUS and not machine:
        print(f"agent-sandbox: the shell in {shown} ended without its exit status (the sandbox ended, or its shell "
              "relay went)", file=sys.stderr)
    return result


def shell_machine(data, command, tty, runner=None):
    """macOS: the shell's client (runtime.shell_client) in the container through podman exec, which carries the keys,
    the screen and the exit status: the relay's socket is in podman machine's VM. Only runtime.py's client runs
    there; what the shell runs is started by the relay, inside the sandbox's confinement. The exit status."""
    l = launcher()
    exec_command = l.machine_exec(data, ["--internal-shell-client", relay_inside(data, "shell"),
                                         "tty" if tty else "pipe",
                                         *command], tty=tty)
    try:
        done = (runner or subprocess.run)(exec_command, check=False)
    except OSError as exc:
        raise RuntimeError(f"Sandbox shell relay not reachable: podman exec did not run ({exc.strerror or exc})") \
            from None
    runtime = l.RUNTIME
    if done.returncode in (runtime.SHELL_UNREACHABLE, PODMAN_EXEC_FAILED) and \
            not machine_relay_listening(data, runner=runner):
        raise runtime.RelayUnreachable("Sandbox shell relay not reachable in podman machine", errno.ECONNREFUSED)
    return done.returncode


def pod_freeze(engine, pod, freeze):
    """`podman pod pause|unpause POD` (ENGINE: its podman_url), its error output passed on; a refusal said in words -
    Podman's reason, what helps (launcher.PODMAN_HINTS: rootless Podman pauses with cgroups v2 and a user session
    only) and that nothing changed - not "Command '['podman', 'pod', 'pause', ...]' returned non-zero exit status"."""
    verb = "pause" if freeze else "unpause"
    done = subprocess.run(launcher().podman_command(engine, "pod", verb, pod), stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE, text=True, check=False)
    if done.returncode == 0:
        return
    said = (done.stderr or "").strip()
    if said:
        print(said, file=sys.stderr)
    lines = [line.strip() for line in said.splitlines()
             if line.strip() and not launcher().PODMAN_WARNING.match(line.strip())]
    reason = launcher().printable(lines[-1]) if lines else ""
    hint = launcher().podman_hint(engine, reason) if reason else None
    raise ValueError(f"Podman did not {verb} the pod {pod} (exit status {done.returncode})"
                     + (f": {reason}" if reason else "") + (f"\n  -> {hint}" if hint else "")
                     + f"\n  ({'it runs on, not paused' if freeze else 'it stays paused'})")


def pause(name):
    with session_lock(name):
        return pause_locked(name)


def pause_locked(name):
    data = load(name)
    state = status(name, data)
    if state != "running":
        raise ValueError(f"Session {launcher().printable(display(name, data))} is {state}, not running")
    if parsed(data).backend == "podman":
        pod_freeze(parsed(data), data["pod"], True)
    else:
        # A task's launcher holds a terminal: only what runs below it stops.
        signal_tree(data["pid"], signal.SIGSTOP, include_root=not foreground(data))
    (session_dir(name) / "paused").touch()
    activity_event(name, "pause")
    starts().record(display(name, data), "pause", name, current_run(name, data))
    print(f"agent-sandbox: session {launcher().printable(display(name, data))} paused", file=sys.stderr)
    return 0


def current_run(name, data):
    """The run id of the session's supervisor (versions before 0.1.30 did not record it)."""
    return data.get("run") if isinstance(data.get("run"), str) else f"session-{name}"


def canary_gate(name, action=None, answered=False, read=None, terminal=None):
    """fixes.canary_gate for the session NAME: False when no canary paused it, True after the human's answer (ANSWERED:
    given already), else its refusal (code canary-paused). Asked before the session's lock is taken. ACTION: what
    is asked for ("resume it" of a paused one, "start it again" of one that stopped with the canary's mark on it)."""
    action = action or ("resume it" if (session_dir(name) / "paused").exists() else "start it again")
    return launcher().FIXES.canary_gate(session_dir(name), launcher().printable(display(name, load(name))), action,
                                        read=read, terminal=terminal, answered=answered)


def canary_answered(name):
    """The human's answer to the canary let the stopped session NAME start again: its mark and what a killed
    supervisor left of its pause go, right before its launch."""
    launcher().FIXES.canary_clear(session_dir(name))
    (session_dir(name) / "paused").unlink(missing_ok=True)


def thaw(name, data, ending=False, canary=False):
    """The paused session NAME runs on - the one place a session is thawed. A pause a canary made is the human's
    answer alone (fixes.canary_gate; CANARY: answered - asked before, or `sandbox-ai canaries resume`): refused
    otherwise. ENDING: thawed only to end (stop: frozen processes cannot end), which is always allowed."""
    fixes = launcher().FIXES
    if not ending:
        fixes.canary_gate(session_dir(name), launcher().printable(display(name, data)), answered=canary)
    else:
        fixes.canary_keep(session_dir(name))  # (its end is no answer: the mark stays on the kept start)
    if parsed(data).backend == "podman":
        pod_freeze(parsed(data), data["pod"], False)
    else:
        signal_tree(data["pid"], signal.SIGCONT, include_root=not foreground(data))
    (session_dir(name) / "paused").unlink(missing_ok=True)
    if not ending:
        fixes.canary_clear(session_dir(name))  # (the gate let it through: the human answered)
    # The kill switch asked for while it was paused (sandbox-ai net cut): set now, before the resume returns.
    net = starts().module("net")
    record = net.running().get(current_run(name, data))
    if record is not None:
        net.apply_pending_cut(record["directory"])


def added_options(data, workspaces=(), mounts=(), mcp=()):
    """The session's saved options with WORKSPACES (directories), MOUNTS (SOURCE:DESTINATION[:ro|rw], read-only without
    a mode) and MCP servers
    (--mcp NAME; one it names already is not added again) added, their host paths made absolute from here (the
    session starts in its own directory). A session that named no workspace had its start directory as /work: it
    stays first, the new ones follow at /workspaces/<name>. Checked as the launcher parses them; what a start
    checks besides (policy, mode, private locations) it checks when it starts."""
    l = launcher()
    options = list(data["options"])
    if mcp:
        with in_directory(data["cwd"]):
            try:
                given = l.parse_args([data["agent"], *options])
            except SystemExit:
                raise ValueError("the session's saved options no longer parse; start anew") from None
        for name in dict.fromkeys(mcp):
            if not re.fullmatch(l.MCP_NAME, name):
                raise ValueError(f"--mcp NAME: 1-32 letters, digits, '_' or '-': {l.printable(name)!r}")
            if name not in given.mcp:
                options += ["--mcp", name]
    if workspaces:
        with in_directory(data["cwd"]):
            try:
                given = l.parse_args([data["agent"], *options])
            except SystemExit:
                raise ValueError("the session's saved options no longer parse; start anew") from None
        named = any(option in ("-w", "--workspace") or option.startswith("--workspace=")
                    or (option.startswith("-w") and not option.startswith("--")) for option in options)
        if not named:
            options += ["--workspace", ",".join(given.workspaces)]
    remote = l.load_remotefs_module()
    for value in workspaces:
        if remote.is_remote(value):
            # A remote folder (sshfs://): kept as its source; the next start mounts it on this host.
            options += ["--workspace", remote.parse(value)["source"]]
            continue
        path = Path(os.path.expanduser(value)).absolute()
        if "," in str(path):
            raise ValueError(f"{l.printable(str(path))}: a workspace path cannot hold a comma (it separates entries)")
        if not path.is_dir():
            raise ValueError(f"{l.printable(str(path))}: no such directory")
        options += ["--workspace", str(path)]
    for value in mounts:
        if remote.is_remote(value):
            source, destination, mode = remote.split_mount(value)
            options += ["--mount", f"{remote.parse(source)['source']}:{destination}:{mode}"]
            continue
        head, _, mode = value.rpartition(":")
        source_destination = head if mode in ("ro", "rw") else value
        source, separator, destination = source_destination.rpartition(":")
        if not separator or not source or not destination:
            raise ValueError(f"--mount {l.printable(value)}: SOURCE:DESTINATION[:ro|rw]")
        source = str(Path(os.path.expanduser(source)).absolute())
        # Without a mode read-only, as the app's Board makes one (a start's --mount takes SRC:DEST:ro|rw only: saved
        # without one, the session could not start any more - "Mount syntax: SRC:DEST:ro|rw" in its supervisor).
        options += ["--mount", f"{source}:{destination}:{mode if mode in ('ro', 'rw') else 'ro'}"]
    with in_directory(data["cwd"]):
        try:
            l.parse_args([data["agent"], *options])
        except SystemExit:
            raise ValueError("these options do not go with the session's own; see sandbox-ai claude --help") from None
    return options


# Options a rebirth does not change (resume NAME OPTION): the start's own (its name, HOME, tmux, pod), what only a
# new start decides (its backend and Podman service, its project file), what starts nothing, and the workspaces,
# mounts and MCP servers resume adds with options of its own (--workspace, --mount, --mcp).
REBIRTH_FIXED = ("--session", "--name", "--project-name", "--name-style", "--keep", "--no-keep", "--state-dir",
                 "--workspace-name", "--tmux", "--no-tmux",
                 "--dry-run", "--probe", "--version", "--help", "--backend", "--podman-url", "--config", "--no-config",
                 "--workspace", "--mount", "--mcp") + tuple(hidden_options().INTERNAL_OPTIONS)  # (R1-3)
# ... of which --drop-option may take back these (a mount or an MCP server added earlier).
DROPPABLE = ("--mount", "--mcp")


def option_groups(options, actions):
    """OPTIONS (long forms, as canonical_options writes them) as [(action or None, option, value or None, tokens)]:
    one entry per option with its value."""
    groups, index = [], 0
    while index < len(options):
        token = options[index]
        name, equals, value = token.partition("=")
        action = actions.get(name) if token.startswith("--") else None
        if action is None or action.nargs == 0:
            groups.append((action, name if action else token, None, [token]))
            index += 1
        elif equals:
            groups.append((action, name, value, [token]))
            index += 1
        else:
            groups.append((action, name, options[index + 1] if index + 1 < len(options) else None,
                           options[index:index + 2]))
            index += 2
    return groups


def is_list(action):
    """ACTION adds to a list (repeatable: --allow-host, --env, --allow-pypi ...) rather than setting one value."""
    # (the launcher's ListOption is one too: --allow-host a,b adds a and b)
    return isinstance(action, (argparse._AppendAction, argparse._AppendConstAction))


def same_value(action, a, b):
    if a is None or b is None:
        return a == b
    if action.type is str.lower:
        return a.lower() == b.lower()
    if action.type is Path or action.option_strings[-1] in launcher().PATH_OPTIONS:
        return os.path.normpath(os.path.expanduser(a)) == os.path.normpath(os.path.expanduser(b))
    return a == b


def absolute_value(option, value):
    """VALUE of OPTION with its host path made absolute from here (the session starts in its own directory)."""
    part = launcher().PATH_OPTIONS.get(option)
    path = part(value) if part and value else None
    if not path or os.path.isabs(os.path.expanduser(path)):
        return value
    absolute = str(Path(path).absolute())
    return absolute + value[len(path):] if value.startswith(path) else value[:len(value) - len(path)] + absolute


def changed_options(data, given=(), dropped=()):
    """(options, changes) of a rebirth with other options: the session's saved options with DROPPED (OPTION or
    OPTION=VALUE: every value of OPTION, or that one) taken out, then GIVEN (launcher options) applied - a
    single-valued option (--cpus N, --gui, --memory SIZE, --mode MODE, --canaries/--no-canaries ...) replaces the one
    saved, a list option (--allow-host, --env, --allow-pypi ...) adds its value unless saved already. CHANGES: lines
    that say what changed. What the project file sets is not among the saved options (change the file). Checked as
    the launcher parses them; the checks of a start (policy, mode, private locations, trust) are check_start's."""
    l = launcher()
    printable = l.printable
    actions = l.option_actions()
    shown = printable(data.get("name") or "the start")
    groups = option_groups(l.canonical_options(list(data["options"])), actions)
    changes = []
    for spec in dict.fromkeys(dropped):
        option, equals, value = str(spec).partition("=")
        option = l.canonical_options([option if option.startswith("-") else "--" + option])[0]
        action = actions.get(option)
        if action is None:
            raise ValueError(f"--drop-option {printable(spec)}: no such option (see sandbox-ai claude --help)")
        if option in REBIRTH_FIXED and option not in DROPPABLE:
            raise ValueError(f"--drop-option {printable(spec)}: {printable(option)} is not changed by a rebirth; "
                             "start anew")
        value = value if equals else None
        if value is not None and action.nargs == 0:
            raise ValueError(f"--drop-option {printable(spec)}: {printable(option)} takes no value")
        value = absolute_value(option, value) if value is not None else None

        def matches(group):
            found, name, saved, _ = group
            if found is None or found.dest != action.dest:
                return False
            if type(action).__name__ == "_AppendConstAction":
                return name == option  # --allow-pypi among the presets: that one only
            return value is None or same_value(action, saved, value)
        kept = [group for group in groups if not matches(group)]
        if len(kept) == len(groups):
            raise ValueError(f"--drop-option {printable(spec)}: not among the saved options of {shown} (what its "
                             "project file sets stays: change the file)")
        changes += [f"dropped: {printable(' '.join(tokens))}" for group in groups if matches(group)
                    for tokens in [group[3]]]
        groups = kept
    for action, option, value, tokens in option_groups(l.canonical_options(list(given)), actions):
        if action is None:
            raise ValueError(f"{printable(option)}: not an option of the launcher (see sandbox-ai claude --help)")
        if option in REBIRTH_FIXED:
            hint = {"--keep": "a kept start keeps its HOME", "--no-keep": "delete it instead: sandbox-ai delete NAME",
                    "--workspace": "--workspace DIR of resume", "--mount": "--mount SPEC of resume",
                    "--mcp": "--mcp NAME of resume"}.get(option, "start anew for that")
            raise ValueError(f"{printable(option)} is not changed by a rebirth ({hint})")
        if action.nargs != 0 and value is None:
            raise ValueError(f"{printable(option)} needs a value")
        if value is not None:
            value = absolute_value(option, value)
            tokens = [option, value]
        if is_list(action):
            if any(found is not None and found.dest == action.dest and name == option
                   and same_value(action, saved, value) for found, name, saved, _ in groups):
                changes.append(f"kept: {printable(' '.join(tokens))} (saved already)")
                continue
            groups.append((action, option, value, tokens))
            changes.append(f"added: {printable(' '.join(tokens))}")
            continue
        before = [group for group in groups if group[0] is not None and group[0].dest == action.dest]
        groups = [group for group in groups if group not in before]
        groups.append((action, option, value, tokens))
        was = " ".join(token for group in before for token in group[3])
        changes.append(f"set: {printable(' '.join(tokens))}" + (f" (was: {printable(was)})" if was else ""))
    options = [token for group in groups for token in group[3]]
    with in_directory(data["cwd"]):
        try:
            l.parse_args([data["agent"], *options])
        except SystemExit:
            raise ValueError("these options do not go together; see sandbox-ai claude --help") from None
    return options, changes


def kept_home_files(name, data, given):
    """Lines for the files GIVEN (this resume's options: --auth-file, --copy, --import-codex-auth) would put into the
    kept HOME of the session NAME where it has them already: the HOME's stays (the launcher's prepare_home - the
    agent's own, a login it refreshed), said once here, never silently (review 0.2.92 launcher r2, G2)."""
    l = launcher()
    shown = l.printable(display(name, data))
    found = []
    for action, option, value, _ in option_groups(l.canonical_options(list(given)), l.option_actions()):
        dest = getattr(action, "dest", None)
        if not isinstance(value, str):
            continue
        if dest == "auth_file":
            found.append((option, value, l.AUTH_TARGETS.get(data.get("agent")), True))
        elif dest == "import_codex_auth":
            found.append((option, value, l.AUTH_TARGETS["opencode"], True))
        elif dest == "copy" and ":" in value:
            found.append((option, value, value.rsplit(":", 1)[1], False))
    home, lines = home_dir(name, data), []
    for option, value, target, login in found:
        relative = PurePosixPath(target) if target else None
        if relative is None or relative.is_absolute() or ".." in relative.parts or not relative.parts:
            continue
        if os.path.lexists(home.joinpath(*relative.parts)):
            fix = (f"its new login: sandbox-ai login give {shown}" if login
                   else f"change it there: sandbox-ai shell {shown}")
            lines.append(f"{l.printable(option)} {l.printable(value)}: its kept HOME has ~/{l.printable(relative)} "
                         f"already, which stays ({fix})")
    return lines


def plan_of(name, data):
    """What a start of the session NAME with its options as they are now lacks, as the launcher says it (`AGENT
    OPTIONS --fix-plan`: fixes.plan_json - a dry run, nothing made), or None when it says none (a refusal without a
    fix, an older answer: the start itself says what is wrong)."""
    try:
        return read_plan(name, data)
    except ValueError as exc:
        LOG.info("session", f"{display(name, data)}: its fix plan was not read: {exc}")
        return None


def read_plan(name, data, last_config=False):
    """plan_of's plan (fixes.plan_json); ValueError with what the launcher said when it gives none (a refusal no fix
    lifts: its last message, whole), or when it could not be asked."""
    cmd = [sys.executable, "-I", str(launcher().launcher_script()), data["agent"], *run_options(data),
           *(["--last-config"] if last_config else []), *state_dir_args(name, data), "--fix-plan"]
    # (no --start-id: it goes with a --tmux-socket-dir, which makes the start its supervisor's - one that is refused
    # with the commands, never a plan; with --start-id alone it was "Invalid --start-id": fix_first asked nothing)
    try:
        result = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=data["cwd"],
                                timeout=READY_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"the launcher was not asked: {exc}") from None
    if result.returncode != 0:
        said = [line for line in launcher().without_traceback(result.stderr.splitlines()) if line.strip()]
        first = max((index for index, line in enumerate(said) if line.startswith("agent-sandbox: ")), default=0)
        item = overlap_fix(name, data, said[first:])
        if item is not None:  # (a folder kept for this start that lies in another: dropped after a yes - r4, Q9)
            return launcher().FIXES.plan_json([item], launcher().MODES.DEFAULT, launcher().FIXES.QUESTIONS[0])
        raise ValueError("\n  ".join(launcher().printable(line) for line in said[first:][-12:])
                         or f"the launcher ended with exit status {result.returncode}")
    try:
        plan = json.loads(result.stdout)
    except (ValueError, RecursionError):
        plan = None
    if not isinstance(plan, dict) or not isinstance(plan.get("fixes"), list):
        raise ValueError("the launcher gave no fix plan")
    return plan


OVERLAP_SAID = "Workspaces must not overlap: "  # (the launcher's refusal: validate)


def overlap_fix(name, data, said):
    """The fix (fixes.py) for a start of the session NAME that the launcher refuses (SAID: its lines) because two of
    its workspaces overlap, where one of them is a folder kept for it later (`workspace add` on the stopped start,
    resume --workspace: a --workspace DIR after its first): the start without that folder - `sandbox-ai workspace
    remove NAME DIR`, which takes it out of the saved options. None for any other refusal, or when both are the
    folders it was started with (dead-end audit r4, Q9: every resume failed, and nothing named the way out)."""
    line = next((line for line in said if OVERLAP_SAID in line), None)
    if line is None:
        return None
    options = list(data.get("options") or [])
    given = [index for index, option in enumerate(options) if option in ("-w", "--workspace")
             or option.startswith("--workspace=") or (option.startswith("-w") and not option.startswith("--"))]
    named = line.split(OVERLAP_SAID, 1)[1]
    for index in reversed(given[1:]):  # (the one added last first)
        if options[index] != "--workspace" or index + 1 >= len(options):
            continue
        folder = str(Path(os.path.expanduser(options[index + 1])).absolute().resolve(strict=False))
        if named.startswith(f"{folder} and ") or named.endswith(f" and {folder}"):
            shown, printable = display(name, data), launcher().printable
            other = named.removeprefix(f"{folder} and ") if named.startswith(f"{folder} and ") else \
                named.removesuffix(f" and {folder}")
            return launcher().FIXES.fix(
                "workspace", folder, f"{printable(folder)}, a folder kept for {printable(shown)}, overlaps its "
                f"workspace {printable(other)} (one lies in the other)", "start without that folder (it is taken out "
                "of the session's kept workspaces; the folder itself stays)",
                [["sandbox-ai", "workspace", "remove", shown, folder]], duration="seconds")
    return None


def resume_fix_plan(name, workspaces=(), mounts=(), mcp=(), options=(), dropped=(), last_config=False,
                    restart=False):
    """`sandbox-ai resume NAME --fix-plan [OPTIONS]`: what a resume of the session NAME lacks (fixes.plan_json, as
    `AGENT ... --fix-plan` prints it of a new start), with the resume's WORKSPACES, MOUNTS, MCP servers, OPTIONS and
    DROPPED (--drop-option) taken as the resume would take them - nothing saved, made or started. A paused or running
    session (without RESTART) starts nothing: an empty plan. ValueError: a refusal no fix lifts, as the start says
    it (the app shows it; the human changes the options)."""
    data = load(name)
    if status(name, data) in ("paused", "running") and not restart:
        return {"fixes": [], "questions": launcher().FIXES.QUESTIONS[0], "mode": launcher().MODES.DEFAULT}
    if not keeps_home(data):
        raise ValueError(f"{launcher().printable(display(name, data))} has ended and its HOME was discarded (it was "
                         "started with --no-keep); start anew")
    fixes = launcher().FIXES
    folder = data.get("cwd")
    if isinstance(folder, str) and not Path(folder).is_dir():
        # (the folder it was started in, gone: made again, empty - then its plan is read anew; or the start deleted)
        shown = launcher().printable(display(name, data))
        item = fixes.fix("folder", folder, f"{shown} was started in {launcher().printable(folder)}, which is not "
                         "there any more (moved or deleted?)", f"make {launcher().printable(folder)} again, empty",
                         [["sandbox-ai", "folder", "create", "--", folder]])
        return fixes.plan_json([item], launcher().MODES.DEFAULT, fixes.QUESTIONS[0])
    if workspaces or mounts or mcp:
        data["options"] = added_options(data, workspaces, mounts, mcp)
    if options or dropped:
        data["options"], _ = changed_options({**data, "name": display(name, data)}, options, dropped)
    return without_servers(name, data, read_plan(name, data, last_config))


def without_servers(name, data, plan):
    """PLAN of the session NAME, each MCP server it lacks that no catalog adds ("define it yourself, or start without
    it": a manual fix) with its other way, where its saved options DATA name it: resumed without it - taken out of them
    (`session options NAME --drop-option mcp=SERVER`), an answer the human chooses (No first in the web's plan), as a
    resume on a terminal asks it (check_servers). Before, the app and the web had only the line to read; the resume
    then refused with --drop-option to type (dead-end round R22)."""
    fixes, shown = launcher().FIXES, display(name, data)
    added = []
    for item in plan.get("fixes") or []:
        if not (isinstance(item, dict) and item.get("kind") == "mcp" and item.get("verdict") == "manual"
                and isinstance(item.get("name"), str) and re.fullmatch(launcher().MCP_NAME, item["name"])):
            continue
        server = item["name"]
        try:  # (only one the saved options name: what the project file names is the file's to change)
            changed_options({**data, "name": shown}, (), [f"mcp={server}"])
        except ValueError:
            continue
        item["choice"] = f"mcp:{server}"
        added.append(fixes.fix("mcp", server, item.get("missing") or f"the MCP server {server} is not added here",
                               f"resume it without {server} (dropped from its saved options)",
                               [["sandbox-ai", "session", "options", shown, "--drop-option", f"mcp={server}"]],
                               choice=f"mcp:{server}", ident=f"mcp-drop:{server}"))
    if added:
        plan["fixes"] = [*plan["fixes"], *added]
    return plan


def fix_first(name, data, terminal=None, read=None, run_command=None, again=False):
    """Before the stopped session NAME starts again (resume): what its start lacks - its image removed, an MCP
    server or a toolchain gone since - asked about on this terminal and made (fixes.py: your fix_questions), as a new
    start does: its supervisor has no terminal and could only refuse it with the commands. Declined: ValueError with
    those commands (nothing is started). Without a terminal nothing is asked: the supervisor says what is missing.
    READ, RUN_COMMAND: the answers and how a fix's command runs (tests)."""
    fixes = launcher().FIXES
    if not (fixes.on_terminal() if terminal is None else terminal):
        return []
    plan = plan_of(name, data)
    # (a change of the start's own options - a way to start - is the session's options' to make: not here)
    items = [item for item in (plan or {}).get("fixes") or [] if isinstance(item, dict) and not item.get("options")]
    if not any(item.get("needed") for item in items):
        return []
    shown = launcher().printable(display(name, data))

    def run_here(command, on_terminal_):
        # (a kept folder dropped: done here - this resume holds the session's lock, `workspace remove` would wait)
        if command[:3] == ["sandbox-ai", "workspace", "remove"] and len(command) == 5:
            return (0, []) if drop_kept_workspace(name, data, command[4]) else (1, ["no such kept workspace"])
        return (run_command or fixes.run_one)(command, on_terminal_)
    done = fixes.resolve(f"{shown} lacks what its start needs; nothing was started", items,
                         mode=plan.get("mode") or "medium", questions=plan.get("questions") or "all", terminal=True,
                         read=read, printable=launcher().printable, about=f"the session {shown}",
                         again=f"resume it again (sandbox-ai resume {shown})", flag=None, run_command=run_here)
    if any(str(ident).startswith("workspace:") for ident in done) and not again:
        # (the session's options are as that left them: its plan is read once more for what else it lacks)
        done += fix_first(name, data, terminal=terminal, read=read, run_command=run_command, again=True)
    return done


def drop_kept_workspace(name, data, folder):
    """The folder FOLDER (resolved), kept for the session NAME's later starts (a --workspace DIR after its first), out
    of its saved options DATA with its --workspace-name, and saved - what `sandbox-ai workspace remove NAME DIR`
    does, for a resume that holds the session's lock. False: no such kept folder."""
    options = list(data.get("options") or [])
    given = [index for index, option in enumerate(options) if option in ("-w", "--workspace")
             or option.startswith("--workspace=") or (option.startswith("-w") and not option.startswith("--"))]

    def real(value):
        return str(Path(os.path.expanduser(value)).absolute().resolve(strict=False))
    for index in reversed(given[1:]):
        if options[index] == "--workspace" and index + 1 < len(options) and real(options[index + 1]) == folder:
            del options[index:index + 2]
            for at in reversed([i for i in range(len(options) - 1) if options[i] == "--workspace-name"
                                and real(options[i + 1].partition("=")[2]) == folder
                                or options[i] == "--workspace-read-only" and real(options[i + 1]) == folder]):
                del options[at:at + 2]
            data["options"] = options
            save(name, data)
            return True
    return False


def check_start(name, data, lookup=False, last_config=False, take_kept=None):
    """The checks of a new start for the session's options as they are now: the launcher with --dry-run, as the
    supervisor will start (its project file and whether it is trusted, the administrator's policy, the security
    mode, private locations, devices, the network). LOOKUP (a restart, before the running session is stopped): the
    names the start cannot work without are looked up too, as the start looks them up (agent_sandbox
    check_required_lookup). Nothing is started or written; ValueError with what the launcher said when it would
    refuse."""
    directory = session_dir(name)
    cmd = [sys.executable, "-I", str(launcher().launcher_script()), data["agent"], *run_options(data),
           *(["--last-config"] if last_config else []), *kept_words(take_kept),
           *state_dir_args(name, data),
           "--tmux-socket-dir", str(directory / "tmux"), "--start-id", name, "--dry-run"]
    env = {**os.environ, launcher().DRY_RUN_LOOKUP: "1"} if lookup else None
    try:
        result = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=data["cwd"],
                                timeout=READY_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        raise ValueError("the checks of the start took too long; nothing was changed") from None
    if result.returncode == 0:
        return dry_run_plan(result.stdout)
    if result.returncode != 0:
        said = [line for line in launcher().without_traceback(result.stderr.splitlines()) if line.strip()]
        # The refusal is the launcher's last message (its first line "agent-sandbox: ...", its lines below indented):
        # whole, never its last six lines only.
        first = max((index for index, line in enumerate(said) if line.startswith("agent-sandbox: ")), default=0)
        said = said[first:][-12:]
        raise ValueError("a start with these options would be refused, so nothing was changed:\n  "
                         + "\n  ".join(launcher().printable(line) for line in said or ["(no reason given)"]))


def dry_run_plan(stdout):
    """The plan the launcher's dry run printed (its JSON object, indented over many lines: from the last line that
    begins one to the end), or {}."""
    lines = (stdout or "").strip().splitlines()
    for start in reversed([index for index, line in enumerate(lines) if line.startswith("{")]):
        with contextlib.suppress(ValueError, RecursionError):
            plan = json.loads("\n".join(lines[start:]))
            if isinstance(plan, dict):
                return plan
    return {}


def build_before_restart(name, data, plan, say=None):
    """The image the new start of the session NAME needs (PLAN: its dry run), built now while the session still runs
    when it is one of sandbox-ai's own (a team image of `agents add S AGENT --restart`: sandbox-ai build team --with
    ...) and not there - before, the session was stopped and its supervisor then built it for minutes, or the restart
    was refused. A ValueError when the build fails: the session runs on as it was. Nothing for a remote Podman or
    with SANDBOX_AI_NO_AUTO_BUILD=1 (the start says what is missing)."""
    say = say or (lambda line: print(line, file=sys.stderr, flush=True))
    image, agent = plan.get("image"), plan.get("agent") or data.get("agent")
    a = parsed(data)
    if not image or a.backend != "podman" or a.podman_url or os.environ.get(launcher().AUTO_BUILD_OFF) == "1":
        return False
    a.agent, a.image, a.image_variant, a.dry_run = agent, image, None, False
    fix = launcher().image_fix(a, agent, image)
    if not fix.startswith("sandbox-ai build "):
        return False
    try:
        there = subprocess.run(launcher().podman_command(a, "image", "exists", image), stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return False  # Podman cannot say: the start says what is wrong
    if there.returncode != 1:
        return False
    shown = launcher().printable(display(name, data))
    say(f"sandbox-ai: {shown} needs the image {image}, which is not built yet: building it now ({fix}; a few "
        f"minutes) - {shown} runs on meanwhile")
    LOG.info("session", f"{display(name, data)}: {image} built before the restart ({fix})")
    try:
        shown_on = sys.stderr.fileno()  # its progress where the restart's own words go
    except (AttributeError, OSError, ValueError):
        shown_on = subprocess.DEVNULL
    built = subprocess.run([sys.executable, "-I", str(HERE / "main.py"), *fix.split()[1:]],  # (sandbox-ai's CLI)
                           stdin=subprocess.DEVNULL, stdout=shown_on, check=False)
    if built.returncode != 0:
        raise ValueError(f"the build of {image} failed (exit status {built.returncode}; what it said is above): "
                         f"fix that, then try again ({fix})")
    return True


RESTART_RESERVE = 256 << 20  # bytes a restart needs on each file system it writes (its pod, its logs, its records)
RESTART_FILES = 2000         # and inodes


def restart_paths(name, data):
    """The folders a new start of the session NAME writes in: its own folder, the run directories and Podman's run
    directory (XDG_RUNTIME_DIR, a tmpfs mostly), sandbox-ai's state (logs, MCP servers) and Podman's image store."""
    paths = [str(session_dir(name))]
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        paths.append(runtime)
    paths.append(str(Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"))
    if parsed(data).backend == "podman":
        with contextlib.suppress(OSError, subprocess.SubprocessError, ValueError):
            found = subprocess.run(launcher().podman_command(parsed(data), "info", "--format", "{{.Store.GraphRoot}}"),
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)
            root = (found.stdout or "").strip().splitlines()[-1:] if found.returncode == 0 else []
            if root and os.path.isabs(root[0]):
                paths.append(root[0])
    return paths


class NoRoom(ValueError):
    """space_problem_for_restart's refusal: a file system a new start writes in is full."""


def room_freed(name, data, problem):
    """PROBLEM (NoRoom) before a restart: on a terminal sandbox-ai gc --check asked once and run right here (it asks
    which of its plan to free), then the room looked at again - True when there is room now (dead-end round R12: "Free
    space - sandbox-ai gc --check shows what can go - then restart it")."""
    if not isinstance(problem, NoRoom):
        return False
    print(f"agent-sandbox: {launcher().printable(str(problem))}", file=sys.stderr)
    if launcher().FIXES.next_offered("free space", ["sandbox-ai", "gc", "--check"]) is None:
        return False
    try:
        space_problem_for_restart(name, data)
    except NoRoom:
        return False
    return True


def space_problem_for_restart(name, data):
    """A ValueError when a file system a new start of the session NAME writes in (restart_paths) has less than
    RESTART_RESERVE bytes or RESTART_FILES inodes left: the start would fail there (Podman: "no space left on
    device") after the running one was stopped. Each such file system with its path, type, free bytes and inodes."""
    short = starts().module("statedirs").space_short(restart_paths(name, data), RESTART_RESERVE, RESTART_FILES)
    if short:
        raise NoRoom("a new start would not find room: " + "; ".join(text for _, text in short) + " (a start "
                         f"needs {RESTART_RESERVE >> 20} MiB and {RESTART_FILES} inodes on each). Free space - "
                         "sandbox-ai gc --check shows what can go - then restart it")


def concurrently(*calls):
    """CALLS (functions without arguments) each begun in a thread of its own at once; the function returned waits for
    them all and gives [None or the exception each raised] in the order of CALLS (an exception that is not an
    Exception, such as KeyboardInterrupt, is raised there). Nothing is left running when it has returned."""
    outcome = [None] * len(calls)

    def run(index, call):
        try:
            call()
        except BaseException as exc:  # noqa: BLE001 - given back where the answers are taken
            outcome[index] = exc
    threads = [threading.Thread(target=run, args=(index, call), daemon=True) for index, call in enumerate(calls)]
    for thread in threads:
        thread.start()

    def answers():
        for thread in threads:
            thread.join()
        for exc in outcome:
            if exc is not None and not isinstance(exc, Exception):
                raise exc
        return list(outcome)
    return answers


def check_restart(name, workspaces=(), mounts=(), mcp=(), options=(), dropped=(), last_config=False, take_kept=None):
    """Before the running session NAME is stopped to start it again (resume --restart, mcp attach --restart), the
    checks of that new start: its MCP servers defined (check_servers), the launcher's own checks of its options
    (check_start: an image that is not there, a server's folder, the policy), room on the file systems it writes
    (space_problem_for_restart). A ValueError says why it is not restarted; the session runs on as it was. Before,
    the session was stopped first and the start then failed - it had ended for a server that could not be added."""
    data = load(name)
    shown = launcher().printable(display(name, data))
    if not keeps_home(data):
        # Review 2026-12-02 r3-1: the restart would stop it, and resume then refuses a session whose HOME was
        # discarded (it is pruned at once): said now, while it still runs.
        raise ValueError(f"{shown} was not restarted (it runs on as it was): it keeps no HOME (--no-keep), so it "
                         "could not be started again once stopped")
    changed = dict(data)
    try:
        if workspaces or mounts or mcp:
            changed["options"] = added_options(changed, workspaces, mounts, mcp)
        if options or dropped:
            changed["options"] = changed_options({**changed, "name": display(name, data)}, list(options),
                                                 list(dropped))[0]
        once = {"last_config": True} if last_config else {}  # (--last-config: this start only)
        starting = {**once, "take_kept": take_kept} if take_kept is not None else once  # (the start's checks only)
        # The three checks are independent (the launcher's dry run is a process of its own and takes seconds, the
        # room check asks Podman): begun together, their answers taken in the order they were made in - the first
        # refusal (servers, start, room) is the one said.
        plan = {}
        later = concurrently(lambda: plan.update(check_start(name, changed, lookup=True, **starting) or {}),
                             lambda: space_problem_for_restart(name, data))  # (and the names it cannot work without,
        try:                                                                 # looked up now)
            check_servers(name, changed, terminal=False, **once)  # (refused before it is stopped)
        finally:
            finished = later()  # (joined also when the servers are refused: nothing is left running)
        for problem in finished:
            if problem is not None and not room_freed(name, data, problem):
                raise problem
        build_before_restart(name, changed, plan)
    except ValueError as exc:
        LOG.info("session", f"{display(name, data)}: not restarted, its new start would fail", exc)
        raise ValueError(f"{shown} was not restarted (it runs on as it was): {exc}") from None


def restart_failed(name, why, exc):
    """The ValueError said when the session NAME was stopped to start it again (WHY: "to start it again with the MCP
    server radare2") and that start failed (EXC): what happened, Podman's own words, how to continue."""
    data = load(name)
    shown = launcher().printable(display(name, data))
    text = launcher().printable(str(exc)).strip()
    full = "no space left on device" in text.lower()
    # Kept with the session (its list entry, its next attach): it was stopped on purpose, and why it did not come back.
    parts = split_failure(text)
    reason = parts["error"].removeprefix(f"{FAILURE_HEAD}: ") if parts else text.splitlines()[-1] if text else "?"
    record_stop(name, data, f"a restart {why}, whose new start failed: {reason[:300]}")
    # The first line says what the human must know first: it is stopped, kept, and how to continue (with the options
    # it had: a failed start keeps them, resume_locked); then why.
    return ValueError(f"{shown} is stopped, its HOME and conversation kept: it was stopped {why}, and that start "
                      f"failed. Start it again as it was with: sandbox-ai resume {shown} (once the cause below is "
                      "fixed)\n" + (f"Why: {text}" if text else "Why: its start said nothing")
                      + (" (a file system it writes is full: sandbox-ai gc --check shows what can go)" if full else ""))


def kept_words(take_kept):
    """The launcher words for the answer TAKE_KEPT to what you kept 'always' in the project file (--take-kept,
    --no-take-kept, or none: asked of nobody)."""
    return ["--take-kept"] if take_kept is True else ["--no-take-kept"] if take_kept is False else []


def kept_start(name, data, last_config=False):
    """(a, document, options) of the next start of the session NAME as far as what you kept 'always' is concerned:
    its launcher arguments, the project file it reads (None where it reads none or refuses it), its options."""
    l = launcher()
    argv = [data["agent"], *run_options(data), *(["--start-id", name, "--last-config"] if last_config else [])]
    with in_directory(data["cwd"]):
        a = l.parse_args(argv)
        try:
            _, document = l.load_project_config(a)
        except ValueError:
            document = None  # (a file it refuses: its start says so, with what was kept - project_way_out)
        return a, document, argv[1:]


def kept_lacking(name, data, last_config=False):
    """What the next start of the session NAME lacks of what you kept 'always' in the project file (agent_sandbox
    kept_unapplied: {"why", "path", "items", "state"}), or None: it reads that file as it is, nothing is lacking, or
    --take-kept / --no-take-kept answer it already (saved options)."""
    try:
        a, document, options = kept_start(name, data, last_config)
        if a.take_kept or a.no_take_kept:
            return None
        return launcher().kept_unapplied(a, options, document)
    except (OSError, ValueError, SystemExit, KeyError, TypeError, AttributeError) as exc:
        LOG.info("session", f"{data.get('name')}: what it lacks of what you kept is not read here", exc
                 if not isinstance(exc, SystemExit) else None)
        return None


def kept_listing(name, data, last_config=False):
    """What was kept 'always' for the project of the session NAME and whether its next start has it (kept_always.listing):
    {"start", "project", "file", "items": [{"id", "kind", "value", "source", "option", "applied", "offered", "why"}]}."""
    l = launcher()
    a, document, options = kept_start(name, data, last_config)
    return {"start": data.get("name") or name,
            **l.load_kept_module().listing(l.launcher_namespace(), a, l.kept_unapplied(a, options, document))}


def kept_answer(name, data, choice=None, last_config=False, out=print, read=None, tty=None):
    """True (take in), False (start without) or None (not asked: nothing is lacking, or no terminal to ask on - its
    start then says what is lacking and how to take it in) for the next start of the session NAME: CHOICE (--take-kept,
    --no-take-kept) first, else one question on a terminal (TTY/READ for tests)."""
    if choice is not None:
        return choice
    found = kept_lacking(name, data, last_config)
    if found is None:
        return None
    asking = keep_module().terminal() if tty is None else tty
    if not asking and read is None:
        return None
    kept = launcher().load_kept_module()
    for line in kept.note(launcher().launcher_namespace(), found):
        out(f"agent-sandbox: {line}")
    try:
        answer = str((read or input)("Take them in for this start? [Y/n] ")).strip().lower()
    except EOFError:
        answer = "n"
    return answer in ("", "y", "yes")


def resume(name, workspaces=(), mounts=(), mcp=(), options=(), dropped=(), again=None, last_config=False,
           checked=False, take_kept=None, canary=False):
    """Thaw or restart the session NAME; with WORKSPACES, MOUNTS or MCP servers a stopped session starts with them
    added, with OPTIONS (launcher options) and DROPPED (--drop-option) its saved options changed (changed_options);
    kept for its later starts. AGAIN: what its last run released for the run, released again for this run (True,
    False, a list of ids, None: your again_at_resume - keep.again_at_resume). LAST_CONFIG: this start with the project
    file as its last start read it (a file changed since - by its agent? - is not read; launch). CHECKED: the checks
    of this very start (check_restart) were made a moment ago, before the running one was stopped: its dry run is not
    made again (the supervisor makes every check of its start itself). A session a canary paused: asked here
    (canary_gate; CANARY: the human answered already), refused without a terminal."""
    canary = canary or canary_gate(name)  # (asked before the lock; thaw asks the gate again with this answer)
    with session_lock(name):
        result, restarted = resume_locked(name, workspaces, mounts, mcp, options, dropped, again,
                                          **({"canary": True} if canary else {}),
                                          **({"last_config": True} if last_config else {}),
                                          **({"checked": True} if checked else {}),
                                          **({"take_kept": take_kept} if take_kept is not None else {}))
    return attach_if_terminal(name) if restarted and not result else result


def add_mcp(name, servers):
    """Add the MCP SERVERS to the saved options of session NAME (--mcp, kept for its later starts) without starting
    it: the options it starts with from now on."""
    with session_lock(name):
        data = load(name)
        data["options"] = added_options(data, mcp=servers)
        save(name, data)
        return list(data["options"])


def resume_locked(name, workspaces=(), mounts=(), mcp=(), options=(), dropped=(), again=None, last_config=False,
                  checked=False, take_kept=None, canary=False):
    data = load(name)
    state = podman_settled(name, data, status(name, data))  # (Podman silent a moment: not taken for "stopped")
    shown = launcher().printable(display(name, data))
    if state != "running":
        transfer_refused(name, data, "resumed")  # (its copy or move reads its state: R3-1)
    if (workspaces or mounts or mcp or options or dropped) and state in ("paused", "running"):
        raise ValueError(f"{shown} is {state}: a workspace, mount, MCP server or other option is added at a start; "
                         "add --restart (the agent continues its conversation)")
    once = {"last_config": True} if last_config else {}  # (--last-config: this start only, never saved)
    if last_config and state in ("paused", "running"):
        raise ValueError(f"{shown} is {state}: it runs with the project file its start read; --last-config is for its "
                         "next start - add --restart to start it again with it now")
    if state in ("stopped", "orphaned"):
        # (ended or stopped while a canary's pause was on it - its mark stays, fixes.CANARY_MARK: starting it again
        # lets it run on all the same, so it is the same answer; only the answer takes the mark off)
        fixes = launcher().FIXES
        if fixes.canary_gate(session_dir(name), shown, "start it again", answered=canary):
            fixes.canary_keep(session_dir(name))  # (a killed supervisor's paused file: launch takes it away)
            answered_canary = True
        else:
            answered_canary = False
    if state == "paused":
        thaw(name, data, canary=canary)
        hold_released(name)  # (a relayed move's hold given back: its relay's, or the human's answer - R3-2)
        activity_event(name, "resume")
        starts().record(display(name, data), "resume", name, current_run(name, data))
        print(f"agent-sandbox: session {shown} resumed", file=sys.stderr)
        return 0, False
    if state == "running":
        print(f"agent-sandbox: session {shown} is already running", file=sys.stderr)
        return 0, False
    if state == "orphaned" and not keeps_home(data):
        # (asked before anything ends: its pod is all that is left of it - a resume would end it and discard it)
        raise ValueError(f"{shown} runs on without its supervisor and keeps no HOME (it was started with --no-keep): "
                         f"a resume cannot continue it. Save your work in it, then end it: sandbox-ai stop {shown}")
    if state == "orphaned":
        print(f"agent-sandbox: error: {shown} still runs without its supervisor: "
              f"{liveness().orphan_text(shown, orphan_end(name, data), orphan_cause(name, data))}", file=sys.stderr)
        print(f"agent-sandbox: {shown}: ending its pod first, then it starts again", file=sys.stderr)
        stop_orphaned(name, data)
        data = load(name)
    if not keeps_home(data):
        prune(name, locked=True)  # resume holds the session's lock
        raise ValueError(f"{shown} has ended and its HOME was discarded (it was started with --no-keep); "
                         "start anew")
    check_keep_policy(shown)
    check_start_folder(name, data)
    before = list(data["options"])
    if workspaces or mounts or mcp:
        data["options"] = added_options(data, workspaces, mounts, mcp)
    changes = []
    if options or dropped:
        data["options"], changes = changed_options({**data, "name": display(name, data)}, options, dropped)
        try:
            if not checked:  # (a restart made them before it stopped the session: check_restart)
                check_start(name, data, **once)  # the checks of a new start, before anything is saved or started
        except ValueError:
            data["options"] = before
            raise
    try:
        check_servers(name, data, **once)
    except ValueError:
        data["options"] = before
        raise
    review_home(name, data)
    if any(str(ident).startswith("workspace:") for ident in fix_first(name, data) or []):
        before = list(data["options"])  # (a kept folder you dropped stays dropped, whatever becomes of this start)
    if data.get("ready") is False and isinstance(data.get("agent"), str):  # (its agent never ran here: agents swap)
        print(f"agent-sandbox: starting stopped session {shown} with {data['agent']} for the first time",
              file=sys.stderr)
    else:
        print(f"agent-sandbox: restarting stopped session {shown}; the agent continues its last conversation",
              file=sys.stderr)
    for path in workspaces:
        print(f"agent-sandbox: added: {launcher().printable(str(Path(os.path.expanduser(path)).absolute()))} at "
              f"/workspaces/{launcher().printable(Path(os.path.expanduser(path)).absolute().name)} (a repeated name "
              "gets -2, -3 ...)", file=sys.stderr)
    for server in dict.fromkeys(mcp):
        print(f"agent-sandbox: added: the MCP server {launcher().printable(server)} (--mcp), kept for its later "
              "starts", file=sys.stderr)
    for line in changes:
        print(f"agent-sandbox: {line}" + ("" if line.startswith("kept:") else ", kept for its later starts"),
              file=sys.stderr)
    for line in kept_home_files(name, data, options):
        print(f"agent-sandbox: {line}", file=sys.stderr)
    a, document = effective(data, name) if last_config else effective(data)
    args = restart_args(data, (document or {}).get("agent_args", []), bool(a and a.binary))
    # What its last run released for the run (not saved at the stop): offered again for this run alone, never
    # silently (keep.again_at_resume) - start options of this run, never saved into its options.
    extra = keep_module().again_at_resume(
        name, data, launcher().printable(display(name, data)), choice=again,
        mode=getattr(a, "mode", None) if a is not None else None,
        out=lambda line: print(f"agent-sandbox: {line}", file=sys.stderr))
    kept = kept_words(kept_answer(name, data, take_kept, last_config,
                                  out=lambda line: print(line, file=sys.stderr)))  # (what you kept 'always': asked)
    if answered_canary:
        canary_answered(name)  # (the human's answer: the mark goes as it starts again)
    try:
        return launch(name, data, args, a, extra=extra, **({"kept": kept} if kept else {}), **once), True
    except BaseException:
        if data["options"] != before:  # refused or failed: the session keeps the options it had
            data["options"] = before
            save(name, data)
        raise


# --- the session's agent swapped (sandbox-ai agents swap NAME AGENT) ---------------------------------------------------
#
# The user 2026-11-29: "(haupt-) agenten austauschen, macht dann sicher neustart des projektes notwendig, aber wenn man
# mal claude durch codex ersetzen will". Everything of the session but its agent stays - its name, workspaces, mounts,
# network rules, MCP servers, services, approvals, its other saved options - and it starts again with AGENT. The HOME is
# the agent's own: the one it had is parked in the session's folder (SWAPPED_HOMES/OLD: the HOME, its manifest and
# review, what of the saved options and agent arguments was that agent's), the new agent gets the HOME it had when it
# was this session's agent before, or a fresh one (its login copied in by the start, as at any start). Swapping back
# brings the old agent's HOME and conversation back.
SWAPPED_HOMES = "homes"
SWAPPED_STATE = "swapped.json"  # in SWAPPED_HOMES/AGENT: {"agent_args", "ready", "options"} of that agent
HOME_FILES = ("home-manifest.json", "home-review.json")  # home_review.MANIFEST, REVIEW: the HOME's own records
# The saved options that are an agent's own, not the session's (they mean nothing to another agent or are refused
# for it): parked with its HOME and given back when it is the session's agent again.
# Review 2026-12-02 r3-5: also its login and config files (--auth-file: prepare_home copied Claude's credential JSON to
# Codex's auth path; --auth-from-session: the login of a session of the old agent; --local-config: OpenCode only).
OWN_OPTION_DESTS = ("model", "effort", "show_thinking", "binary", "image_variant", "import_codex_auth", "auth_file",
                    "auth_from_session", "local_config")


def swap_split(data, agent):
    """(options, own): the saved options of DATA for a start with AGENT instead of its agent - the old agent's own
    (OWN_OPTION_DESTS, its --AGENT-enable, an --image that does not hold AGENT) taken out into OWN, AGENT itself out
    of --with."""
    l = launcher()
    old = data["agent"]
    actions = l.option_actions()
    kept, own = [], []
    held = {f"{old}_enable"}
    for action, option, value, tokens in option_groups(l.canonical_options(list(data["options"])), actions):
        dest = getattr(action, "dest", None)
        if dest in OWN_OPTION_DESTS or dest in held:
            own += tokens
            continue
        if dest == "image" and value is not None and agent not in (l.team_image_agents(value) or []):
            own += tokens  # (its own image, or one without AGENT: the start picks AGENT's)
            continue
        if dest == "companions" and value is not None:
            names = [n.strip() for n in value.split(",") if n.strip() and n.strip() != agent]
            if names:
                kept += [option, ",".join(names)]
            continue
        if dest == "llm_for" and value is not None and value.partition("=")[0] == agent:
            continue  # (where AGENT's model runs beside the lead: as the lead it uses the run's own --llm)
        kept += tokens
    return kept, own


def swap_plan(name, agent):
    """What `agents swap NAME AGENT` would do: {"name", "from", "to", "state", "options", "own" (the old agent's own
    options, parked), "back" (AGENT's HOME is parked here: it comes back), "agent_args", "ready"}; ValueError for one
    that cannot be swapped."""
    data = load(name)
    shown = launcher().printable(display(name, data))
    title = launcher().AGENT_TITLES.get(agent, agent)
    if agent not in launcher().AUTH_TARGETS:
        raise ValueError(f"no agent {launcher().printable(agent)}; one of {', '.join(sorted(launcher().AUTH_TARGETS))}")
    if agent == data["agent"]:
        raise ValueError(f"{title} is the agent of {shown} already")
    if own_home(data):
        raise ValueError(f"{shown} runs on your own HOME folder ({launcher().printable(own_home(data))}): a swap parks "
                         f"the session's HOME and gives {title} another, and your folder is never moved; start a new "
                         f"session with {title} (and the same --state-dir if it should use that folder)")
    if not keeps_home(data):
        raise ValueError(f"{shown} keeps no HOME (--no-keep): nothing of it is kept to start {title} with; start "
                         "anew with it")
    state = status(name, data)
    if foreground(data):
        raise ValueError(f"{shown} runs in its own terminal (not as a session): end it there, then swap its agent")
    options, own = swap_split(data, agent)
    parked = session_dir(name) / SWAPPED_HOMES / agent
    saved = {}
    with contextlib.suppress(OSError, ValueError, RecursionError):
        saved = json.loads((parked / SWAPPED_STATE).read_text())
    saved = saved if isinstance(saved, dict) else {}
    back = (parked / "home").is_dir() and not (parked / "home").is_symlink()
    given = [str(word) for word in saved.get("options") or [] if isinstance(word, str)] if back else []
    args = [str(word) for word in saved.get("agent_args") or [] if isinstance(word, str)] if back else []
    return {"name": display(name, data), "id": name, "from": data["agent"], "to": agent, "state": state,
            "options": [*options, *given], "own": own, "back": back, "agent_args": args,
            "ready": bool(saved.get("ready")) if back else False}


def swap_text(plan):
    """What a swap does, said before it is done (the question, the dry run)."""
    l = launcher()
    old, new = (l.AGENT_TITLES.get(plan[key], plan[key]) for key in ("from", "to"))
    restart = "it is stopped and started again" if plan["state"] in ("running", "paused", "orphaned") else \
        "it starts"
    home = (f"{new} gets back the HOME and conversation it had in this session" if plan["back"] else
            f"{new} gets a HOME of its own (its login copied in, as at any start)")
    own = f"; {old}'s own options ({l.printable(' '.join(plan['own']))}) are kept for it" if plan["own"] else ""
    return (f"{l.printable(plan['name'])}: {new} takes {old}'s place - {restart} with {new}, everything else of it "
            f"kept (workspaces, mounts, network rules, MCP servers, services, approvals, its name); {home}; {old}'s "
            f"HOME is kept beside it (swapping back brings it back: sandbox-ai agents swap "
            f"{l.printable(plan['name'])} {plan['from']}); the companions' conversations go with the parked "
            f"HOME{own}")


def park_home(name, data, agent):
    """The session's HOME (and its manifest and review) moved to SWAPPED_HOMES/AGENT, with AGENT's own state (its
    agent arguments, whether its conversation began, OWN options: set by the caller)."""
    directory = session_dir(name)
    parked = directory / SWAPPED_HOMES / agent
    (directory / SWAPPED_HOMES).mkdir(mode=0o700, exist_ok=True)
    if parked.exists() or parked.is_symlink():
        shutil.rmtree(parked) if parked.is_dir() and not parked.is_symlink() else parked.unlink()
    parked.mkdir(mode=0o700)
    if (directory / "home").is_dir() and not (directory / "home").is_symlink():
        os.replace(directory / "home", parked / "home")
    for file in HOME_FILES:
        if (directory / file).is_file():
            os.replace(directory / file, parked / file)
    return parked


def unpark_home(name, agent):
    """AGENT's parked HOME (park_home) back as the session's; a fresh one where none is parked."""
    directory = session_dir(name)
    parked = directory / SWAPPED_HOMES / agent
    if (parked / "home").is_dir() and not (parked / "home").is_symlink():
        os.replace(parked / "home", directory / "home")
        for file in HOME_FILES:
            if (parked / file).is_file():
                os.replace(parked / file, directory / file)
        shutil.rmtree(parked, ignore_errors=True)
    (directory / "home").mkdir(mode=0o700, exist_ok=True)


def swap_hint(why, agent):
    """What helps when the project file blocks a swap (check_start: "... is for OLD (the project file's "agent"), and
    this start runs AGENT"): the file is made for the old agent, so the new one is refused with it. '' for any other
    refusal."""
    if "the project file's \"agent\"" not in why:
        return ""
    return (f". What helps for a swap: set \"agent\" to \"{agent}\" in the project file (its settings then hold for "
            f"{agent}, no longer for the agent it names now), or start the session anew with --no-config (resume "
            "does not change it; none of the file's settings then)")


def swap_checks(name, agent, plan=None):
    """The checks of a swap to AGENT, as swap makes them before anything is stopped or moved: the MCP servers its
    saved options name (check_servers), the launcher's own checks of the start with AGENT as its agent (check_start:
    its project file and whether it is trusted, the policy, the security mode ...), room for the new start
    (space_problem_for_restart). ValueError with why the session keeps its agent; nothing is stopped, moved or written
    - the dry run (`agents swap --dry-run`, the app's question) makes them too: review 2026-12-02 r3-2 (it promised a
    swap that --yes then refused). The plan (swap_plan), which it makes when none is given."""
    plan = plan or swap_plan(name, agent)
    data = load(name)
    shown = launcher().printable(display(name, data))
    changed = {**data, "agent": agent, "options": plan["options"], "agent_args": plan["agent_args"]}
    try:
        check_servers(name, changed, terminal=False)
        check_start(name, changed, lookup=True)
        space_problem_for_restart(name, data)
    except ValueError as exc:
        LOG.info("session", f"{display(name, data)}: its agent not swapped to {agent}: its new start would fail", exc)
        raise ValueError(f"{shown} keeps {data['agent']} (nothing was changed): {exc}"
                         + swap_hint(str(exc), agent)) from None
    return plan


def restore_parked_home(name, agent, old, back):
    """A swap to AGENT failed after park_home moved the HOME of OLD (the session's agent) away: what the session got
    for AGENT is taken away again - its own HOME parked again where it came from (BACK: it had one), a fresh one
    removed - and OLD's HOME, manifest and review are put back as they were. Never raises (a failure of its own is
    logged: what was moved is findable under homes/OLD)."""
    directory = session_dir(name)
    parked_old = directory / SWAPPED_HOMES / old
    home = directory / "home"
    try:
        if (parked_old / "home").is_dir() and not (parked_old / "home").is_symlink():
            if home.is_dir() and not home.is_symlink():
                if back:
                    place = directory / SWAPPED_HOMES / agent
                    place.mkdir(mode=0o700, parents=True, exist_ok=True)
                    if not (place / "home").exists():
                        os.replace(home, place / "home")
                        for file in HOME_FILES:
                            if (directory / file).is_file():
                                os.replace(directory / file, place / file)
                else:
                    shutil.rmtree(home, ignore_errors=True)  # (a fresh one: the new agent never ran in it)
            os.replace(parked_old / "home", home)
        for file in HOME_FILES:
            if (parked_old / file).is_file():
                os.replace(parked_old / file, directory / file)
        (parked_old / SWAPPED_STATE).unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            parked_old.rmdir()
    except OSError as exc:
        LOG.info("session", f"the HOME of {old} could not be put back after a failed swap of {name}: it is in "
                            f"{parked_old}", exc)


def swap(name, agent, out=None, again=None, take_kept=None):
    """`sandbox-ai agents swap NAME AGENT` (asked first by the caller): the session's agent replaced by AGENT (the
    comment above). Its new start is checked before anything is stopped or moved (a refusal leaves it as it was);
    a running one is stopped, the HOMEs swapped, and it starts with AGENT. The result of its start (resume, with
    AGAIN and TAKE_KEPT: its answers to what its last run released for the run and to what you kept 'always')."""
    say = out or (lambda line: print(f"agent-sandbox: {line}", file=sys.stderr))
    plan = swap_checks(name, agent)
    data = load(name)
    shown = launcher().printable(display(name, data))
    # (one a canary paused, or stopped with its mark: asked once, with the canary named - fixes.canary_gate)
    canary = canary_gate(name, "start it again with another agent")
    if plan["state"] in ("running", "paused", "orphaned"):
        say(f"{shown}: stopping it to start it again with {agent}")
        starts().keep_module().remember_running(display(name, data))
        stop(name, by=f"sandbox-ai agents swap {display(name, data)} {agent} (its agent replaced)", canary=canary)
    with session_lock(name):
        data = load(name)
        old = data["agent"]
        unpack_home(name, data)  # (packed by gc --pack: whole again before it is parked)
        parked = park_home(name, data, old)
        try:
            state = {"agent_args": list(data.get("agent_args") or []), "ready": data.get("ready") is not False,
                     "options": plan["own"]}
            (parked / SWAPPED_STATE).write_text(json.dumps(state, indent=2) + "\n")
            unpark_home(name, agent)
            data.update(agent=agent, options=plan["options"], agent_args=plan["agent_args"], ready=plan["ready"])
            save(name, data)
        except BaseException:
            # Review 2026-12-02 r3-8: a failure after the old HOME was moved away (no space left for swapped.json or
            # the saved record) left it stranded in homes/ and the session on an empty one: put back, as it was.
            restore_parked_home(name, agent, old, plan["back"])
            raise
    activity_event(name, "agent-swap", note=f"{old} -> {agent}")
    LOG.info("session", f"{display(name, data)}: its agent swapped: {old} -> {agent} (its HOME parked in "
                        f"{parked}, {agent}'s {'back' if plan['back'] else 'new'})")
    say(f"{shown}: {old} is parked with its HOME; {agent} starts" + (" with the HOME and conversation it had" if
                                                                       plan["back"] else " with a HOME of its own"))
    try:
        return resume(name, again=again, canary=canary,
                      **({"take_kept": take_kept} if take_kept is not None else {}))
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"{shown} now has {agent} as its agent, but its start failed: {launcher().printable(str(exc))}"
                         f"\nStart it again: sandbox-ai resume {shown}; or swap back: sandbox-ai agents swap {shown} "
                         f"{old}") from None
