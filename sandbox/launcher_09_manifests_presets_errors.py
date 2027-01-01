# Part 9 of 9 of sandbox/agent_sandbox.py: not a module. agent_sandbox.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of agent_sandbox.py.
def record_home_manifest(a, home, session=None):
    """Right before the sandbox starts: record what the start files of a kept HOME are now (home_review.py), in
    the start's directory, where the agent cannot reach it; the next rebirth names what changed since. What the
    start itself writes into the HOME (nanobot's config, its settings from SESSION, the run's session directory,
    laid over in the sandbox) is recorded as it will be. True if recorded; a failure is reported, never fatal."""
    directory = kept_start_dir(a)
    if directory is None:
        return False
    try:
        spec = importlib.util.spec_from_file_location("sandbox_home_review", HERE / "home_review.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        written = {}
        nanobot = load_nanobot_module() if session is not None else None
        settings = Path(session) / nanobot.SESSION_DIR / Path(nanobot.SETTINGS).name if nanobot else None
        if settings is not None and settings.is_file():  # (nanobot the agent or one --with)
            written = nanobot.home_files(home, settings.read_text())
        module.record(home, directory, run=a.run_id, written=written)
        return True
    except Exception as exc:  # noqa: BLE001 - the start goes on; the next rebirth has no manifest to compare
        print(f"agent-sandbox: the start files of the HOME were not recorded: {printable(exc)}", file=sys.stderr)
        return False


def detachable(a):
    """This start runs as a detachable session: interactive in tmux (resolve_tmux), not a probe, MCP server or
    a session's own supervisor. Closing the terminal then detaches instead of ending the agent."""
    return a.session is not None or (bool(a.tmux) and not (a.probe or a.tmux_socket_dir or a.mcp_socket_dir))


_progress_module = None


def load_progress_module():
    """progress.py: the lines a start says while it prepares (and podman's build and pull output, bounded)."""
    global _progress_module
    if _progress_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_progress", HERE / "progress.py")
        with LOADING:
            if _progress_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _progress_module = loaded
    return _progress_module


def resolve_tmux(a):
    """--tmux/--no-tmux as given; by default tmux for every interactive start from a terminal, but not
    for probes, sessions (tmux already), MCP servers, other binaries, commands that print and exit, or
    bwrap without a host tmux."""
    if a.tmux is None:
        a.tmux = bool(not (a.probe or a.session is not None or a.tmux_socket_dir or a.mcp_socket_dir
                           or a.binary) and sys.stdin.isatty() and sys.stdout.isatty()
                      and interactive_args(a.agent, a.agent_args) and (a.backend == "podman" or shutil.which("tmux")))
    return a.tmux


USAGE_ERROR = RUNTIME.LazyRegex(r"^sandbox-ai(?: [\w-]+)?: error: ")


def marked(text, stream, error=False):
    """TEXT as the launcher says it on STREAM: on a terminal its messages marked ("agent-sandbox: warning: ..."
    yellow, an error red: textout.message; ERROR: TEXT is what ended the start), else - a pipe, a log file, NO_COLOR,
    TERM=dumb, --no-color - as it is. textout.py is loaded only for a terminal."""
    if not isinstance(text, str) or not text or os.environ.get("NO_COLOR") or \
            not (os.environ.get("FORCE_COLOR") or getattr(stream, "isatty", lambda: False)()):
        return text
    try:
        return load_helpstyle().textout().message(text, stream=stream, error=error)
    except (OSError, ImportError, AttributeError, ValueError):  # (no textout.py beside it: the text as it is)
        return text


class SteadyStream:
    """The launcher's standard output or error while it runs: a write that fails - the terminal closed (EIO after
    its hangup), a session's supervisor.log on a full disk (ENOSPC, EDQUOT) - loses that text instead of raising.
    The clean-up at a run's end says what it does: one such line that raised skipped the rest of its step and every
    step after it in that block (the login written back, the project memory, the privacy check, the activity
    record, the run's exit in its history). Everything else is the stream's own. TEE (standard error): each whole
    line the launcher says ("agent-sandbox: ...") goes to launcher.log too (LOG), so a start in the foreground leaves
    what it said there as a session's supervisor.log does."""

    def __init__(self, stream, tee=False):
        self._stream = stream
        self._tee, self._pending, self._lock = tee, "", threading.Lock()

    def write(self, text):
        shown = text
        if self._tee and isinstance(text, str):
            if not self._pending:  # (a text that starts a line: on a terminal, a message of the launcher marked)
                shown = self.fitted(marked(text, self._stream), self._stream)
            self._said(text)
        try:
            self._stream.write(shown)
            return len(text)
        except OSError:
            return len(text)

    @staticmethod
    def fitted(text, stream):
        """TEXT, one of the launcher's messages, wrapped at the width of the terminal STREAM goes to (textout.fitted):
        a refusal, a note of the start were a line each that went far past the right edge. Unchanged elsewhere."""
        if not isinstance(text, str) or not getattr(stream, "isatty", lambda: False)():
            return text
        try:
            shown = load_helpstyle().textout()
            return shown.fitted(text, shown.stream_columns(stream))
        except (OSError, ImportError, AttributeError, ValueError):
            return text

    def _said(self, text):
        with self._lock:
            *lines, self._pending = (self._pending + text).split("\n")
            self._pending = self._pending[-4000:]
        if LOG.relaying():
            return  # a session's supervisor's lines, said here too: it logged them itself
        for line in lines:
            if line.startswith("agent-sandbox: ") and not line.startswith("agent-sandbox: debug: "):
                said = line[len("agent-sandbox: "):]
                LOG.log("WARNING" if said.startswith(("warning:", "error:")) else "INFO", "said", said)
            elif USAGE_ERROR.match(line):  # argparse's refusal of an option (only "ended (exit 2)" was logged)
                LOG.warning("said", line)

    def flush(self):
        with contextlib.suppress(OSError):
            self._stream.flush()

    def __getattr__(self, name):
        return getattr(self._stream, name)


@contextlib.contextmanager
def steady_output():
    """sys.stdout and sys.stderr as SteadyStream while the launcher runs (restored afterwards)."""
    saved = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = (stream if stream is None or isinstance(stream, SteadyStream) else
                              SteadyStream(stream, tee=stream is saved[1]) for stream in saved)
    try:
        yield
    finally:
        sys.stdout, sys.stderr = saved


def start_summary(a):
    """What was decided for the start A, on one line of the launcher's log: the agent, backend, image (its variant),
    mode, workspace, configuration, MCP servers, VPN, how it runs, its run ID."""
    parts = [f"agent {a.agent}", f"backend {a.backend}"]
    if a.backend == "podman":
        parts.append(f"image {a.image or 'none'}" + (f" (variant {a.image_variant})"
                                                    if getattr(a, "image_variant", None) else ""))
    parts += [f"mode {getattr(a, 'mode', None) or 'default'}" + (f" (from {a.mode_origin})"
                                                                  if getattr(a, "mode_origin", None) else ""),
              f"workspace {a.workspaces[0] if a.workspaces else None}",
              f"configuration {getattr(a, 'project_config', None) or 'none'}"]
    if a.mcp:
        parts.append("MCP servers " + ", ".join(dict.fromkeys(a.mcp)))
    if a.vpn:
        parts.append(f"VPN {a.vpn}")
    models = agents_models(a) if getattr(a, "llm", None) or getattr(a, "other_agents_llm", None) else []
    if len(models) > 1:  # (a run with --llm and other agents: where each one's model runs)
        parts.append("models " + "; ".join(f"{item['agent']} ({item['kind']}) {item['where']}" for item in models))
    rules, origin = privacy_rules_choice(a)
    said = [f"your rules: {rules}, from {origin}"] if rules and a.privacy_check != "off" else []
    if a.privacy_check != "off" and proxy_enabled(a):
        said.append(f"writes: {privacy_writes(a)}")
    parts.append(f"privacy check {a.privacy_check}" + (f" ({'; '.join(said)})" if said else ""))
    if proxy_enabled(a):
        parts.append(f"address by name {address_by_name(a)}")
    parts.append("dry run" if a.dry_run else "probe" if a.probe else "an MCP server's sandbox"
                 if getattr(a, "mcp_socket_dir", None) else "the supervisor of a session (its terminal: tmux)"
                 if getattr(a, "tmux_socket_dir", None) else "session" if detachable(a) else "in this terminal")
    # (a session's supervisor and an MCP server's sandbox have no start name of their own: the session's, the pod's)
    name = getattr(a, "start_name", None) or getattr(a, "start_id", None) or getattr(a, "pod_name", None)
    parts.append(f"name {name}, run {a.run_id}")
    return printable(", ".join(str(part) for part in parts))


def main(argv):
    previous = {sig: signal.signal(sig, terminate) for sig in (signal.SIGTERM, signal.SIGHUP)}
    LOG.to_stderr()  # SANDBOX_AI_DEBUG=1: the debug lines on standard error too (a session's supervisor.log)
    LOG.catch_threads("start")  # (a watch or relay thread that dies says so in launcher.log)
    started, status = time.monotonic(), None
    LOG.info("start", f"asked: {LOG.command_line(argv)}")
    if LOG.debugging():
        print(f"agent-sandbox: debug: SANDBOX_AI_DEBUG is on; the launcher's log: {LOG.path()}", file=sys.stderr)
    try:
        with steady_output():
            status = launch(argv)
            return status
    except SystemExit as exc:
        LOG.log("INFO" if exc.code in (0, None) else "WARNING", "start",
                f"ended (exit {exc.code}) after {time.monotonic() - started:.1f} s")
        raise
    except KeyboardInterrupt:
        LOG.info("start", f"interrupted after {time.monotonic() - started:.1f} s")
        raise
    except Exception as exc:
        # What refused the start (an option, a missing image, a Podman failure ...): its message, as the terminal
        # says it, and where it came from.
        LOG.log(*(lambda level, text: (level, "start", text))(*start_failure(
            exc, time.monotonic() - started, bool(END_RECORD.get("run")))), exc)
        LOG.debug("start", "where: " + " <- ".join(
            f"{Path(frame.filename).name}:{frame.lineno} {frame.name}"
            for frame in reversed(__import__("traceback").extract_tb(exc.__traceback__)[-6:])))
        raise
    finally:
        forget_planned_remote()  # mount points of remote folders this start planned and never mounted
        if status is not None:
            LOG.log("INFO" if not isinstance(status, int) or status <= 0 or sandbox_ended("", status, 0)[0] == "INFO"
                    else "WARNING", "start",
                    f"ended with exit status {status} after {time.monotonic() - started:.1f} s")
        LOG.flush()
        for sig, handler in previous.items():
            signal.signal(sig, handler)


_hermes_module = None


def load_hermes_module():
    """hermes.py: Hermes' features, managed configuration and plan; loaded once (the parser's help reads it)."""
    global _hermes_module
    if _hermes_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_hermes", HERE / "hermes.py")
        with LOADING:
            if _hermes_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _hermes_module = loaded
    return _hermes_module


def hermes_managed(a):
    """This sandbox runs Hermes (its own start or a helper's server): it gets Hermes' managed configuration."""
    return a.agent == "hermes" and runs_agent(a) and not a.probe


def hermes_guarded(a):
    """This sandbox has Hermes, where `hermes` can be typed (its own start, a helper's server, a shell with --binary,
    a start with --with hermes or in a team image with its layer): Hermes' telemetry guard goes read-only into its
    site-packages (hermes.guard_files, guard_mounts)."""
    return not a.probe and (a.agent == "hermes" or "hermes" in image_agents(a))


def telemetry_guarded(a):
    """The agents whose own command this sandbox has (telemetry_guard.AGENTS) - in its own start, a helper's server or
    a shell with --binary, where it can be typed: the start's agent and its --with, and in the team image (Cairn's
    too) all three of Claude Code, Codex and OpenCode. Their command is guarded and their managed configuration pins
    telemetry off (telemetry_guard_files, telemetry_guard_mounts). None in a probe."""
    if getattr(a, "probe", False):
        return []
    return [agent for agent in image_agents(a) if agent in TELEMETRY_GUARD.AGENTS]


def telemetry_guard_files(a, files):
    """{path in the session directory: content} for the agents telemetry_guarded: the guard of their commands (its
    Python and its JavaScript, over the image's copies; not with bwrap, which runs the host's agents) and their
    managed configuration (TELEMETRY_MANAGED) - Claude Code's managed settings are those of FILES (its hooks) with the
    opt-out variables as "env", Codex's managed_config.toml its telemetry keys, OpenCode's its share, update and
    OpenTelemetry switches."""
    agents, found = telemetry_guarded(a), {}
    if agents and a.backend != "bwrap":
        found[f"{TELEMETRY_GUARD_DIR}/{PurePosixPath(TELEMETRY_GUARD.GUARD_PY).name}"] = \
            (HERE / "telemetry_guard.py").read_text()
        found[f"{TELEMETRY_GUARD_DIR}/{PurePosixPath(TELEMETRY_GUARD.GUARD_JS).name}"] = TELEMETRY_GUARD.javascript()
        for agent in agents:  # a node agent that runs on Bun (oh-my-pi): a guard file of its own
            if agent in TELEMETRY_GUARD.BUN_AGENTS:
                found[f"{TELEMETRY_GUARD_DIR}/{PurePosixPath(TELEMETRY_GUARD.guard_file(agent)).name}"] = \
                    TELEMETRY_GUARD.javascript(agent)
        for agent in agents:  # OpenHands and nanobot: the .pth of their venv's site-packages (an older image's too)
            if TELEMETRY_GUARD.KINDS[agent] == "python":
                found[f"{TELEMETRY_GUARD_DIR}/{agent}.pth"] = TELEMETRY_GUARD.pth_line(agent)
    level = telemetry_level(a)
    for agent in agents:
        if agent not in TELEMETRY_MANAGED:
            continue
        target, name = TELEMETRY_MANAGED[agent]
        path = f"{PurePosixPath(target).name}/{name}"
        if agent == "claude":
            settings = json.loads(files[path]) if path in files else {}
            settings["env"] = {**settings.get("env", {}), **TELEMETRY_ENV["claude"]["off"],
                               **(TELEMETRY_ENV["claude"]["strict"] if level == "strict" else {}),
                               **claude_connectors_env(a),
                               # --auth-setup-token: its placeholder, where a value wins over the environment
                               **(load_claude_token_module().start_env(a) if agent == a.agent else {})}
            found[path] = json.dumps(settings, indent=2) + "\n"
        elif agent == "codex":
            keys = codex_telemetry_keys(level)
            lines = ["# sandbox-ai: Codex's telemetry is always off (its managed configuration, above -c and every "
                     "config.toml)", *(f"{key} = {literal}" for table, key, _, literal in keys if table is None)]
            tables = {}
            for table, key, _, literal in keys:
                if table is not None:
                    tables.setdefault(table, []).append((key, literal))
            for table, pairs in codex_plugin_config(a).items():  # the kits' plugins (codex_plugins)
                tables.setdefault(table, []).extend(pairs)
            for table, pairs in tables.items():
                lines += ["", f"[{table}]", *(f"{key} = {literal}" for key, literal in pairs)]
            found[path] = "\n".join(lines) + "\n"
        else:
            found[path] = json.dumps(OPENCODE_MANAGED_CONFIG, indent=2) + "\n"
    return found


# claude.ai's connectors (Gmail, Drive, Calendar, Claude Docs, artifacts: Claude Code's "claude.ai" MCP servers) reach
# their services through claude.ai's MCP proxy, past sandbox-ai's MCP gateway - no rules, approvals, pins or taint
# (security review 2026-12-21, G-05). Off in the sandbox by Claude Code's managed settings, which the agent cannot
# change; on with --claude-connectors, or while the sandbox runs: sandbox-ai kits connectors START on
# (kits_live.claude_connectors rewrites the variable in the session's managed settings).
CLAUDE_CONNECTORS_ENV = "ENABLE_CLAUDEAI_MCP_SERVERS"


def claude_connectors_env(a):
    """The managed settings' variable that keeps Claude Code's claude.ai connectors off ({} with --claude-connectors)."""
    return {} if getattr(a, "claude_connectors", False) else {CLAUDE_CONNECTORS_ENV: "false"}


def claude_connectors_proxy(a):
    """proxy.json's "claude_connectors": {"on": --claude-connectors, "settings": Claude Code's managed settings as the
    sandbox has them, when a Claude Code runs there} - the proxy refuses claude.ai's MCP proxy while they are off, and
    reads the file again when `sandbox-ai kits connectors` changed it (runtime.ClaudeConnectors)."""
    on = {"on": bool(getattr(a, "claude_connectors", False))}
    if "claude" not in telemetry_guarded(a):
        return on
    folder, name = TELEMETRY_MANAGED["claude"]
    return {**on, "settings": str(PurePosixPath(folder) / name)}


def claude_connector_notes(a):
    """What a start with --claude-connectors says (a Claude Code in it): their calls bypass the gateway."""
    if not getattr(a, "claude_connectors", False) or "claude" not in telemetry_guarded(a):
        return []
    return ["warning: claude.ai connectors on (--claude-connectors): their calls bypass sandbox-ai's MCP rules, "
            "approvals and taint"]


def telemetry_guard_mounts(a, session):
    """[(file or directory in SESSION, target)] of telemetry_guard_files, each mounted read-only: the guard's files
    over the image's copies (not with bwrap), each managed configuration's directory where the agent's hooks do not
    mount it already (hook_mount, companion_hook_mounts)."""
    agents = telemetry_guarded(a)
    if not agents:
        return []
    mounts = [] if a.backend == "bwrap" else [
        (Path(session) / TELEMETRY_GUARD_DIR / PurePosixPath(target).name, target)
        for target in (TELEMETRY_GUARD.GUARD_PY, TELEMETRY_GUARD.GUARD_JS)] + [
        (Path(session) / TELEMETRY_GUARD_DIR / PurePosixPath(TELEMETRY_GUARD.guard_file(agent)).name,
         TELEMETRY_GUARD.guard_file(agent)) for agent in agents if agent in TELEMETRY_GUARD.BUN_AGENTS] + [
        (Path(session) / TELEMETRY_GUARD_DIR / f"{agent}.pth",
         f"{TELEMETRY_GUARD.SITE_PACKAGES[agent]}/{TELEMETRY_GUARD.PTH}")
        for agent in agents if TELEMETRY_GUARD.KINDS[agent] == "python"]
    hooks = hook_mount(a, session)
    taken = {target for _, target in [*([hooks] if hooks else []), *companion_hook_mounts(a, session),
                                      *companion_managed_mounts(a, session)]}
    for agent in agents:
        if agent in TELEMETRY_MANAGED and TELEMETRY_MANAGED[agent][0] not in taken:
            target = TELEMETRY_MANAGED[agent][0]
            mounts.append((Path(session) / PurePosixPath(target).name, target))
    return mounts


def hermes_files(a):
    """{path in the session directory: content} of Hermes' managed configuration for this run (hermes.py): the
    sandbox's defaults and switches, the features, the --mcp servers through the launcher's bridge, --llm's model with
    the loop guard."""
    hermes = load_hermes_module()
    mcp = hermes.mcp_servers(stdio_mcp_names(a), mcp_bridge_args, mcp_tool_timeouts(a)) \
        if stdio_mcp_names(a) else None
    model, loop_text = None, None
    if a.llm:
        llm = load_llm_module()
        model, loop_text = llm.hermes_config(a), llm.loop_text(llm.loop_guard_of(a, llm.selection(a)[0]))
    note = start_note(a)
    config = hermes.managed_config(a, telemetry_level(a), mcp, model, note=bool(note), hooks=managed_hook_groups(a))
    return hermes.files(a, config, loop_text, note)


_dsh_module = None
_qwen_module = None
_goose_module = None
_openhands_module = None
_nanobot_module = None
_letta_module = None
_opencode2_module = None
_pi_module = None
_omp_module = None
_vibe_module = None
_zcode_module = None
# Agents the team image (--with) does not hold: none since 0.1.98 - the others are its layers (team_image.py).
NOT_IN_TEAM = ()


def load_dsh_module():
    """dsh.py: DeepSeek Harness' patch, telemetry and plan; loaded once."""
    global _dsh_module
    if _dsh_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_dsh", HERE / "dsh.py")
        with LOADING:
            if _dsh_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _dsh_module = loaded
    return _dsh_module


def load_qwen_module():
    """qwen.py: Qwen Code's features, system settings and plan; loaded once (the parser's help reads it)."""
    global _qwen_module
    if _qwen_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_qwen", HERE / "qwen.py")
        with LOADING:
            if _qwen_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _qwen_module = loaded
    return _qwen_module


def load_goose_module():
    """goose.py: Goose's features, system configuration, variables and plan; loaded once (the parser's help reads
    it)."""
    global _goose_module
    if _goose_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_goose", HERE / "goose.py")
        with LOADING:
            if _goose_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _goose_module = loaded
    return _goose_module


def load_openhands_module():
    """openhands.py: OpenHands' features, settings, variables and plan; loaded once (the parser's help reads it)."""
    global _openhands_module
    if _openhands_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_openhands", HERE / "openhands.py")
        with LOADING:
            if _openhands_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _openhands_module = loaded
    return _openhands_module


def load_nanobot_module():
    """nanobot.py: nanobot's features, sandbox-ai's settings for it, variables and plan; loaded once (the parser's
    help reads it)."""
    global _nanobot_module
    if _nanobot_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_nanobot", HERE / "nanobot.py")
        with LOADING:
            if _nanobot_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _nanobot_module = loaded
    return _nanobot_module


def load_letta_module():
    """letta.py: Letta Code's features, variables, start script and plan; loaded once (the parser's help reads it)."""
    global _letta_module
    if _letta_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_letta", HERE / "letta.py")
        with LOADING:
            if _letta_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _letta_module = loaded
    return _letta_module


def load_opencode2_module():
    """opencode2.py: OpenCode 2's features, variables, configuration layer and plan; loaded once (the parser's help
    reads it)."""
    global _opencode2_module
    if _opencode2_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_opencode2", HERE / "opencode2.py")
        with LOADING:
            if _opencode2_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _opencode2_module = loaded
    return _opencode2_module


def load_pi_module():
    """pi.py: Pi's features, variables, extension and plan; loaded once (the parser's help reads it)."""
    global _pi_module
    if _pi_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_pi", HERE / "pi.py")
        with LOADING:
            if _pi_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _pi_module = loaded
    return _pi_module


def load_omp_module():
    """omp.py: oh-my-pi's features, variables, settings layer, extension, plugin and plan; loaded once (the parser's
    help reads it)."""
    global _omp_module
    if _omp_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_omp", HERE / "omp.py")
        with LOADING:
            if _omp_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _omp_module = loaded
    return _omp_module


def load_zcode_module():
    """zcode.py: ZCode's features, variables, rules, provider file and plan; loaded once (the parser's help reads it)."""
    global _zcode_module
    if _zcode_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_zcode", HERE / "zcode.py")
        with LOADING:
            if _zcode_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _zcode_module = loaded
    return _zcode_module


def load_vibe_module():
    """vibe.py: Mistral Vibe's features, variables, rules and plan; loaded once (the parser's help reads it)."""
    global _vibe_module
    if _vibe_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_vibe", HERE / "vibe.py")
        with LOADING:
            if _vibe_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _vibe_module = loaded
    return _vibe_module


def agent_module(agent):
    """The module of a reviewed agent with read-only configuration of its own (dsh.py, qwen.py, goose.py,
    openhands.py, nanobot.py, letta.py, pi.py, omp.py), else None."""
    return {"dsh": load_dsh_module, "qwen": load_qwen_module, "goose": load_goose_module,
            "openhands": load_openhands_module, "nanobot": load_nanobot_module,
            "letta": load_letta_module, "opencode2": load_opencode2_module, "pi": load_pi_module,
            "omp": load_omp_module, "vibe": load_vibe_module,
            "zcode": load_zcode_module}.get(agent, lambda: None)()


def agent_managed(a):
    """This sandbox runs DSH, Qwen Code, Goose, OpenHands, nanobot, Letta Code, OpenCode 2 or Pi (its own start or a
    helper's server): it gets their read-only configuration (DSH's patch at /etc/dsh, Qwen Code's system settings at
    /etc/qwen-code, Goose's system configuration at /etc/goose, the settings OpenHands' start applies at /etc/openhands,
    sandbox-ai's settings for nanobot at /etc/nanobot, Letta Code's start script at /etc/letta, OpenCode 2's layer and
    --llm file at /etc/opencode2, sandbox-ai's extension for Pi at /etc/pi)."""
    return a.agent in ("dsh", "qwen", "goose", "openhands", "nanobot", "letta", "opencode2", "pi", "omp") \
        and runs_agent(a) and not a.probe


def agent_files(a):
    """{path in the session directory: content} of DSH's patch or Qwen Code's system settings for this run: the
    sandbox's defaults, the features, --model/--effort, the --mcp servers (DSH: patch rows; Qwen Code takes them as
    --mcp-config), --llm's model with the loop guard, the telemetry pins last."""
    llm = load_llm_module() if a.llm else None
    a = keyed_view(a)  # (a provider's key and no --model: the model the agent's table names for it)
    if a.agent == "dsh":
        dsh = load_dsh_module()
        mcp = dsh.mcp_rows(stdio_mcp_names(a), mcp_bridge_args, mcp_tool_timeouts(a)) \
            if stdio_mcp_names(a) else None
        return dsh.files(a, dsh.patch(a, mcp, llm.dsh_config(a) if llm else None, start_note(a),
                                      hooks=hooks_active(a), persona=instructions_replacement(a)))
    if a.agent == "goose":
        goose = load_goose_module()
        mcp = goose.extensions(stdio_mcp_names(a), mcp_bridge_args, mcp_tool_timeouts(a)) \
            if stdio_mcp_names(a) else None
        # Its Top Of Mind file holds the loop guard's text (--llm) and the network note.
        return goose.files(a, goose.managed_config(a, mcp),
                           joined_text(llm.goose_loop_text(a) if llm else None, start_note(a)),
                           managed_hook_groups(a))
    if a.agent == "openhands":
        openhands = load_openhands_module()
        mcp = openhands.mcp_servers(stdio_mcp_names(a), mcp_bridge_args, mcp_tool_timeouts(a)) \
            if stdio_mcp_names(a) else None
        keys = api_key_environment(a)
        provider = openhands.api_provider(a)
        loop = llm.openhands_loop(a) if llm else None
        if start_note(a):  # the start's note after the loop guard's text, in its system message's suffix
            loop = {**(loop or {}), "instructions": joined_text((loop or {}).get("instructions"), start_note(a))}
        return openhands.files(a, openhands.managed_settings(
            a, mcp, llm.openhands_llm(a) if llm else None, keys.get(provider[1]) if provider else None, loop))
    if a.agent == "nanobot":
        nanobot = load_nanobot_module()
        mcp = nanobot.mcp_servers(stdio_mcp_names(a), mcp_bridge_args, mcp_tool_timeouts(a)) \
            if stdio_mcp_names(a) else None
        return nanobot.files(a, nanobot.managed_config(a, mcp, llm.nanobot_config(a) if llm else None,
                                                       api_key_environment(a)))
    if a.agent == "letta":
        letta = load_letta_module()
        servers = letta.mcp_servers(stdio_mcp_names(a), mcp_bridge_args) \
            if stdio_mcp_names(a) and not getattr(a, "helper_of", None) else None
        return letta.files(a, letta.start_config(a, servers, llm.letta_model(a) if llm else None,
                                                 note_path(a), managed_hook_groups(a)))
    if a.agent == "opencode2":
        # Its configuration layer to read, and with --llm the provider file and the loop guard's text (read-only).
        return load_opencode2_module().files(a, opencode2_content(a), llm.opencode2_files(a) if llm else None,
                                             module_hooks(a))
    if a.agent == "pi":
        pi = load_pi_module()
        servers = pi.mcp_servers(stdio_mcp_names(a), mcp_bridge_args, mcp_tool_timeouts(a)) \
            if stdio_mcp_names(a) and not getattr(a, "helper_of", None) else None
        config = pi.extension_config(a, servers, llm.pi_llm(a) if llm else None, module_hooks(a))
        if start_note(a):  # the start's note after the loop guard's text: a section of Pi's system prompt
            config["instructions"] = joined_text(config.get("instructions"), start_note(a))
        return pi.files(a, config)
    if a.agent == "omp":
        omp = load_omp_module()
        names = stdio_mcp_names(a) if not getattr(a, "helper_of", None) else []
        plugin = omp.mcp_plugin(names, mcp_bridge_args) if names else {}
        setup = llm.omp_llm(a) if llm else None
        config = omp.extension_config(a, module_hooks(a), setup)
        if start_note(a):  # the start's note after the loop guard's text: a section of oh-my-pi's system prompt
            config["instructions"] = joined_text(config.get("instructions"), start_note(a))
        return omp.files(a, config, plugin, omp.settings_layer(a, setup["roles"] if setup else None,
                                                               setup["settings"] if setup else None))
    qwen = load_qwen_module()
    return qwen.files(a, qwen.managed_settings(a, telemetry_level(a), llm.qwen_settings(a) if llm else qwen.key_settings(a),
                                               managed_hook_groups(a)))


def openhands_canvas_note(a):
    """OpenHands' UI is a web page on the sandbox's loopback: without the sandbox's own browser nothing shows it."""
    if a.agent == "openhands":
        note = load_openhands_module().canvas_note(a)
        if note:
            print(f"agent-sandbox: note: {note}", file=sys.stderr)


def preset_bridge_notes(a):
    """What the start says of the bridge its preset proposes (a.preset_bridge): an agent that would not see it; and,
    for a start in the foreground of this terminal (no session to ask about it once it is up), the command to make
    it once it runs. A session asks once it is up (propose_preset_bridge)."""
    proposal = getattr(a, "preset_bridge", None)
    if not proposal or a.dry_run or a.probe:
        return []
    presets = load_presets_module()
    found = [f"note: {why}" for why in [presets.bridge_agent_note(proposal, a.agent)] if why]
    if not detachable(a):
        found.append(f"note: the preset {proposal['preset']} proposes a bridge, made only once you confirm it; this "
                     "start runs in the foreground of this terminal, so it is not asked here - once it runs, in "
                     f"another terminal: {presets.bridge_command(proposal, a.start_name)}")
    return found


def propose_preset_bridge(a, name):
    """The bridge a.preset_bridge, proposed once the new session NAME is up (sessions.start): asked on a terminal and
    made by bridge add's own code on the human's yes, said as a command otherwise. Never fails the start."""
    try:
        load_presets_module().propose_bridge(a.preset_bridge, name)
    except Exception as exc:  # noqa: BLE001 - the session runs; the bridge can be made by hand
        print(f"agent-sandbox: the preset's bridge was not proposed: {printable(exc)}", file=sys.stderr)


_presets_module = None


def load_presets_module():
    global _presets_module
    if _presets_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_presets", HERE / "presets.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _presets_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                loaded.EXPOSED_BEFORE = exposed_before  # where sandboxes wrote: no preset directory there
                _presets_module = loaded
    return _presets_module


FIX_ROUNDS = 4  # how often one start is tried again after its fixes (each round fixes what the last one found)


def preset_value_fixes(exc, argv):
    """The fixes (fixes.py, kind "value": the human's own, shown with the command that gives it) for the values of a
    preset that nobody gave (presets.NeedsValues EXC): the start's own command line with --preset-value NAME=VALUE."""
    typed = FIXES.without_options(canonical_options(list(argv)))
    at = typed.index("--") if "--" in typed else len(typed)
    # One command that gives every value nobody gave, with the first of them: a command for each value with only its
    # own was refused again for the others (review 2026-12-02 r2-8: two lines to copy, neither of which started).
    given = [part for name, _spec in exc.unset for part in ("--preset-value", f"{name}=VALUE")]
    found = []
    for index, (name, spec) in enumerate(exc.unset):
        label = printable(str(spec.get("label", name)))
        hint = printable(str(spec.get("hint", "")))
        found.append(FIXES.fix(
            "value", name, f"the preset {exc.preset} needs {label}", f"give it: --preset-value {name}=VALUE",
            [["sandbox-ai", *typed[:at], *given, *typed[at:]]] if index == 0 else [],
            manual="only you can say it" + (f" ({hint})" if hint else "") + "; a start on a terminal asks for it"))
    return found


# What stands in for a value nobody gave, to look at the rest of the start's plan (an image not built, an MCP server not
# added): never used by a start, only by the plan that is shown with the value's own fix.
PLACEHOLDER_VALUES = {"text": "VALUE", "host": "192.0.2.1", "port": "8080"}


def plan_beside_values(exc, argv):
    """([the plan's other fixes as --fix-plan says them], their mode): what the start lacks besides the values of the
    preset EXC names, looked at with a stand-in for each (PLACEHOLDER_VALUES) - one list for everything the start
    lacks, not the values first and the rest in the next refusal. ([], None) when that cannot be told."""
    if any(spec.get("kind", "text") not in PLACEHOLDER_VALUES for _, spec in exc.unset):
        return [], None
    at = argv.index("--") if "--" in argv else len(argv)
    stand_in = [word for name, spec in exc.unset
                for word in ("--preset-value", f"{name}={PLACEHOLDER_VALUES[spec.get('kind', 'text')]}")]
    probe = [*[w for w in argv[:at] if w not in ("--fix", "-fx", "--dry-run")], *stand_in, "--fix-plan", *argv[at:]]
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = launch(probe)
        plan = json.loads(out.getvalue())
    except (Exception, SystemExit):  # noqa: BLE001 - nothing more can be said: the values alone are the plan
        return [], None
    return (plan["fixes"], plan.get("mode")) if status == 0 else ([], None)


def preset_values_asked(exc, argv):
    """(ARGV with the values of the preset EXC names, None): asked on a terminal, one question each, the answer put
    in as --preset-value NAME=ANSWER; or (ARGV, status) for --fix-plan (the plan printed, status 0). Without a terminal,
    or when an answer is left empty: the refusal as before, now ending with the command that gives each - and in a
    dry run the plan's fixes as one JSON line, as every refusal with fixes."""
    typed = list(argv)
    items = preset_value_fixes(exc, typed)
    head = typed[:typed.index("--")] if "--" in typed else typed
    mode = MODES.DEFAULT
    if "--fix-plan" in head or "-fp" in head or "--dry-run" in head or not FIXES.on_terminal():
        rest, rest_mode = plan_beside_values(exc, typed)
        items, mode = items + [item for item in rest if item["id"] not in {i["id"] for i in items}], rest_mode or mode
    if "--fix-plan" in head or "-fp" in head:
        print(json.dumps(FIXES.plan_json(items, mode, FIXES.QUESTIONS[0]), indent=1))
        return argv, 0
    if "--dry-run" in head:
        print(json.dumps({"refused": str(exc), "fixes": FIXES.plan_json(items, mode, FIXES.QUESTIONS[0])["fixes"]}))
        raise exc
    if not FIXES.on_terminal():
        raise ValueError(FIXES.refusal(str(exc), FIXES.judge(items, mode), flag=None)) from None
    answers = []
    for name, spec in exc.unset:
        print(f"agent-sandbox: the preset {exc.preset} needs {printable(str(spec.get('label', name)))}"
              + (f" ({printable(str(spec['hint']))})" if spec.get("hint") else ""), file=sys.stderr)
        print(f"agent-sandbox: {name}: ", end="", file=sys.stderr, flush=True)
        try:
            answer = input().strip()
        except EOFError:
            answer = ""
        if not answer:
            raise ValueError(FIXES.refusal(str(exc), items, flag=None)) from None
        answers += ["--preset-value", f"{name}={answer}"]
    at = argv.index("--") if "--" in argv else len(argv)
    return [*argv[:at], *answers, *argv[at:]], None


def launch(argv, floor_by=None, preset_bridge=None, preset_catalogs=None):
    """The start ARGV (launch_once), with what it lacks offered instead of only refused (fixes.py): a refusal that
    carries fixes - its image not built, an MCP server not added, a toolchain not in the store, an identity - is
    put together with everything else the start lacks (missing_ahead) into one plan; on a terminal the human is
    asked (your default fix_questions: all at once, or each), --fix and --fix-only do it without asking, and the
    start is tried again when everything it needs was done. Without a terminal and without --fix, declined, or
    with only what sandbox-ai cannot do: the refusal as before, ending with the commands that fix it. --fix-plan
    prints the plan as JSON and starts nothing. A fix is never tried twice. PRESET_CATALOGS: launch_once's."""
    attempted, state = [], {}
    for _round in range(FIX_ROUNDS + 1):
        state.clear()
        try:
            try:
                return launch_once(argv, floor_by, preset_bridge, state, preset_catalogs)
            except BaseException as exc:  # (the lookup begun before the checks, not ended yet: lookup_ahead)
                settle_lookup(state.pop("lookup", None), stop=not isinstance(exc, Exception))
                raise
        except OSError as exc:
            # A file where the start needs a folder (explain_os_error): moved aside after one question, and the start
            # is tried again - not only "mv ... then start again" to copy.
            if not moved_aside(exc, state.get("a"), attempted):
                raise
            continue
        except ValueError as exc:
            if getattr(exc, "unset", None):
                # Values of the preset that only the human can give (a task, a target): asked on a terminal, else a
                # fix of the plan (manual) with the command that gives it - never a bare refusal.
                argv, done = preset_values_asked(exc, argv)
                if done is not None:
                    return done
                continue
            a = state.get("a") or (state.get("early") if getattr(exc, "early", False) else None)
            if not getattr(exc, "fixes", None) and a is not None:
                # A refusal of a module that names its own fix (a secret not kept: "keep one with: sandbox-ai
                # secrets set NAME") carries it here (fixes.recognised): offered like every other.
                with contextlib.suppress(AttributeError, TypeError):
                    exc.fixes = FIXES.recognised(str(exc))
            if not getattr(exc, "fixes", None) or a is None:
                raise
            # A refusal that no fix lifts is said first: nothing is offered (a build of minutes) for a start that is
            # refused once it is there - the dry run, the plan and the questions alike.
            early = bool(getattr(exc, "early", False))  # (the project file: A's options are not complete yet)
            refused = None if early else refusal_ahead(a)
            if refused is not None:
                raise refused from None
            if a.dry_run and not getattr(a, "fix_plan", False):
                # Nothing is made, asked or looked up in a dry run, and its refusal is as it was: the app's and the
                # web interface's checks read it, often (--fix-plan is the plan for them). The refusal's own fixes -
                # nothing looked ahead - go to standard output as one JSON line, {"refused", "fixes"}: the app's
                # check of a Board offers a way to start that the refusal names (start without --dns) at once.
                try:
                    typed = [w for w in FIXES.without_options(canonical_options(list(argv))) if w != "--dry-run"]
                    own = FIXES.plan_json(FIXES.with_starts(exc.fixes, typed), getattr(a, "mode", None)
                                          or MODES.DEFAULT, FIXES.QUESTIONS[0])
                    print(json.dumps({"refused": str(exc), "fixes": own["fixes"]}))
                except Exception as failed:  # noqa: BLE001 - the refusal is what is said; its fixes line is extra
                    LOG.debug("fixes", "the dry run's refusal has no fixes line", failed)
                raise
            message = str(exc)
            mode = getattr(a, "mode", None) or MODES.DEFAULT
            if internal_start(a):
                # A session's supervisor, an MCP server's own sandbox: nobody to ask, nothing fixed by itself - the
                # refusal with its commands (the start that made it relays what it says).
                raise ValueError(FIXES.refusal(message, FIXES.judge(exc.fixes, mode), flag=None)) from None
            # A name no start takes is said first: nothing is fixed (a build of minutes) for a start refused then.
            for name in ([] if early else getattr(a, "mcp", None) or []):
                check_mcp_name(name)
            # (the start's options in their long forms: a fix that changes them - add --with claude - names them so)
            argv = canonical_options(list(argv))
            fixes = FIXES.with_starts(exc.fixes if early else start_fixes(a, exc.fixes, getattr(exc, "checked", None)),
                                      FIXES.without_options(argv))
            questions = state.get("defaults", {}).get("fix_questions") or FIXES.QUESTIONS[0]
            if getattr(a, "fix_plan", False):
                print(json.dumps(FIXES.plan_json(fixes, mode, questions), indent=1))
                return 0
            LOG.info("fixes", "the start lacks: " + "; ".join(
                f"{item['id']} ({item['verdict']})" for item in FIXES.judge(fixes, mode)))
            done = FIXES.resolve(message, fixes, mode=mode, questions=questions, fix_all=bool(a.fix),
                                 only=list(a.fix_only or []), attempted=attempted, printable=printable)
            attempted += done
            LOG.info("fixes", f"done: {', '.join(done)}; the start is tried again")
            forget_planned_remote()
            argv = confirmed_argv(a, argv)  # (a wildcard confirmed on the way is not asked about again)
            changed = [item for item in fixes if item["id"] in done and item.get("options")]
            if changed:  # a way to go on that was chosen: the start's own options, as the session keeps them too
                argv = FIXES.start_options(argv, changed)
                print("agent-sandbox: going on as: " + printable(FIXES.command_text(["sandbox-ai", *argv])),
                      file=sys.stderr)
            else:
                print("agent-sandbox: what the start lacked is there now: it goes on", file=sys.stderr)
    raise ValueError("the start still lacks something after its fixes ran; see what it said above")


KIND_ORDER = ("option", "project", "tool", "folder", "image", "variant", "service", "toolchain", "identity", "vpn",
              "llm", "mcp-image", "mcp", "mcp-update", "mcp-network", "kit", "host", "secret", "publish", "plugin",
              "device", "login")


def check_mcp_name(name):
    """ValueError for an --mcp NAME no start takes; a catalog's PREFIX:NAME (what `mcp add` takes) is told the name
    a start takes and the add."""
    if re.fullmatch(MCP_NAME, str(name)):
        return
    prefix, _, bare = str(name).partition(":")
    hint = (f" - a start takes the server's name: --mcp {bare} (added with: sandbox-ai mcp add {name})"
            if prefix and re.fullmatch(MCP_NAME, prefix) and re.fullmatch(MCP_NAME, bare) else "")
    raise ValueError(f"--mcp NAME: 1-32 letters, digits, '_' or '-': {name!r}{hint}")


def refusal_ahead(a):
    """The refusal of a check that no fix changes - the other agents' (check_companions, add_helpers: OpenCode beside
    OpenCode 2, another agent with --offline or --llm, a helper without a login) - for the start A, whose refusal
    carried fixes; None when they pass (what they print is said by the start itself, later)."""
    for check in (check_companions, add_helpers):
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                check(a)
        except ValueError as exc:
            if not getattr(exc, "fixes", None):
                return exc
        except Exception as exc:  # noqa: BLE001 - only for the order: the start itself says what is wrong
            LOG.debug("fixes", "a check ahead of the fixes failed", exc)
    return None


def start_fixes(a, known, checked=None):
    """Everything the start A lacks, as one plan: KNOWN (the fixes of the refusal that stopped it) and what the
    checks after it would have refused too (missing_ahead; CHECKED: the check that refused, not run again), each
    once, in the order they are done - what others need first (an image before a login in it)."""
    fixes = FIXES.unique([*known, *missing_ahead(a, {item["id"] for item in known}, checked)])
    # A variant that is not made yet builds its own image (its commands end in the build): that image's own fix would
    # run first and fail ("no variant gcc"), so it goes - the variant's fix is the one that makes it.
    made = {item["name"] for item in fixes if item["kind"] == "variant" and item["verdict"] == "offered"}
    fixes = [item for item in fixes if not (item["kind"] == "image" and any(
        item["commands"] == [["sandbox-ai", "build", "--variant", name]] for name in made))]
    return sorted(fixes, key=lambda item: KIND_ORDER.index(item["kind"]) if item["kind"] in KIND_ORDER
                  else len(KIND_ORDER))


def missing_ahead(a, known=(), checked=None):
    """The fixes of what the start A lacks beyond the refusal that stopped it: the launcher's own checks, each run
    on A now and asked only for the fixes its refusal carries (a start refuses the first thing it finds; the plan
    lists everything at once). A check that fails otherwise says so when the start is tried again; nothing is made
    here (a.fix_collect: no image is built on the way). The login of the start's agent joins it when the host has
    none (not needed: the start goes on without it)."""
    found = []
    a.fix_collect = True

    def mcp_servers():
        if checked == "mcp":  # (the refusal that stopped the start is this check's own: it said all it finds)
            return
        if not getattr(a, "helper_definitions", None):
            add_helpers(a)
        check_mcp_names(a)

    def browser(_a):
        # (Tor Browser's check reads the --vpn profile that the start's own check puts on A later: read here)
        if getattr(a, "browser", None) and getattr(a, "vpn", None) and not getattr(a, "vpn_profile", None):
            try:
                a.vpn_profile = load_vpn_module().load_profile(a.vpn)
            except Exception:  # noqa: BLE001 - a --vpn not there yet: its own check here offers it, and the browser
                return  # is checked with it at the start (no "a Tor profile" ways beside the fix that makes it)
        check_browser(a)
    for check in (check_mounts, plan_toolchains, check_identity, check_image_variant, check_kits_there,
                  check_enable_agents, check_cairn, mcp_servers,
                  lambda _a: load_vpn_module().load_profile(a.vpn) if getattr(a, "vpn", None) else None,
                  lambda _a: load_llm_module().selection(a) if getattr(a, "llm", None) else None,
                  check_services, check_publish, browser):
        try:
            check(a) if check is not mcp_servers else check()
        except ValueError as exc:
            fixes = getattr(exc, "fixes", None) or FIXES.recognised(str(exc))
            found += [item for item in fixes if item["id"] not in known]
            if not fixes:
                LOG.debug("fixes", f"looking ahead: {str(exc).splitlines()[0][:300]}")
        except Exception as exc:  # noqa: BLE001 - only for the plan: the start itself says what is wrong
            LOG.debug("fixes", "looking ahead for what the start lacks failed", exc)
    return found + late_fixes(a, known) + optional_fixes(a)


def lacking_tools(a):
    """The host tools the start A needs that are not installed (Podman; the bwrap backend's own, tmux for its
    session): [] when all are there."""
    required = ["podman"] if a.backend == "podman" else ["bwrap", "firejail", "nft", "setpriv", "newuidmap", "newgidmap"] + ([] if a.offline else ["slirp4netns"])
    if (a.tmux or a.tmux_socket_dir) and not a.probe and a.backend == "bwrap":
        required.append("tmux")
    return [tool for tool in required if not shutil.which(tool)]


def unlocked_here(a, secret):
    """The locked secret store unlocked for the start A, which reads SECRET from it: on a terminal, for a start
    that runs (no dry run, no plan), the primary password is asked right here (the store's own question; its agent
    keeps the key for the session's supervisor). False: nobody to ask, or not given."""
    if getattr(a, "dry_run", False) or getattr(a, "fix_collect", False) or not FIXES.on_terminal():
        return False
    try:
        load_secret_store_module().get(secret)
    except ValueError:
        return False
    return True


def late_fixes(a, known=()):
    """The fixes of what a start finds only once it is checked and about to run - the host's own tools (Podman:
    first, nothing else is made without it), the services' images in Podman's store and their secrets
    (services.ready_fixes) - looked at now: listed with the rest, and by --fix-plan, whose dry run gets that far
    never. Before a session is handed to its supervisor, which can ask nobody (dead-end audit r4, Q1)."""
    found = []
    # (Bubblewrap on a Mac: check_platform offers Podman - no Linux tools a Mac cannot have)
    lacking = [] if getattr(a, "probe", False) or os.geteuid() == 0 or (
        sys.platform == "darwin" and a.backend == "bwrap") else lacking_tools(a)
    if lacking and FIXES.tool_fix(lacking)["id"] not in known:
        found.append(FIXES.tool_fix(lacking))
    if getattr(a, "services", None) and not getattr(a, "probe", False):
        try:
            found += [item for item in load_services_module().ready_fixes(a, launcher_namespace())
                      if item["id"] not in known]
        except Exception as exc:  # noqa: BLE001 - a fix looked ahead; the start's own check says what is missing
            LOG.debug("fixes", "the services' fixes were not looked ahead", exc)
    if getattr(a, "ssh_proxy_members", None) and not getattr(a, "probe", False):
        with contextlib.suppress(Exception):  # (the SSH proxy's image: sandbox-ai build ssh)
            found += [item for item in load_ssh_proxy_module().ready_fixes(a, launcher_namespace())
                      if item["id"] not in known]
    for value in getattr(a, "secret_env", None) or []:
        # --secret-env NAME[=SECRET]: read when the sandbox is made (a session's supervisor: no terminal to ask on)
        name, _, secret = str(value).partition("=")
        secret = secret or name
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", secret) or f"secret:{secret}" in known:
            continue
        if name in ("HOME", "PATH", "CODEX_HOME", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                    "XDG_CACHE_HOME"):
            continue  # (a variable of the sandbox's own: the start refuses it - `secrets set` would fix nothing)
        try:
            kept = load_secret_store_module().get(secret, ask=False) is not None
        except Exception as exc:  # noqa: BLE001 - not readable: the start says why when it reads it
            kept = True
            if load_secret_store_module().LOCKED_SAID in str(exc) and not internal_start(a) and \
                    all(item["id"] != "secrets:unlock" for item in found) and "secrets:unlock" not in known and \
                    not unlocked_here(a, secret):
                # Locked: the session's supervisor has no terminal to ask on (dead-end audit r4, Q3) - unlocked
                # where the start was typed (the password asked once, as --api-key asks it), else offered.
                found.append(FIXES.unlock_fix())
        if not kept and all(item["id"] != f"secret:{secret}" for item in found):
            found.append(FIXES.secret_fix(secret, f"--secret-env {value}"))
    if getattr(a, "copy_auth", False) and not getattr(a, "probe", False) and a.agent not in NO_LOGIN_AGENTS and \
            f"login:{a.agent}" not in known:
        # --copy-auth with no login to copy (prepare_home refuses it): logged in now, in this terminal - the login
        # store's is what --copy-auth copies then (auth_sources)
        try:
            source = auth_sources(a.agent)[0][0]
            if not source.is_file():
                found.append(FIXES.fix("login", a.agent, f"--copy-auth: there is no {a.agent} login to copy "
                                       f"({printable(str(source))})", "log in now inside a sandbox, in this terminal "
                                       "(kept for all its sandboxes)",
                                       [["sandbox-ai", "login", a.agent, "--backend", a.backend]], terminal=True))
        except Exception as exc:  # noqa: BLE001 - a fix looked ahead; prepare_home refuses a missing login itself
            LOG.debug("fixes", f"--copy-auth: the {a.agent} login was not looked for", exc)
    return found


def llm_fix(a):
    """The fix (fixes.py) for the --llm server of a start that did not answer (llm.unreachable_fix): not needed, said
    with its command; never asked for by a dry run (no request is made for one)."""
    if getattr(a, "dry_run", False) or not getattr(a, "llm", None):
        return None
    return load_llm_module().unreachable_fix(a)


UDEV_RULES = "/etc/udev/rules.d/70-sandbox-ai.rules"


def udev_fix(path):
    """The fix (fixes.py) for the device PATH your user cannot open directly (the sandbox keeps no supplementary
    groups): a udev rule that gives your user the device (TAG+="uaccess", by its USB IDs), udev told and the
    device triggered - root's commands, shown, never run. None where no rule can be named (no USB IDs)."""
    rule = udev_hint(path)
    if rule is None:
        return None
    return FIXES.fix("device", str(path), f"your user cannot open {path} directly, so the agent cannot either",
                     "give your user the device with a udev rule, then replug it",
                     [["sudo", "sh", "-c", f"echo {shlex.quote(rule)} >> {UDEV_RULES}"],
                      ["sudo", "udevadm", "control", "--reload"], ["sudo", "udevadm", "trigger"]],
                     needed=False, manual=FIXES.ROOT_WHY)


def device_fixes(a):
    """The fixes (fixes.py) for the --device nodes of the start A your user cannot open (udev_fix): not needed - the
    start goes on, the agent cannot open them until the rule is there."""
    found = []
    for path, kind in devices(a):
        if kind in ("cdi", "dir"):
            continue
        with contextlib.suppress(OSError):
            if not device_access(path):
                item = udev_fix(path)
                if item is not None:
                    found.append(item)
    return found


def mcp_newer(a):
    """[(name, newer)] of the --mcp servers of the start A (of your mcp.json, from a catalog) whose catalog pins a
    newer image than they run, as that catalog was last read here (mcp.newer_pin: nothing downloaded)."""
    names = [name for name in dict.fromkeys(getattr(a, "mcp", None) or []) if re.fullmatch(MCP_NAME, str(name))]
    if not names:
        return []
    mcp = load_mcp_module()
    try:
        mine = mcp.read_config()[1]
        servers = mcp.validated({name: mine[name] for name in names if name in mine}, mcp.config_file())
    except (OSError, ValueError):
        return []
    project = getattr(a, "project_document", None)
    named = (project.get("mcp_servers") or {}) if isinstance(project, dict) else {}
    found = []
    for name, definition in servers.items():
        if name in named:  # (a project file's server of the name is the one the start runs)
            continue
        newer = mcp.newer_pin(definition)
        if newer:
            found.append((name, newer))
    return found


def mcp_auto_update_on(a):
    """Whether the start A updates its catalog MCP servers by itself (mcp_auto_update): yes, unless the administrator's
    policy says false (it wins) or your defaults do. Not in a dry run (nothing is pulled or written by a check)."""
    return not getattr(a, "dry_run", False) and getattr(a, "policy_mcp_auto_update", None) is not False \
        and getattr(a, "mcp_auto_update_default", None) is not False


def mcp_auto_update(a, names):
    """The start A's update of its --mcp servers NAMES of your mcp.json (not a project file's, not a helper's) whose
    signed catalog pins a newer image (mcp.auto_update: pulled by its digest, the rest of the definition kept), each
    said in one line on stderr; a failure is said with the old hint and never stops the start. In every security mode
    (it is signed and reviewed; the same as mcp update)."""
    if not mcp_auto_update_on(a):
        return []
    project = getattr(a, "project_document", None)
    named = (project.get("mcp_servers") or {}) if isinstance(project, dict) else {}
    own = [name for name in names if name not in named and name not in (getattr(a, "helper_definitions", None) or {})]
    if not own:
        return []
    mcp = load_mcp_module()
    try:
        return mcp.auto_update(own, out=lambda line: print(f"agent-sandbox: {line}", file=sys.stderr),
                               say=lambda line: print(f"agent-sandbox: {line}", file=sys.stderr),
                               mode=getattr(a, "mode", None))
    except Exception as exc:  # noqa: BLE001 - the start goes on with the images it has
        LOG.warning("mcp", "the update of the MCP servers at the start did not happen", exc)
        return []


def mcp_update_notes(a):
    """What a start says of its MCP servers whose catalog pins a newer image (mcp_newer): the command that takes it."""
    return [load_mcp_module().newer_text(name, newer) for name, newer in mcp_newer(a)]


def mcp_update_fixes(a):
    """The fixes (fixes.py) of the start A's MCP servers whose catalog pins a newer image (mcp_newer): `mcp update
    NAME --yes` - the catalog read again and its signature checked, the image pulled by its digest, its folders,
    variables, limits and network kept. Not needed: the start goes on with the image it has. One of an unsigned
    catalog is unsigned (refused in the modes high and paranoid: fixes.judge)."""
    found = []
    for name, newer in mcp_newer(a):
        parts = [f"{key} {load_mcp_module().short_pin(newer[key][0])}" for key in ("image", "rootfs") if key in newer]
        found.append(FIXES.fix("mcp-update", name, f"the MCP server {name} runs an older " + " and ".join(parts)
                               + f" than its {'signed ' if newer['signed'] else 'unsigned '}catalog pins",
                               "take the newer image (its signature checked again; its folders, variables, limits "
                               "and network stay)",
                               [["sandbox-ai", "mcp", "update", name, "--yes",
                                 *([] if newer["signed"] else ["--unsigned"])]],
                               duration="a download", unsigned=not newer["signed"], needed=False))
    return found


def mcp_switch_fixes(a, mcp=None):
    """The fixes (mcp.switch_fixes) that keep the start A's egress-all servers whose target is your own to it: offered
    at the start (offer_network_switch), in --fix-plan, and with everything else a refused start lacks. A server the
    start links to a service runs as targets for it already (mcp.linked_network): none for it."""
    names = [name for name in dict.fromkeys(getattr(a, "mcp", None) or [])
             if name not in (load_mcp_module().start_links(a) if getattr(a, "mcp_service", None) else {})]
    if not names or getattr(a, "probe", False) or getattr(a, "mcp_socket_dir", None):
        return []
    mcp = mcp or load_mcp_module()
    found = mcp.switch_fixes(mcp.definitions(getattr(a, "project_document", None)), names)
    return [item for item in found if isinstance(item, dict)] if isinstance(found, list) else []


def offer_network_switch(a, mcp, names, servers, terminal=None, read=None, run=None):
    """The start A's offer to keep an egress-all server whose target is your own to it (mcp.switch_fixes: "frida
    reaches the whole internet but needs only 192.168.1.33:27042: keep it to that?"), as a start offers what it lacks:
    on a terminal asked (your fix_questions: all at once, or each), --fix (or --fix-only mcp-network:NAME) takes what
    is offered without asking, without a terminal the command is said. One whose target is not known is only shown
    (it would reach nothing). Never in a dry run, a --fix-plan (the plan lists it), or a start nobody typed. Returns
    True when a definition changed (the start reads them again)."""
    if a.dry_run or getattr(a, "fix_plan", False) or internal_start(a):
        return False
    try:
        fixes = mcp_switch_fixes(a, mcp)
    except (OSError, ValueError, AttributeError, TypeError):
        return False
    if not fixes:
        return False
    offered = [item for item in fixes if item["verdict"] == "offered"]
    for item in fixes:
        if item["verdict"] != "offered":
            print(f"agent-sandbox: note: {printable(item['missing'])}; {printable(item['why'])}", file=sys.stderr)
    only = set(getattr(a, "fix_only", None) or [])
    terminal = FIXES.on_terminal() if terminal is None else terminal
    if getattr(a, "fix", False) or only:
        chosen = [item for item in offered if getattr(a, "fix", False) or item["id"] in only]
    elif terminal and offered:
        questions = fix_questions_default()
        chosen = []
        groups = [[item] for item in offered] if questions == "each" else [offered]
        for group in groups:
            for item in group:
                print(f"agent-sandbox: {printable(item['missing'])}", file=sys.stderr)
            reply = FIXES.answer(("Keep it to that" if len(group) == 1 else f"Keep these {len(group)} to theirs")
                                 + " (--network targets)? [Y/n]", read)
            if reply is not None and reply in FIXES.YES:
                chosen += group
    else:
        chosen = []
    for item in offered:
        if item not in chosen:
            print(f"agent-sandbox: note: {printable(item['missing'])}: "
                  + FIXES.command_text(item["commands"][0]) + " keeps it to that", file=sys.stderr)
    changed = False
    for item in chosen:
        status, tail = (run or FIXES.run_one)(item["commands"][0])
        if status == 0:
            changed = True
            print(f"agent-sandbox: {printable(item['missing'])}: kept to that (--network targets)", file=sys.stderr)
        else:
            print(f"agent-sandbox: warning: {FIXES.command_text(item['commands'][0])} failed: "
                  + printable(" ".join(tail)[-300:]), file=sys.stderr)
    return changed


def optional_fixes(a):
    """The fixes of what the start A goes on without, offered with what it needs (never a reason to stop): a Git
    login left out because its secret is no access token, the plugins its kits declare, their hooks that are
    not approved, the agent's login, a newer image of its MCP servers."""
    found = []
    for check in (git_login_fixes, plugin_fix, hook_fixes, plugin_hook_fixes, kit_needs_fixes, login_fix,
                  added_login_fixes, device_fixes,
                  llm_fix, mcp_update_fixes, mcp_switch_fixes, machine_size_fix, limits_session_fix):
        try:
            items = check(a)
            found += items if isinstance(items, list) else [items] if items is not None else []
        except Exception as exc:  # noqa: BLE001 - what the start goes on without: never a reason to stop
            LOG.debug("fixes", f"{check.__name__} found nothing: it failed", exc)
    return found


def limits_session_fix(a):
    """The fix of a start A whose --memory, --swap, --cpus or --pids would not hold for want of a systemd user session
    (enforced_limits: rootless Podman falls back to cgroupfs, Bubblewrap has no scope): a session kept for your user,
    `loginctl enable-linger` (your own user's: no root on most systems). None where the limits hold, another machine's
    Podman runs it or this host has no loginctl or systemd does not run it (a container: enable-linger fails there).
    The start goes on without it (dead-end round R29: the note said "`loginctl enable-linger` or a desktop login
    provides one" and the start went on without its limits)."""
    if not resource_limits(a) or not local_engine(a) or user_manager_running() or not shutil.which("loginctl") \
            or not systemd_booted():
        return None
    return FIXES.fix("host", "linger-limits", "no systemd user session here: --memory, --swap, --cpus and --pids "
                     "are not enforced", "keep a systemd user session for your user (loginctl enable-linger), so "
                     "that the limits hold", [["loginctl", "enable-linger"]], duration="seconds", needed=False)


LIMITS_SESSION_ASKED = "linger-limits-asked"  # in sandbox-ai's state folder: asked once (its note says it after)


def offer_limits_session(a, terminal=None, read=None, run=None, wait=5.0):
    """limits_session_fix offered at the start A: asked once on a terminal (LIMITS_SESSION_ASKED: the next starts say
    the note only; --fix-only host:linger-limits does it whenever given) and run here, then up to WAIT seconds for the
    session's bus - the start goes on either way, its limits held when it came (enforced_limits asks again). Not in a
    dry run, a --fix-plan (optional_fixes lists it), a probe or a start nobody typed. True when the limits hold now."""
    if a.dry_run or getattr(a, "fix_plan", False) or internal_start(a) or getattr(a, "probe", False):
        return False
    item = limits_session_fix(a)
    if item is None:
        return False
    marker = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / \
        LIMITS_SESSION_ASKED
    if item["id"] in set(getattr(a, "fix_only", None) or []):
        status = (run or FIXES.run_one)(item["commands"][0], False)[0]
    else:
        if marker.exists() or not (FIXES.on_terminal() if terminal is None else terminal):
            return False
        with contextlib.suppress(OSError):
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ\n", time.gmtime()))
        status = FIXES.step_offered(f"{item['missing']}: {item['title']}", item["commands"][0], read=read,
                                    terminal=terminal, run_command=run)
    if status is None:
        return False
    deadline = time.monotonic() + wait
    while status == 0 and not user_manager_running() and time.monotonic() < deadline:
        time.sleep(0.2)
    if status == 0 and user_manager_running():
        return True
    print("agent-sandbox: warning: still no systemd user session (loginctl enable-linger "
          + ("ended with status " + str(status) if status else "is done, but no session bus came: the package "
             "dbus-user-session gives it") + "): the limits are not enforced in this start", file=sys.stderr)
    return False


def machine_size_fix(a):
    """macOS: the fix of podman machine's VM when the start A's --memory is more than it has (machine_room), else
    None; the start goes on without it (its limit does not hold then)."""
    if sys.platform != "darwin" or a.podman_url or a.backend != "podman":
        return None
    memory = resource_limits(a).get("memory")
    return machine_room(memory=size_bytes(memory)) if memory else None


def offer_machine_room(a, terminal=None, read=None, run=None):
    """macOS: a start whose --memory is more than podman machine's VM has is said so at once, with the VM's
    enlargement (machine_size_fix): asked on a terminal (No first - it stops every sandbox there, the question names
    them), done by --fix-only engine:machine-size, else its commands as a block (the app and the web interface offer
    them). The start goes on either way. Not in a dry run, a --fix-plan (optional_fixes lists it) or a start nobody
    typed. True when the machine was enlarged."""
    global _machine
    if a.dry_run or getattr(a, "fix_plan", False) or internal_start(a) or getattr(a, "probe", False):
        return False
    try:
        item = machine_size_fix(a)
    except (OSError, ValueError) as exc:
        LOG.debug("machine", "podman machine's size was not compared", exc)
        return False
    if item is None:
        return False
    print(f"agent-sandbox: warning: {printable(item['missing'])}", file=sys.stderr)
    if item["verdict"] != "offered":
        print(f"agent-sandbox: note: {printable(item['title'])} - {printable(item['why'])}", file=sys.stderr)
        return False
    terminal = FIXES.on_terminal() if terminal is None else terminal
    if item["id"] in set(getattr(a, "fix_only", None) or []):
        wanted = True
    elif terminal:
        reply = FIXES.answer(f"{item['title'][:1].upper()}{item['title'][1:]} now? It {item['security'][3:]} "
                             "[y/N]", read)
        wanted = reply in ("y", "yes", "j", "ja")
    else:
        print("agent-sandbox: " + printable(machine_room_block(item, "start it again")), file=sys.stderr)
        return False
    if not wanted:
        print("agent-sandbox: note: podman machine left as it is; --fix-only engine:machine-size enlarges it at the "
              "next start, a smaller --memory fits it", file=sys.stderr)
        return False
    for command in item["commands"]:
        status, tail = (run or FIXES.run_one)(command)
        if status != 0:
            print(f"agent-sandbox: warning: {FIXES.command_text(command)} failed: "
                  + printable(" ".join(tail)[-300:]), file=sys.stderr)
            return False
    _machine = None  # (asked again: its new size)
    print(f"agent-sandbox: {printable(item['title'].split(' (')[0])}: done", file=sys.stderr)
    return True


GIT_LOGIN_SECRET = RUNTIME.LazyRegex(r"left out: (?:the secret (?P<bad>[A-Za-z0-9_.-]+) is no access token - (?P<why>.*) "
                              r"\(enter it again|no secret (?P<none>[A-Za-z0-9_.-]+) \()")


def git_login_fixes(a):
    """The fixes (fixes.py) for the Git logins this start leaves out because their secret is no access token, or is
    not there (registry_git_tokens' notes): the secret entered again, in this terminal. Not needed: the start goes
    on without that login (a push there is refused)."""
    found = []
    for note in registry_git_tokens(a)[1]:
        match = GIT_LOGIN_SECRET.search(note)
        if not match:
            continue
        name = match["bad"] or match["none"]
        what = (f"the secret {name} is no access token ({match['why']}): its Git login is left out" if match["bad"]
                else f"there is no secret {name}: its Git login is left out")
        found.append(FIXES.fix("secret", name, what, "enter it again, in this terminal (a line break or a blank "
                               "pasted with it is the usual cause)" if match["bad"] else
                               "keep it, in this terminal", [["sandbox-ai", "secrets", "set", name]],
                               terminal=True, needed=False))
    return found


def lookup_groups(a, llm=True):
    """(wanted, remembered, the --llm server's) of the start A: the names its lookup in Podman's network asks - the
    allowed names not remembered from its approvals, those remembered (apply_remembered_pins), the --llm server's
    (none asked for without LLM)."""
    allowed = allowed_hosts(a)
    remembered = [name for name in getattr(a, "remembered_hosts", []) if name in allowed]
    return ([name for name in allowed if name not in remembered], remembered,
            load_llm_module().pinned_names(a) if a.llm and llm else [])


def lookup_key(a, groups):
    """What the lookup of GROUPS (lookup_groups) asks of the start A: the names, Podman's command, the network and
    the image - one ahead (lookup_ahead) is taken only where the start asks the same."""
    return (tuple(tuple(group) for group in groups), tuple(podman_command(a)), a.network or POD_NETWORK, a.image)


def lookup_ahead(a):
    """The start A's lookup of its allowed names in Podman's network (looked_up_together: one container for all of
    them), begun now in a thread of its own - before the start's checks (validate), which take about as long (on a
    Mac its ~170 ms ran after them, alone: performance round 0.2.92 start p2) - for taken_lookup at the place the
    start looks them up. None where the start looks nothing up there itself: Bubblewrap, --vpn (through its tunnel),
    a dry run, --fix-plan, a session's terminal (its supervisor looks them up), root, no names - or a name that is
    no host name (validate refuses it: nothing is asked of DNS for it)."""
    if a.backend != "podman" or a.vpn or a.dry_run or getattr(a, "fix_plan", False) or detachable(a) \
            or os.geteuid() == 0:
        return None
    groups = lookup_groups(a)
    names = [name for group in groups for name in group]
    if not names or not all(isinstance(name, str) and len(name) <= 253 and re.fullmatch(
            r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", name) and all(re.fullmatch(
                r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part) for part in name.split(".")) for name in names):
        return None
    # (its options as they are now: the checks go on changing A meanwhile; its client, for settle_lookup's STOP)
    target = {"a": copy.copy(a), "lock": threading.Lock()}

    def run(command, check=False, timeout=None, capture_output=False, **options):  # (subprocess.run's)
        if capture_output:
            options.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with target["lock"]:
            if target.get("stopped"):
                raise OSError("the start ended before its lookup began")
            process = target["process"] = subprocess.Popen(command, **options)
            target["name"] = command[command.index("--name") + 1]
        with process:
            try:
                out, err = process.communicate(timeout=timeout)
            except BaseException:
                process.kill()
                raise
        if check and process.returncode:
            raise subprocess.CalledProcessError(process.returncode, command, out, err)
        return subprocess.CompletedProcess(command, process.returncode, out, err)
    target["a"].lookup_run = run  # (resolve_pod_hosts: its client run so; A's own later lookups as before)
    resolve = lambda names: resolve_pod_hosts(target["a"], names)  # noqa: E731
    return {"key": lookup_key(a, groups), "target": target,
            "result": in_background(lambda: looked_up_together(resolve, *groups, ahead=True),
                                    what="looking up the allowed host names while the start's checks run")}


def settle_lookup(early, stop=False):
    """Ends the lookup EARLY (lookup_ahead) not taken or not waited for yet: waited for, its answer unused - with
    STOP (Ctrl+C, a signal: the start ends now) its client is ended at once and its container removed, as on the
    main thread (resolve_pod_hosts). No lookup outlives the start. None."""
    if early is None:
        return None
    if not stop:
        with contextlib.suppress(Exception):  # (its failure is the start's no longer)
            early["result"]()
        return None
    target = early["target"]
    with target["lock"]:
        target["stopped"] = True
        process = target.get("process")
    if process is not None and process.poll() is None:
        with contextlib.suppress(OSError):
            process.kill()
        remove_lookup(target["a"], target["name"])
    return None


def taken_lookup(a, early, groups):
    """The lookup EARLY (lookup_ahead) for the start A whose names come in GROUPS now: the function its thread gives
    (looked_up_ahead takes it), what it asks later asked with A - where A asks the same (lookup_key: the checks
    changed nothing of it); else None once it has ended (settle_lookup), the names asked as before."""
    if early is None:
        return None
    if early["key"] != lookup_key(a, groups):
        return settle_lookup(early)
    early["target"]["a"] = a
    return early["result"]


def launch_once(argv, floor_by=None, preset_bridge=None, state=None, preset_catalogs=None):
    # STATE (launch's): gets "a", the start's options as far as they were read, and "defaults", your defaults.
    # FLOOR_BY: the floor that chose the mode of this start (the launch below), for MODES.check (--ask allow).
    # --preset NAME: its options right after the agent (the command line wins), its first task as the agent's
    # arguments; then everything is checked as if typed. PRESET_BRIDGE: the bridge the preset proposes (the launch
    # below: its options are the preset's already), made only once the start runs and the human confirms it.
    # PRESET_CATALOGS: {server: catalog prefix} the preset chose (the launch below: its options are the preset's).
    preset_notes, bridges, preset_warnings, catalogs = [], [], [], {}
    typed = canonical_options(list(argv))  # (option_origin: what the start itself gave, before its preset's)
    argv, preset_mode = load_presets_module().apply(canonical_options(list(argv)), canonical=canonical_options,
                                                    with_mode=True, notes=preset_notes,
                                                    credential=copies_credential, private=private_source,
                                                    code_env=lambda options, given: load_mcp_module().code_env_in(
                                                        options, given), bridges=bridges,
                                                    warnings=preset_warnings, catalogs=catalogs)
    preset_bridge = bridges[0] if bridges else preset_bridge
    preset_catalogs = catalogs or preset_catalogs or {}
    for note in preset_notes:
        print(f"agent-sandbox: note: {printable(note)}", file=sys.stderr)
    # A preset of an extra directory: in a built-in one's place, the secrets of yours it hands on and where to.
    for warning in preset_warnings:
        print(f"agent-sandbox: warning: {printable(warning)}", file=sys.stderr)
    argv = canonical_options(argv)
    if preset_mode:
        MODES.check_name(preset_mode, "the preset's --mode")
    a = parse_args(argv)
    check_user_homes(a)  # (before the project file: its path is a ~user too)
    if state is not None:
        state["early"] = a  # (as far as it is read: a project file refused below is offered to be trusted - launch)
    a.offer_project = True  # (its refusal carries what lifts it: load_project_config; the call stays as it was)
    config_path, document = load_project_config(a)
    project_text = getattr(a, "project_text", None)  # (its bytes, kept for the run's record: project_record)
    # What you kept 'always' in the project file that this start does not read (--no-config, another --config,
    # --last-config): taken in (--take-kept), or said below with the options that add it - never silently dropped.
    if a.take_kept and a.no_take_kept:
        raise ValueError("--take-kept and --no-take-kept: one of them")
    lacking = None if a.no_take_kept else kept_unapplied(a, argv[1:], document)
    if lacking and a.take_kept:
        merged = merge_config(argv, a, {**(document or {}), "options": [
            *((document or {}).get("options") or []), *load_kept_module().tokens(lacking["items"])]})
        a = parse_args(merged)
    else:
        merged = merge_config(argv, a, document) if document else argv
        if document:
            a = parse_args(merged)
    a.kept_lacking, a.kept_taken = (lacking, a.take_kept) if lacking else (None, False)
    if a.fix_plan:
        a.dry_run = True  # (--fix-plan: the checks of a dry run, then what they lack as JSON; nothing is made)
    try:
        user_defaults = load_user_defaults(a)
    except FIXES.Missing:
        # A --mount whose folder is not there, met while the defaults file is held against the start's trees: the
        # defaults are read against the mounts that are there (a folder that is not there holds no file), and the
        # mount is refused below, once the start's mode is known - with its fix, in the plan of everything it lacks.
        there = copy.copy(a)
        there.mount = [value for value in a.mount if mount_there(value)]
        user_defaults = load_user_defaults(there)
    policy = load_policy()
    if state is not None:
        state.update(a=a, defaults=user_defaults)
    # The security mode's defaults join the options (modes.py); medium, the default, adds none.
    a = MODES.apply(launcher_namespace(), merged, a, document, config_path, user_defaults, policy)
    a.start_options = recorded_options(merged)  # (run.json "start_options": sandbox-ai session parts)
    if a.fix_plan:
        a.dry_run = True
    # The catalogs the preset chose for its servers (mcp:binwalk): what a missing one is added from (mcp_fixes).
    a.preset_catalogs = dict(preset_catalogs)
    if state is not None:
        state["a"] = a
    a.mount = later_mounts_win(a.mount)  # (one per destination: a preset's one yours replaces is never made or asked)
    a.copy = later_copies_win(a.copy)  # (one per file of the HOME, as for --mount: the later one is copied in)
    check_mounts(a)  # (every --mount whose folder is not there, at once and with what makes each: fixes.py)
    floors = [m for m in (preset_mode, getattr(a, "mode_at_least", None)) if m]
    floor = max(floors, key=MODES.rank) if floors else None
    if floor and a.mode_origin != "--mode" and MODES.rank(floor) > MODES.rank(a.mode):
        # A floor (the preset's mode, --mode-at-least): stricter than the project's or your defaults', so it is
        # taken (as if typed). Never lower: a stricter mode they chose stays.
        rest, skip = [], False
        for token in argv[1:]:  # the floor is applied: --mode-at-least goes (it would only say the same again)
            if skip:
                skip = False
            elif token == "--mode-at-least":
                skip = True
            elif not token.startswith("--mode-at-least="):
                rest.append(token)
        return launch([argv[0], "--mode", floor, *rest],
                      floor_by=f"the preset's mode {floor}" if preset_mode == floor else f"--mode-at-least {floor}",
                      preset_bridge=preset_bridge, preset_catalogs=preset_catalogs)
    a.mode_floor = floor_by  # a mode a floor chose is not the human's own choice (MODES.check: --ask allow)
    if floor_by and a.mode_origin == "--mode":
        a.mode_origin = floor_by  # (the --mode the floor gave: said as the floor the human gave, never as --mode)
    # The floor itself, also where the mode chosen is stricter: `sandbox-ai mode` refuses a laxer one below it.
    a.mode_floor_record = {"mode": floor, "by": f"the preset's mode {floor}" if preset_mode == floor
                           else f"--mode-at-least {floor}"} if floor else None
    a.preset_bridge = preset_bridge  # (never from a project file, a kept start or a session's saved options)
    # The checked document is passed on; nothing re-reads the file later.
    a.project_config, a.project_document = (str(config_path) if config_path else None), document
    a.project_text = project_text if config_path else None
    # What the start's own options name (a preset's and the app's included): reach() tells them from the file's.
    a.start_tokens = list(argv)
    a.typed_tokens = typed
    if not a.dry_run and not a.probe and not a.mcp_socket_dir and a.session is None:
        # Which folder the agent works in, and whose configuration applies: the mix-up this prevents is giving
        # --workspace another checkout and getting that one as /work. (A session's supervisor says it, relayed to
        # the terminal that starts it: said once.)
        where = f"agent-sandbox: /work is {printable(a.workspaces[0])}"
        if getattr(a, "cwd_project", None):
            where += " (the project of this directory; what --workspace named follows it)"
        where += f"; configuration: {printable(a.project_config) if a.project_config else 'none'}"
        print(where, file=sys.stderr)
    apply_subnet_defaults(a, user_defaults, str(defaults_file()))
    a.canary_default = user_defaults.get("canaries")  # canary.categories(): after the options and the project file
    a.telemetry_default = user_defaults.get("telemetry")  # telemetry_level(): after the option
    # llm_traffic_mode(), llm_traffic_limit(): after the options
    a.llm_traffic_default, a.llm_traffic_limit_default = (user_defaults.get("llm_traffic"),
                                                          user_defaults.get("llm_traffic_limit"))
    a.name_style_default = user_defaults.get("name_style")  # name_start(): after --name-style
    a.intro_default = user_defaults.get("agent_intro")  # intro_on(): after --intro and --no-intro
    a.redact_activity_default = user_defaults.get("redact_activity")  # redact_activity(): after the options
    a.mcp_auto_update_default = user_defaults.get("mcp_auto_update")  # mcp_auto_update_on(): false keeps the images
    a.budget_default = user_defaults.get("budget")  # run_budget(): after --budget (and the project file's)
    apply_login(a, user_defaults, document)  # --login NAME (the project file's "login"), else the defaults' "login"
    a.usage_limits_default = user_defaults.get("usage_limits")  # usage_limits_settings(): the limits of the answers
    a.file_reads = user_defaults.get("file_reads") or "folders"  # the file log's reads (runtime.FileReads)
    a.connection_bodies = user_defaults.get("connection_bodies") or "all"  # runtime.binary_answer
    # the answers the connection log keeps (answer_settings): body size, media, the TLS debug record
    a.answer_defaults = {key: user_defaults[key] for key in ("response_body_limit", "response_media", "tls_debug",
                                                             "tcp_capture_limit") if key in user_defaults}
    # the workspace checkpoints (checkpoint_plan): after the options
    a.checkpoint_defaults = {key: user_defaults[key] for key in CHECKPOINT_KEYS if key in user_defaults}
    if getattr(a, "ask_timeout", None) is None:  # the option (also the project file's) first, then your default
        a.ask_timeout = user_defaults.get("ask_timeout") or ASK_TIMEOUT_DEFAULT
    a.package_min_age_default = user_defaults.get("package_min_age_days")  # package_guard_config(): your own floor
    a.package_registries_default = user_defaults.get("package_registries")  # package_registries_given(): the base
    a.upstream_ca_default_doc = user_defaults  # upstream_ca_given(): your defaults' upstream_ca, read at the start
    a.decide_settings, a.decide_origins = decide_given(a, user_defaults)  # decide_notes(): after the policy and the mode
    a.pentest_profile_doc = pentest_profile_given(a, user_defaults)  # pentest_effective(): after the policy and the mode
    apply_prompt_library(a, user_defaults)  # --instructions and --prompt (prompts.py), after the options and your defaults
    a.dns_lists_default = user_defaults.get("dns_lists")  # dns_lists_plan(): False, a list of ids, or none (the ticked)
    a.privacy_rules_default = user_defaults.get("privacy_rules")  # privacy_rules_dir(): after --privacy-rules
    if getattr(a, "privacy_writes", None) is None:  # the option (the project file's, the mode's) first, then yours
        a.privacy_writes = user_defaults.get("privacy_writes") or PRIVACY_WRITES[0]
    if getattr(a, "address_by_name", None) is None:  # the option (the project file's) first, then yours
        a.address_by_name = user_defaults.get("address_by_name") or ADDRESS_BY_NAME[0]
        a.address_by_name_default = "address_by_name" in user_defaults  # (origin_of: "your defaults")
    # The administrator's policy binds every way of choosing an option, the project file's and the mode's included.
    check_policy(a, policy)
    # Options may narrow the mode, never widen it; then what it enforces beyond options (approval scope ...).
    MODES.check(launcher_namespace(), a, policy)
    a.host_loopback_address = (host_loopback(a) or {}).get("address")  # (the mode open: said in its note)
    # --toolchain: what it mounts, and its registries (after the mode's check: in high and paranoid they stay closed
    # instead of being refused as --allow-host would be; before validate(), which checks the hosts as any others).
    toolchain_notes = plan_toolchains(a)
    # A wildcard below a shared service given with --allow-host: confirmed by --yes or on a terminal (else validate()
    # refuses it, naming --allow-shared-wildcard); after the policy and the mode, which refuse it without a question.
    confirm_shared_wildcards(a)
    if not a.image_variant:  # (a variant's image is named by check_image_variant: validate asks for it)
        prefetch_image_check(a)  # Podman answers whether the image is there (and outdated) while the start goes on
    # What you approved "always" for this project joins the options before they are checked.
    remembered = [] if a.offline else apply_remembered_approvals(a) if a.max_approval_scope == "always" else \
        held_back_approvals(a)
    again_approved(a)  # (after them: what a resume released again from a question is the agent's name, r4 M2)
    kept_domain_apexes(a)  # (a domain kept always from a question: its apex is the agent's name too, r4 M3)
    again_released(a)  # (what the resume released again: named so in what the start reaches, r5 M2)
    for name in expire_kept(a, user_defaults):
        print(f"agent-sandbox: removed the kept start {printable(name)}: unused for more than "
              f"{user_defaults['keep_days']} days (keep_days in {defaults_file()})", file=sys.stderr)
    expiry_notice(a, user_defaults)
    log_days_notice(a, user_defaults)
    resolve_tmux(a)
    a.start_name = name_start(a)
    notes = [note for note in [resolve_keep(a)] if note]
    prefetch_new_key(a)
    plan_kept_home(a)
    check_image_variant(a)  # before validate: its image checks see the variant's image (or none)
    # The run's id before its checks: what is made for this run alone is named by it (--mcp-service: the instance of
    # a linked MCP server, the services' labels it finds).
    a.run_id = getattr(a, "run_id", None) or (a.pod_name[len("agent-"):] if a.pod_name
                                              else f"{a.agent}-{os.urandom(4).hex()}")
    # Remote folders (sshfs://): a mount point of sandbox-ai's own for each, in their place - checked as any folder.
    plan_remote_mounts(a)
    early_lookup = lookup_ahead(a)  # (its container runs while the checks do: taken below where they changed nothing)
    if state is not None:
        state["lookup"] = early_lookup  # (launch: ended before a refusal is said, fixed or the start tried again)
    validate(a)
    # The notes about the run itself: a session's (or a tmux start's) supervisor says them, and its terminal shows
    # what it says (sessions.wait_ready) - said here too, they came twice.
    relayed = detachable(a) and not a.dry_run
    if not relayed:
        openhands_canvas_note(a)
    if not relayed and a.agent == "dsh" and a.binary is None and not a.probe and not getattr(a, "helper_of", None) \
            and load_dsh_module().note(a, dsh_session_browser(a)):
        # The chat in the terminal (sandbox-ai's) or the web UI: what it is and how to reach the other (its window
        # says it again).
        print(f"agent-sandbox: note: {load_dsh_module().note(a, dsh_session_browser(a))}", file=sys.stderr)
    if not a.dry_run:
        remember_exposed(a)
    for note in remembered + kept_notes(a) + notes + ask_allow_notes(a) + preset_bridge_notes(a) + \
            ([] if detachable(a) and not a.dry_run else toolchain_notes):
        print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    for level, note in [] if relayed else [*MODES.open_notes(a), *mode_quiet(a, [*decide_notes(a), *pentest_effective(a)[1]]),
                                           *instructions_notes(a)]:  # (a session's supervisor says them: relayed to its terminal)
        print(f"agent-sandbox: {'warning: ' if level == 'warning' else 'note: '}{printable(note)}", file=sys.stderr)
    a.run_id = getattr(a, "run_id", None) or (a.pod_name[len("agent-"):] if a.pod_name
                                              else f"{a.agent}-{os.urandom(4).hex()}")
    LOG.info("start", f"checked: {start_summary(a)}")
    if a.fix_plan:
        # --fix-plan of a start whose checks found nothing it needs: what it finds only when it runs (a service's
        # image gone, its secret), and what it could still use (a login), as JSON; nothing made.
        print(json.dumps(FIXES.plan_json(late_fixes(a) + optional_fixes(a), a.mode,
                                         user_defaults.get("fix_questions") or FIXES.QUESTIONS[0]), indent=1))
        return 0
    late = late_fixes(a) if not a.dry_run and not a.probe else []
    if late:
        # (what prepare() below would refuse one at a time - a service's image gone, its secret - offered at once)
        tools = [item for item in late if item["kind"] == "tool"]
        raise FIXES.Missing(f"Required tool missing: {tools[0]['name'].split(',')[0]}" if tools else
                            "Not started: " + "; ".join(item["missing"] for item in late), late)
    offer_machine_room(a)  # (macOS: more memory than podman machine's VM has - said, its enlargement offered)
    offer_limits_session(a)  # (limits that would not hold without a systemd user session: its linger offered - R29)
    check_login(a)
    hooks_asked(a)  # (the kits' hooks not approved: asked about here, before prepare_kits stages them)
    if getattr(a, "llm", None) and not relayed and not a.probe:
        # Its LLM server asked now (as the start asks it anyway): one that does not answer is said with what makes it
        # answer - the start goes on (fixes.py: not needed; the agent's requests fail until it answers).
        try:
            item = llm_fix(a)
            if item is not None:
                print(f"agent-sandbox: note: {printable(item['missing'])}: {printable(item['why'])}; then: "
                      + FIXES.command_text(item["commands"][0]), file=sys.stderr)
        except Exception as exc:  # noqa: BLE001 - the start goes on; the agent's requests say it then
            LOG.debug("llm", "the LLM server was not asked before the start", exc)
    for note in git_credentials_file(a)[1] + ([a.llm_vpn_note] if getattr(a, "llm_vpn_note", None) else []) + \
            registry_git_tokens(a)[1]:
        print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    for note in [] if relayed else device_notes(a) + nested_notes(a) + isolation_notes(a):
        print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    # Your own images (services, a variant's base): unchecked, said at every start.
    for note in [] if relayed else ([a.image_base["warning"]] if getattr(a, "image_base", None) else []) + \
            (load_services_module().notes(a) if getattr(a, "services", None) else []):
        print(f"agent-sandbox: warning: {printable(note)}", file=sys.stderr)
    # a ready service's variables for the agent (--service postgres: DATABASE_URL ...), named once
    for note in [] if relayed or not getattr(a, "services", None) else load_services_module().ready_module().notes(a):
        print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    for note in load_browser_module().notes(a) if getattr(a, "browser_container", None) and not relayed else []:
        print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    for note in load_cairn_module().notes(a) if getattr(a, "cairn_container", None) and not relayed else []:
        print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    for note in load_artex_module().notes(a) if getattr(a, "artex_container", None) and not relayed else []:
        print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    for note in load_ssh_proxy_module().notes(a) if getattr(a, "ssh_proxy_members", None) and not relayed else []:
        print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    for note in [] if relayed else enforced_limits(a)[1]:
        print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    if a.backend == "bwrap" and resource_limits(a) and not limits_prefix(a) and not relayed:
        print("agent-sandbox: the resource limits are not enforced with bwrap here (no systemd user manager)",
              file=sys.stderr)
    if (a.tmux and a.session is None and not (a.probe or a.tmux_socket_dir or a.mcp_socket_dir or a.dry_run)
            and not sys.stdin.isatty()):
        raise ValueError("--tmux needs an interactive terminal")  # a session may start detached, without one
    if getattr(a, "services", None) and not a.probe and not a.dry_run:
        # Each service's image there with its recorded ID (never pulled now), its secrets and variables at hand:
        # before a session detaches too, so that what is missing is said here.
        try:
            load_services_module().prepare(a, launcher_namespace())
        except ValueError as exc:
            if FIXES.hostinit().MISSING not in str(exc):
                raise
            raise FIXES.Missing(str(exc), [FIXES.init_fix("a service of this start")]) from None
    if getattr(a, "browser_container", None) and not a.probe and not a.dry_run:
        load_browser_module().prepare(a, launcher_namespace())  # its image there (sandbox-ai build browser)
    if getattr(a, "cairn_container", None) and not a.probe and not a.dry_run:
        load_cairn_module().prepare(a, launcher_namespace())  # its image there (sandbox-ai build cairn)
    if getattr(a, "artex_container", None) and not a.probe and not a.dry_run:
        load_artex_module().prepare(a, launcher_namespace())  # its image there (sandbox-ai build artex)
    if getattr(a, "ssh_proxy_members", None) and not a.probe and not a.dry_run:
        load_ssh_proxy_module().prepare(a, launcher_namespace())  # the SSH image there (sandbox-ai build ssh)
    if detachable(a) and not a.dry_run:
        if a.backend == "bwrap" and not shutil.which("tmux"):
            raise FIXES.Missing("Required tool missing: tmux", [FIXES.tool_fix(["tmux"])])
        LOG.info("start", f"{printable(a.start_name)}: started as a session (a background supervisor runs it; its "
                          "output: its supervisor.log, named below)")
        # A background supervisor runs the sandbox; this terminal attaches (and may detach). It mounts the remote
        # folders itself: here their connections are opened (a password is asked in this terminal, never there).
        if restore_remote_options(a):
            open_remote_connections(a)
        if a.llm and getattr(a, "use_case", None):
            # the model --use-case picked is named in the session's options: its later runs keep that model
            argv = load_llm_module().pinned_argv(a, argv)
        # A wildcard below a shared service confirmed here (its question, --yes): kept as that confirmation.
        # (--fix and --fix-only are this start's: a session's later runs fix nothing unasked)
        return load_sessions_module().start(a, FIXES.without_options(confirmed_argv(a, argv)))
    if a.dry_run:
        if os.environ.get(DRY_RUN_LOOKUP) == "1":
            check_required_lookup(a)  # a restart's check before it stops the running session (sessions.check_start)
        print(json.dumps({"agent": a.agent, "backend": a.backend, "mode": MODES.plan(a),
                          "workspace": str(Path(a.workspace).resolve()),
                          "workspaces": [{"host": src, "sandbox": dest, "mode": workspace_mode(a, index)}
                                         for index, (src, dest) in enumerate(workspace_targets(a))],
                          "workspace_mode": "ro" if a.workspace_ro else "rw", "mounts": a.mount,
                          # --hide: what an empty read-only file or folder would be mounted over now
                          "hidden": plan_hidden(a, say=lambda line: None)["hidden"] if a.hide else [],
                          # sshfs://: mounted on this host at these points when it starts (none now)
                          "remote": [{key: entry.get(key) for key in ("source", "point", "mode", "sandbox")}
                                     for entry in getattr(a, "remote_mounts", None) or []],
                          # the workspace checkpoints, kept on the host in sandbox-ai's state (never mounted)
                          "checkpoint": checkpoint_plan(a),
                          "devices": [{"path": path, "kind": kind} for path, kind in devices(a)], "gpu": a.gpu,
                          # --toolchain: mounted read-only at /opt/toolchains/NAME; the registries opened with them
                          "toolchains": load_toolchains_module().plan_shown(a.toolchain_plan)
                          if a.toolchain_plan else [],
                          "toolchain_hosts": {"opened": [*a.toolchain_plan["hosts"],
                                                         *(f"--allow-{p}" for p in a.toolchain_plan["presets"])],
                                              "closed": a.toolchain_plan["closed"]} if a.toolchain_plan else None,
                          "device_grants": [{**{key: grant[key] for key in ("value", "by", "state", "decision",
                                                                            "rule", "ruleset", "track")},
                                             "nodes": list(grant["nodes"] or grant.get("pending") or [])}
                                            for grant in device_grants(a)],
                          "limits": enforced_limits(a)[0],
                          "tmp_size": int(tmp_mount_size(a).partition("=")[2] or 0) or None
                          if a.backend == "podman" else None,
                          "nested_containers": nested_plan(a),
                          # sandbox-ai's own system call filters, the host folders' flags, the disk watch, the LSM
                          "isolation": isolation_plan(a),
                          # --service: containers of your images in the pod; a variant on a base image of yours
                          "services": load_services_module().plan(a, launcher_namespace())
                          if getattr(a, "services", None) else [],
                          # --mcp-service: what each linked MCP server reaches of this start (one port, nothing else)
                          "mcp_service_links": [{"server": name, "service": link["service"], "port": link["port"],
                                                 "variable": link["variable"],
                                                 "address": load_mcp_module().link_address(link["port"]),
                                                 "instance": mcp_instance(a, name)}
                                                for name, link in (getattr(a, "mcp_links", None) or {}).items()],
                          # --browser: its container, network, mounts, CA, display socket, DevTools (agent, both)
                          "browser": load_browser_module().plan(a, launcher_namespace())
                          if getattr(a, "browser_container", None) else None,
                          # --cairn: its container, its workers through the relay, the dispatcher's configuration
                          "cairn": load_cairn_module().plan(a, launcher_namespace())
                          if getattr(a, "cairn_container", None) else None,
                          # --artex: its container, its listeners, the console's forward, its LLM, its data
                          "artex": load_artex_module().plan(a, launcher_namespace())
                          if getattr(a, "artex_container", None) else None,
                          # --ssh-key of mode proxy: the proxy's container, the agent's files, what is recorded
                          "ssh_proxy": load_ssh_proxy_module().plan(a, launcher_namespace())
                          if getattr(a, "ssh_proxy_members", None) else None,
                          "image_base": getattr(a, "image_base", None),
                          "allow": a.allow, "https_hosts": allowed_hosts(a), "host_wildcards": host_wildcards(a),
                          "shared_wildcards": shared_wildcards(a),
                          "https_networks": host_networks(allowed_hosts(a)), "offline": a.offline,
                          "dangerously_skip_permissions": a.dangerously_skip_permissions,
                          "egress_all_allow": a.egress_all_allow, "nameservers": nameservers(a),
                          "host_loopback": host_loopback(a),  # (the mode open: where this host's 127.0.0.1 is)
                          "host_resolver": host_resolver(a),  # (the mode open: this host's own resolver)
                          "log_dir": str(a.log_dir.expanduser().resolve()) if a.log_dir else None,
                          "gui": gui_config(a), "audio": getattr(a, "audio", None), "gui_wayland": a.gui_wayland,
                          "tmux": a.tmux, "session": a.session,
                          # the bridge its preset proposes (made only once it runs, after you confirm it)
                          "preset_bridge": getattr(a, "preset_bridge", None),
                          "name": a.start_name, "project_name": project_label(a), "detachable": detachable(a),
                          "keep": a.keep_home,
                          "allow_tcp": [f"{addr}:{port}" for addr, port in tcp_targets(a)],
                          "allow_udp": [f"[{addr}]:{port}" if ":" in addr else f"{addr}:{port}"
                                        for addr, port in udp_targets(a)],
                          "host_ports": host_ports(a),
                          "network_profiles": a.profile,
                          # what it may reach, each with its source (sandbox-ai net show lists it while it runs)
                          "reach": recorded_reach(a),
                          # sandbox-ai mode: what a run's supervisor is given when its mode changes while it runs
                          # (what `net allow` may not open then, the scope of answers, the mode's own ruleset)
                          "mode_live": {**{key: MODES.runtime_record(launcher_namespace(), a)[key]
                                           for key in ("refuses", "approval_scope")},
                                        "ruleset": getattr(a, "mode_rules", None)},
                          "git_identity": a.git_identity,
                          "privacy_check": a.privacy_check,
                          "privacy_writes": privacy_writes(a),
                          "ask": (a.ask if asking(a) else "off") if proxy_enabled(a) else None,
                          # an address released because its name is: verified or ask (None: no proxy, nothing passes
                          # by name)
                          "address_by_name": address_by_name(a) if proxy_enabled(a) else None,
                          "proxy": {"enabled": proxy_enabled(a), "no_inspect": a.no_inspect,
                                    "log_dir": str(Path(a.log_dir).expanduser()) if proxy_enabled(a) else None,
                                    # binary answers by digest ("text") or whole ("all"): defaults connection_bodies
                                    "connection_bodies": getattr(a, "connection_bodies", None) or "all"},
                          # files.jsonl (an explicit --log-dir): reads summed per folder, each file, none (file_reads)
                          "file_log": {"watched": bool(a.log_explicit),
                                       "reads": getattr(a, "file_reads", None) or "folders"},
                          "privacy_rules": str(privacy_rules_dir(a)) if privacy_rules_dir(a) else None,
                          "log_debug": a.log_debug,
                          "canaries": load_canary_module().Plan(a, "/root", argparse.Namespace(**globals())).plan(),
                          "telemetry": telemetry_plan(a),
                          "package_guard": package_guard_config(a) if package_guard(a) else None,
                          "decide": decide_plan(a),
                          "pentest_profile": pentest_plan(a),
                          "dns_lists": {"ids": dns_lists_plan(a)["ids"], "missing": dns_lists_plan(a)["missing"],
                                        "exceptions": dns_lists_plan(a)["exceptions"]},
                          "secret_guard": secret_guard_plan(a),
                          "llm_traffic": llm_traffic_plan(a),
                          "spend": spend_plan(a),
                          "rulesets": [{"name": source["name"], "defaults": source["defaults"],
                                        "http": [rule["id"] for rule in source["http"]],
                                        "mcp": [rule["id"] for rule in source["mcp"]],
                                        "devices": [rule["id"] for rule in source["devices"]],
                                        "tool": [rule["id"] for rule in source["tool"]]}
                                       for source in load_rulesets(a)],
                          "git_credentials": [{key: c[key] for key in ("url", "user", "env", "file", "secret",
                                                                       "credentials", "line") if key in c}
                                              for c, _ in git_tokens(a)],
                          # sandbox-ai git-logins the proxy adds (servers and users; the tokens never)
                          "git_logins": [{"url": c["url"], "user": c["user"]} for c, _ in registry_git_tokens(a)[0]],
                          "mcp": mcp_plan(a),
                          # --llm: the MCP tools its model would see against its class's budget (mcp_budget.py)
                          "mcp_tools": getattr(a, "mcp_tools_report", None),
                          "project_config": a.project_config,
                          "kits": kit_plan(a),
                          "network": a.network, "ip": a.ip, "ip6": a.ip6, "image": a.image,
                          "sandbox_network": sandbox_network(a),
                          "vpn": load_vpn_module().plan(a) if a.vpn else None,
                          "network_note": {"text": network_note(a), "file": load_vpn_module().NOTE_PATH,
                                           "agent_reads_it": note_place(a)} if network_note(a) else None,
                          # the agent's intro (intro.py): what its sandbox has, and where it reads the line naming it
                          "intro": intro_plan(a),
                          # the prompt library (prompts.py): the instructions the agent is told (appended or replacing)
                          # and the first prompt (--prompt) it starts with
                          "instructions": instructions_plan(a),
                          "first_prompt": getattr(a, "prompt_task", None),
                          "podman_url": a.podman_url,
                          "local_config": str(a.local_config) if a.local_config else None,
                          "llm": load_llm_module().plan(a) if a.llm else None,
                          "copy_auth": a.copy_auth, "auth_file": str(a.auth_file) if a.auth_file else None,
                          "auth_mode": auth_mode(a), "auth_copies": auth_plan(a),
                          "companions": companions(a),
                          # those in a terminal of their own, each with its command there (companion_tabs)
                          "companion_tabs": {agent: command for agent, command in companion_tabs(a)},
                          # Where each agent's model runs (the lead's, its --with's and its helpers'): "local:
                          # NAME:MODEL" or "its provider: HOSTS" (other_agent_where), so a mixed run is never taken
                          # for a local one.
                          "agents_models": agents_models(a),
                          "import_codex_auth": str(a.import_codex_auth) if a.import_codex_auth else None,
                          "copies": a.copy, "env_names": a.env, "secret_env": a.secret_env,
                          "api_keys": [{"host": host, "variable": name, "secret": secret}
                                       for host, name, secret in api_key_values(a)],
                          "publish": load_publish_logins_module().plan(publish_kinds(a), publish_logins_of(a)),
                          "identity": identity_plan(a),
                          "model": getattr(a, "model", None), "effort": getattr(a, "effort", None),
                          "show_thinking": thinking_plan(a),
                          # Each of the run's agents with a module of its own, the lead's or one --with.
                          "hermes": load_hermes_module().plan(agent_view(a, "hermes"))
                          if "hermes" in team(a) else None,
                          "dsh": load_dsh_module().plan(agent_view(a, "dsh"), dsh_session_browser(a), dsh_web_port(a))
                          if "dsh" in team(a) else None,
                          **{agent: agent_module(agent).plan(agent_view(a, agent)) if agent in team(a) else None
                             for agent in ("qwen", "goose", "openhands", "nanobot", "letta", "opencode2", "pi", "omp", "vibe", "zcode")},
                          "agent_args": a.agent_args,
                          "firejail_required": True}, indent=2))
        return 0
    if os.geteuid() == 0:
        raise ValueError("Run as an ordinary host user; both backends use a rootless user namespace")
    lacking = lacking_tools(a)
    if lacking:
        # A tool of the host: its distribution's package command is said with the refusal (never run: it needs root).
        raise FIXES.tools_missing(lacking)
    if a.backend == "bwrap" and not a.dry_run and (any(os.isatty(fd) for fd in (0, 1, 2))
                                                   or has_controlling_terminal()):
        check_tiocsti()
    binary = a.binary or a.agent
    if a.backend == "bwrap" and not a.probe:
        found = shutil.which(binary)
        if not found:
            raise FIXES.Missing(f"Agent executable missing: {binary}", bwrap_agent_fixes(a, binary))
        binary = str(Path(found).resolve(strict=True))
        if not binary.startswith("/usr/"):
            a.runtime.append(str(Path(binary).parent))
        # The agents --with, and the agent a helper's server runs for each task: the host's, like the lead's.
        for agent in [*companions(a), *([a.agent] if getattr(a, "helper_of", None) else [])]:
            found = shutil.which(agent)
            if not found:
                raise FIXES.Missing(f"Agent executable missing: {agent} "
                                    f"({'the helper' if agent == a.agent else '--with ' + agent})",
                                    bwrap_agent_fixes(a, agent))
            where = str(Path(found).resolve(strict=True).parent)
            if not where.startswith("/usr/") and where not in a.runtime:
                a.runtime.append(where)
    own = own_folders(a)
    existing = []
    for workspace in a.workspaces:
        # (one of sandbox-ai's own folders: no word; any other that exists: said together, say_workspaces_exist)
        mine = Path(os.path.normpath(Path(workspace).expanduser().absolute())).resolve() in own
        if prepare_workspace(workspace, warn=False if mine else None) and not mine:
            existing.append(workspace)
    say_workspaces_exist(existing)
    # The workspaces' checkpoint, taken on the host while the start prepares the rest (finished before the agent
    # runs: checkpoint_ready). Remote folders are mounted later: they are not held.
    start_checkpoint(a)
    for private in (a.log_dir, a.gui_vnc, a.tmux_socket_dir, a.mcp_socket_dir, a.mcp_approvals_dir):
        if private:
            private.expanduser().mkdir(mode=0o700, parents=True, exist_ok=True)
            private.expanduser().chmod(0o700)
    if a.gui_wayland:
        print("agent-sandbox: warning: --gui-wayland gives the agent access to your Wayland compositor "
              "(its windows appear on your desktop).", file=sys.stderr)
    # What the start does before its agent appears, said as it happens (progress.py; in a session the supervisor's
    # lines are said in its terminal by sessions.wait_ready): each step, how long a slow one took, "ready in N s".
    a.progress = progress = load_progress_module().Progress(enabled=not (a.probe or getattr(a, "mcp_socket_dir", None)))
    hosts = None
    resolve = (lambda names: resolve_pod_hosts(a, names)) if a.backend == "podman" else resolve_hosts
    # Podman: each lookup is a container of its own - one for all the names (looked_up_together), begun before the
    # start's checks (lookup_ahead), else while the MCP servers' sandboxes come up, begun before them. (With --vpn the
    # names are resolved through the tunnel, once it is up, below.)
    pod_lookup = not a.vpn and a.backend == "podman"
    wanted, remembered, pinned = lookup_groups(a, llm=pod_lookup)
    groups = (wanted, remembered, pinned) if pod_lookup else ()
    early_lookup = state.get("lookup") if state is not None else early_lookup  # (launch's until it has ended)
    ahead = taken_lookup(a, early_lookup, groups) if pod_lookup else settle_lookup(early_lookup)
    if ahead is None and state is not None:
        state.pop("lookup", None)
    if ahead is None and pod_lookup and a.mcp and not a.probe:
        ahead = in_background(lambda: looked_up_together(resolve, *groups, ahead=True),
                              what="looking up the allowed host names while the MCP servers start")
    looked_up = None
    lent_servers = []
    if a.mcp and not a.probe:
        # Each MCP server runs in its own sandbox and outlives this one. With --vpn, those that reach the network
        # run behind this start's VPN too (their own VPN where they have one; with Tor, Tor only): a server outside
        # it reached the internet from your own address.
        try:
            mcp = load_mcp_module()
            names = list(dict.fromkeys(a.mcp))
            behind = mcp.vpn_for_servers(a, names)
            # Those behind this start's tunnel of a profile that runs once at a time (WireGuard, Mullvad, a persistent
            # Tailscale node) borrow it - one key, one tunnel - and come up once it is up (below).
            lent_servers = [name for name in names if mcp.lent_of(behind.get(name))[0]]
            start_mcp_servers(mcp, a, [name for name in names if name not in lent_servers], behind, progress)
        except BaseException:
            stop_unused_servers(a)  # the start ends here: the servers that came up for it (and nobody else uses) go too
            raise
        finally:
            looked_up = looked_up_ahead(ahead, resolve)  # waited for also when a server failed: no lookup outlives it
            if state is not None:
                state.pop("lookup", None)
    try:
        if not a.vpn:
            if ahead is None and pod_lookup:
                resolve = looked_up_together(resolve, *groups)
            if wanted:
                progress.step(f"looking up {len(wanted)} allowed host name{'s' if len(wanted) != 1 else ''}")
            if ahead is not None:  # (the MCP servers' waited for it; the one begun before the checks is waited for here)
                resolve = looked_up if looked_up is not None else looked_up_ahead(ahead, resolve)
                if state is not None:
                    state.pop("lookup", None)
            try:
                hosts = resolve(wanted)
            except Unresolved as exc:  # each name by itself: a required one refuses the start, any other resolves later
                hosts = unresolved_names(a, exc)
            hosts.update(apply_remembered_pins(a, remembered, resolve))
            settle_network(a, hosts, resolve)
    except BaseException:
        stop_unused_servers(a)  # the start ends before its sandbox: its servers go too
        raise
    with contextlib.ExitStack() as cleanup:
        # The run's folder (config, kits, and the HOME of a run without one of its own): removed at the end - unless
        # the sandbox outlives this launcher (sandbox_outlived), whose agent still works in it; liveness.discard
        # removes it once that run has ended for certain (run.json "session_dir").
        session = Path(tempfile.mkdtemp(prefix="agent-sandbox-"))
        cleanup.callback(unless_outlived, a, remove_tree, session)
        if getattr(a, "mcp_links", None) and not a.probe:
            # The MCP servers linked to a service of this run (--mcp-service) served it alone: stopped with it.
            cleanup.callback(unless_outlived, a, load_mcp_module().stop_linked, a.run_id)
        if not a.probe and not a.mcp_socket_dir and not a.dry_run:
            # The session folders of the MCP servers (their /work, /mcp/SERVER in the sandbox) of a start that is no
            # kept one go with its run (a kept start's are in its directory: removed with the session); those a
            # killed start left are removed now.
            cleanup.callback(unless_outlived, a, load_mcp_module().remove_exchange, a)
            try:
                running = live_runs()
                if running is not None:
                    load_mcp_module().sweep_exchange(running | {a.run_id})
            except Exception as exc:  # noqa: BLE001 - left folders of killed starts: the next start sweeps them
                LOG.debug("mcp", "the MCP exchange folders of ended starts were not swept", exc)
        if a.mcp and not a.probe:
            # The MCP servers that no other start uses (helpers, a team's board, --mcp servers started for a start):
            # ended with the last start that reaches them, after its pod is gone. One started on its own stays.
            cleanup.callback(unless_outlived, a, stop_unused_servers, a)
        # The remote folders (sshfs://) on this host now: the start's, and those `workspace add` mounts during the
        # run, unmounted last - after the pod (this callback is the first).
        cleanup.callback(unless_outlived, a, release_remote, a)
        if getattr(a, "remote_mounts", None):
            progress.step("mounting the remote folders (sshfs, NFS, SMB) on this host")
            mount_remote(a)
        if getattr(a, "foreground_start", False):
            # The kept start's directory now: everything before could still refuse the start.
            load_sessions_module().begin(a, argv)
            cleanup.callback(load_sessions_module().discard_unstarted, a)
        home = a.state_dir.expanduser().absolute() if a.state_dir else session / "home"
        if home.is_symlink():
            raise ValueError("--state-dir must not be a symlink")
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        if home.stat().st_uid != os.getuid() or stat.S_IMODE(home.stat().st_mode) != 0o700:
            raise ValueError("--state-dir must be owned by you and have mode 0700")
        if a.state_dir:
            cleanup.enter_context(state_dir_lock(home))  # closed (O_CLOEXEC) in every child
        if a.vpn:  # the pod with the tunnel first; the agent's names are resolved through it
            progress.step(f"bringing up the VPN {printable(a.vpn)} (its container, its tunnel and kill switch)")
            names = allowed_hosts(a)
            extra = [name for name in (load_llm_module().pinned_names(a) if a.llm else []) if name not in names]
            # Servers that borrow this start's tunnel now: without its lender they would reach nothing, so the start
            # is refused then; a start without such servers goes on without one (vpn.not_lent).
            a.vpn_lend_required = bool(lent_servers)
            found = load_vpn_module().agent_up(a, session, home, names + extra, cleanup)
            failed = getattr(a, "vpn_unresolved", None) or {}
            if failed:  # through the tunnel, each name by itself: decided by its kind, as without a VPN
                missing = {name: value for name, value in failed.items() if name not in remembered}
                if missing:
                    unresolved_names(a, Unresolved({n: found[n] for n in names if n in found and n not in remembered},
                                                   missing, "through the VPN"))
            hosts = {name: found[name] for name in names if name not in remembered and name in found}
            hosts.update(apply_remembered_pins(a, remembered, through_vpn(found, failed)))
            settle_network(a, hosts, lambda wanted: checked_answer(
                {name: found.get(name) or failed.get(name) or [] for name in wanted}, list(wanted), "through the VPN"))
            if getattr(a, "vpn_lends", False):
                # The servers that borrow this run's tunnel (these, and any attached during the run) serve it alone:
                # stopped when it ends, before its tunnel goes (callbacks run last first) - without it they reach
                # nothing anyway (their kill switch).
                cleanup.callback(load_mcp_module().stop_lent, a.run_id)
            if lent_servers:
                start_mcp_servers(load_mcp_module(), a, lent_servers, behind, progress)
        for source, dest in prepare_home(a, home):
            print(f"agent-sandbox: auth copied: {Path(source).expanduser()} -> /root/{dest}", file=sys.stderr)
        if a.kit or not getattr(a, "no_default_kit", False):
            progress.step("preparing the kits and plugins")
        a.kit_mounts, notes, memory = prepare_kits(a, home, session / "kits")
        for note in notes:
            print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
        checkpoint_ready(a, cleanup)  # the workspaces' checkpoint complete before anything writes into them
        # The files of the workspaces the host runs or trusts, as they are before the agent: compared after the run.
        workspace_manifest = record_workspace_review(a)
        plan_hidden(a, session)  # --hide: before the canaries, so that a canary's .env is never one of them
        # /opt/toolchains of this run: the wrappers and variables of its --toolchain, the mount points (and the place
        # `sandbox-ai toolchain attach` puts one while it runs).
        for note in prepare_toolchains(a, session):
            print(f"agent-sandbox: note: toolchains: {printable(note)}", file=sys.stderr)
        prepare_cpu_count(a, session)  # the CPU limit as a count for new shells (/sandbox/session/cpus.sh)
        a.canary_plan = plant_canaries(a, home, cleanup)  # after the auth copies and kits: never over them
        pair = claude_credential_pair(a, home)
        writeback = claude_writeback_state(pair) if pair and not a.probe else None
        if writeback is None and pair is None:  # (no source to sync: one given while it runs becomes it)
            pair, writeback = given_claude_watch(a, home) or (None, None)
        stored = [state for state in (store_writeback_state(a, home, agent) for agent in team(a)) if state]
        if a.agent == "claude" and auth_mode(a) != "none" and (home / AUTH_TARGETS["claude"]).exists():
            print(f"agent-sandbox: {claude_token_status(home / AUTH_TARGETS['claude'])}", file=sys.stderr)
        for port in host_ports(a):
            host = "the Podman machine at --podman-url" if a.podman_url else \
                "this Mac (relayed through podman machine)" if on_machine(a) else "the host"
            print(f"agent-sandbox: 127.0.0.1:{port} in the sandbox reaches port {port} on the loopback of {host}; "
                  "the sandbox cannot listen on that port itself", file=sys.stderr)
        log_name, traffic_name = None, None
        if proxy_enabled(a):
            running = live_runs()  # (their logs are bounded by their own in-run limits: never deleted here)
            for name in rotate_connection_logs(a.log_dir.expanduser(), live=running):
                print(f"agent-sandbox: proxy: deleted the old connection log {name} (logs over "
                      f"{CONNECTION_LOGS_LIMIT >> 30} GiB)", file=sys.stderr)
            for name in rotate_capture_files(a.log_dir.expanduser(), live=running):
                print(f"agent-sandbox: proxy: deleted the old capture file {name} (capture files over "
                      f"{CAPTURE_FILES_LIMIT >> 30} GiB)", file=sys.stderr)
            log_name = f"connections-{time.strftime('%Y%m%d-%H%M%S')}-{a.run_id}.jsonl"
            a.spend_log_name = "spend-" + log_name[len("connections-"):]
            if llm_traffic_config(a):
                traffic_name = "llm-traffic-" + log_name[len("connections-"):]
                for name in rotate_traffic_logs(a.log_dir.expanduser(), live=running):
                    print(f"agent-sandbox: proxy: deleted the old LLM traffic log {name} (logs over "
                          f"{LLM_TRAFFIC_LOGS_LIMIT >> 30} GiB)", file=sys.stderr)
                for line in llm_traffic_notes(a):
                    print(f"agent-sandbox: {line}", file=sys.stderr)
            package_guard_copy(a)  # no copy of the known malicious packages, or a damaged one: fetched now
            for line in package_guard_notes(a):
                print(f"agent-sandbox: {line}", file=sys.stderr)
            for line in secret_guard_notes(a):
                print(f"agent-sandbox: {line}", file=sys.stderr)
            for line in no_inspect_notes(a):
                print(f"agent-sandbox: {line}", file=sys.stderr)
            daily_compaction(a)
            a.proxy_dir = Path(tempfile.mkdtemp(prefix="agent-sandbox-proxy-"))
            cleanup.callback(unless_outlived, a, shutil.rmtree, a.proxy_dir, True)
            write_proxy_files(a, a.proxy_dir, hosts, log_name)
        a.sandbox_home = home  # run.json: a workspace added later must not overlap it
        # The kill switch (sandbox-ai net cut): what it needs to know of this run; None: it has none (said why).
        a.killswitch = killswitch_config(a, hosts)
        a.control_dir = register_run(a, a.run_id, session)
        note_run_start(a, cleanup)  # its facts, for `sandbox-ai why` after an end nobody recorded
        if getattr(a, "ssh_key", None) and not a.probe:  # ssh key agent: the key containers of the keys of mode agent
            load_ssh_key_agent_module().start_agent_keys(a, cleanup, log_name, secret=ssh_key_secret,
                                                         throttle=RUNTIME.SshThrottle)
        if getattr(a, "ssh_proxy_members", None) and not a.probe:  # the SSH proxy of a key of mode proxy: its folders and files
            load_ssh_proxy_module().prepare_run(a, session, cleanup, log_name, secret=ssh_key_secret)
        if getattr(a, "services", None) and not a.probe:  # a workbench (--service bench): its keys, the agent's ~/.ssh
            load_services_module().bench_module().prepare_home(a, home)
        if toolchain_entries(a):  # the run's registry (toolchain list --run, detach) and its toolchains.jsonl
            load_toolchains_module().record_start(a.control_dir, a.toolchain_plan, a.log_dir, a.run_id)
        if a.killswitch is not None:
            # The cuts of the runs this one acts for, when they are cut now: they hold before its agent runs.
            a.killswitch["cuts"] = load_starts_module().module("net").joined_cuts(a.run_id, a.control_dir)
        # The run's directory goes at the end - unless the sandbox outlives this launcher (sandbox_outlived): its
        # control socket is in it (approvals, net allow, the kill switch) and `sandbox-ai stop` finds the run by it.
        # Last of all (callbacks run last first), once the run's directory is gone: its lock is let go of. A launcher
        # that goes on (a team's, the tests' in one process) holds no descriptor per run it ended.
        cleanup.callback(unless_outlived, a, release_supervisor_lock, a)
        cleanup.callback(unless_outlived, a, shutil.rmtree, a.control_dir, True)
        # Before that (callbacks run last first): what the run asked and what was answered goes to the state directory,
        # so the Approvals page's Allowed, Refused and Timed out tabs keep it, greyed out, when the run is over.
        cleanup.callback(unless_outlived, a, keep_ended_answers, a)
        # Before the run's directory goes (callbacks run last first): what `mcp attach --live` wrote into the agent's
        # configuration is taken out again (a later start names the servers it keeps on its command line).
        cleanup.callback(unless_outlived, a, lambda directory=a.control_dir: load_mcp_module().forget_live_config(
            directory))
        if a.canary_plan:
            a.canary_plan.arm(a.control_dir, a.log_dir)
            cleanup.callback(a.canary_plan.drain)  # before the control directory goes: what is left is read
        device_watch = start_devices(a)
        history_event(a, "start")
        # The sandbox's browser socket: URLs to your browser (never behind Tor: it would reach them from your own
        # address), DSH's web UI to the session browser (dsh_session_browser, behind Tor too).
        if browser_requests(a):
            a.browser_dir = a.control_dir.with_name(a.control_dir.name + ".browser")
            a.browser_dir.mkdir(mode=0o700, exist_ok=True)
            cleanup.callback(unless_outlived, a, shutil.rmtree, a.browser_dir, True)
        if host_browser(a):
            write_browser_shims(session / "bin")
        if runs_agent(a) and not a.probe:  # (it says so itself where the proxy or the check is off)
            write_privacy_helper(session / "bin")
        # The DNS blocklists: an allowed name a ticked list holds is not pinned (the stub refuses it as well), said.
        covered = dns_lists_covered(a, hosts)
        for name, _lists in covered:
            hosts.pop(name, None)
        for line in dns_lists_notes(a, covered):
            print(f"agent-sandbox: {line}", file=sys.stderr)
        mode = a.runtime_mode
        cfg = {"command": with_start_prelude(a, agent_command(a, binary)), "env": agent_environment(a),
               "probe": a.probe,
               # The run's isolation: sandbox-ai's own filters, the host folders' flags, the disk watch.
               "isolation": isolation_config(a),
               # Who this sandbox is, for the process attribution in its logs and questions.
               "sandbox": sandbox_identity(a), "log_debug": a.log_debug,
               # The supervisor relays each MCP server for this run: the rules for tainted runs, untrusted tools.
               "mcp_relay": {name: mcp_relay_config(a, name) for name in dict.fromkeys(a.mcp)},
               # The rules for the agent's own tools, answered to its hooks (None: no hooks this run).
               "hooks": hooks_config(a),
               # The agent whose managed hooks (rule hooks, approved kit hooks) must hold: its version is checked.
               "hook_agent": a.agent if managed_hooks(a) else None,
               # The kits give Codex plugins: its version must be one whose plugin system was reviewed.
               "codex_plugins": bool(getattr(a, "codex_plugins", None)),
               # A helper's command is its server (python3): the agent it runs is checked by its name.
               "hook_binary": a.agent if getattr(a, "helper_of", None) else None,
               "companion_hook_agents": list(companions(a)) if hooks_active(a) else [],
               # Values the supervisor's process log redacts by value (--env and --secret-env).
               # Not the telemetry opt-outs set over them (their values are sandbox-ai's: "1", "none").
               "secret_names": sorted((set(a.env) | {v.partition("=")[0] for v in a.secret_env})
                                      - set(telemetry_environment(a))),
               # The run's canary tokens: masked in the supervisor's records (the process log, the MCP calls, the hooks)
               # as in the connection log and the timeline with redact_activity on, not off (runtime.masked_values).
               "masked_values": masked_values_for_config(a),
               "tmux": "detached" if a.tmux_socket_dir else a.tmux,
               # The agents --with in terminals of their own beside the agent's (runtime.tmux_command).
               "companion_tabs": companion_tabs(a),
               "proxy": {"log": log_name, **({"traffic": traffic_name} if traffic_name else {}),
                         **({"spend": a.spend_log_name} if getattr(a, "spend_log_name", None) else {}),
                         # the bytes of the connections that are no HTTP (runtime.open_capture_file): none with 0
                         **({"capture": RUNTIME.capture_name(log_name)}
                            if answer_settings(a)["capture_limit"] and RUNTIME.capture_name(log_name) else {})}
               if log_name else None,
               "ask": asking(a), "ask_quiet": list(ASK_QUIET), "ask_timeout": ask_timeout(a),
               # The firewall has the SYN gate (firewall_rules GATE): the supervisor keeps its chains and asks about the
               # destinations it holds (runtime.SynWatch).
               # (peek: whose HTTPS and HTTP the proxy reads the name of first - runtime.peek_setup, net peek)
               **({"gate": True, "dial_first": bool(syn_gate(a, log_name).get("dial_first")),
                   **({"peek": syn_gate(a, log_name)["peek"]} if syn_gate(a, log_name).get("peek") else {})}
                  if syn_gate(a, log_name) else {}),
               # pasta's network: its resets get their ACK (runtime.pasta_rst_start; a closed port is closed then)
               **({"pasta_rst": True} if pasta_rst(a) else {}),
               "address_by_name": address_by_name(a),  # (runtime.run_names: NameRelease)
               # The names that follow their addresses (runtime NameFollow): which the human gave by name, the
               # --allow-tcp NAME:PORT ports, the sandbox's own networks (never followed into).
               "follow": follow_config(a),
               "ask_max_scope": getattr(a, "max_approval_scope", "always"),
               # A strict security mode, which the supervisor holds run-time changes to (modes.py).
               **({"mode": mode} if mode["refuses"] or mode["approval_scope"] != "always" else {}),
               # What `sandbox-ai mode` can narrow of the start's own allowances while it runs, and the mode's name
               # (a start in medium has no "mode" above: its configuration is as it was before modes existed).
               # (and its floor, a preset's mode or --mode-at-least: the supervisor refuses a laxer mode below it)
               **({"mode_base": {**start_mode_base(a, hosts, bool(log_name)), "mode": mode["name"],
                                 **({"floor": a.mode_floor_record} if getattr(a, "mode_floor_record", None) else {})}}
                  if start_mode_base(a, hosts, bool(log_name)) else {}),
               "ask_blocked": getattr(a, "blocked_approvals", {"hosts": [], "tcp": []}),
               # privacy warnings allowed always for this project (privacy:RULE@HOST): passed without a question
               "ask_privacy_allowed": list(getattr(a, "privacy_allowed", None) or []),
               # pushes with privacy warnings allowed always for this project (push:RULE@REPOSITORY)
               "ask_push_allowed": list(getattr(a, "push_allowed", None) or []),
               "policy": getattr(a, "policy", {}),  # the supervisor holds run-time changes to it too
               # The kill switch (sandbox-ai net cut): the model API, the host's ports, Tor; the firewall's cut chain.
               **({"killswitch": a.killswitch} if a.killswitch is not None else {}),
               # This launcher's lock: once it is free (the launcher gone), the network is cut (watch_launcher).
               **({"launcher_lock": True} if launcher_watched(a) else {}),
               "pinned": [*hosts, *a.llm_pins], "wildcards": host_wildcards(a),
               # The human's DNS blocklists (runtime.DnsBlocklists): the stub answers no address for a listed name.
               **({"dns_lists": dns_lists_plan(a)["settings"]} if dns_lists_plan(a)["settings"] else {}),
               # Released names that did not resolve at the start: the DNS stub holds their lookup, the launcher
               # answers it on the host (approvals.watch), as below a wildcard.
               "pending_hosts": list(getattr(a, "pending_hosts", None) or []),
               "shared_wildcards": sorted(shared_wildcards(a)), "watch": [*(dest for _, dest in workspace_targets(a)), "/root", "/tmp",
                         *(parse_mount(m)[1] for m in a.mount)] if a.log_explicit else [],
               "file_reads": getattr(a, "file_reads", None) or "folders",
               # the supervisor's records (processes, MCP calls) redacted or as they were (runtime.record_text)
               "redact_activity": redact_activity(a),
               # The host computer itself (podman machine's address of the Mac, this computer's own addresses): a
               # question for it says so and is allowed at most for the run, the web interface's ports never
               # (runtime.ApprovalBroker.this_host, r4 M4).
               "this_host": {"addresses": [*([machine_host()] if on_machine(a) else []), *host_addresses()],
                             "web_ports": sorted({*web_service_ports(), WEB_DEFAULT_PORT})},
               # macOS: the sandbox runs in podman machine's VM (runtime.VM_CONTROL_DIR, PortRelay's upstream).
               **({"machine": {"host": machine_host(), "browser": browser_requests(a)}} if on_machine(a) else {}),
               # --nested-containers: the agent's own user namespace, without these IDs (runtime.nested_setup).
               **({"nested": {"reserved": nested_reserved_ids(), "writable": nested_writable(a)}}
                  if nested(a) else {}),
               # --cairn: the relay to the session's agents for Cairn's workers (cairn_relay.serve, inner_guard).
               **({"cairn": load_cairn_module().relay_config(a, launcher_namespace())}
                  if getattr(a, "cairn_container", None) and not a.probe else {}),
               # --service: what the supervisor waits for before the agent runs (runtime.await_services).
               **({"services": load_services_module().supervisor_config(a)}
                  if load_services_module().members(a) and not a.probe else {})}
        resolv, nsswitch = resolver_files(a)
        files = {"config.json": json.dumps(cfg), "hosts": hosts_file({**hosts, **a.llm_pins}, own_host_names(a)),
                 "resolv.conf": resolv, "nsswitch.conf": nsswitch,
                 "passwd": "root:x:0:0:Sandbox:/root:/bin/bash\n", "group": "root:x:0:\n",
                 "firewall.nft": firewall_rules(a.allow, [addr for values in hosts.values() for addr in values]
                                                + host_networks(hosts), log=bool(a.log_dir),
                                                dns=nameservers(a), allow_all=a.egress_all_allow,
                                                tcp=tcp_targets(a), udp=udp_targets(a) if log_name else (),
                                                proxy={"port": PROXY_PORT, "loopback": host_ports(a),
                                                       **({"quic": RUNTIME.QUIC_PORT} if quic_folder(a) else {})}
                                                if log_name else None, vpn_mark=getattr(a, "vpn_mark", None),
                                                vpn_rules=getattr(a, "vpn_firewall", ()),
                                                check_mark=getattr(a, "vpn_check_mark", None),
                                                lend_mark=getattr(a, "vpn_lend_mark", None),
                                                machine_host=machine_host() if on_machine(a) else None,
                                                hidden=host_hidden(a),
                                                quic_direct=MODES.open_addresses(a), inbound=MODES.open_addresses(a),
                                                raw_direct=MODES.open_addresses(a),
                                                gate=syn_gate(a, log_name),
                                                loopback_refused=load_artex_module().loopback_refused(
                                                    a, launcher_namespace())
                                                if getattr(a, "artex_container", None) else (),
                                                named=llm_named(a),
                                                loopback_only=load_artex_module().loopback_allowed(
                                                    a, launcher_namespace())
                                                if getattr(a, "artex_container", None) else ())}
        if gui_config(a):
            files["gui.json"] = json.dumps(gui_config(a))
        if getattr(a, "browser_container", None) and not a.probe:
            # --browser: its runtime's configuration, its VNC socket's folder (beside the run's directory, only
            # yours) and its profile's folder; the folder of the socket goes with the run.
            browser = load_browser_module()
            files[browser.CONFIG_FILE] = json.dumps(browser.config(a))
            cleanup.callback(unless_outlived, a, shutil.rmtree, browser.prepare_folders(a, launcher_namespace()), True)
            profile = browser.profile_dir(a, launcher_namespace())
            if profile is not None:  # a kept profile: one browser at a time (each clears the other's lock)
                cleanup.enter_context(state_dir_lock(profile, "--browser-profile"))
                # (the lock is still held when it runs: a container killed before its runtime's own cleanup left the
                # run's CA in a kept Firefox profile - review 2026-12-02 r4-7)
                cleanup.callback(unless_outlived, a, browser.forget_run_cas_on_host, a, launcher_namespace())
        elif live_components(a):
            # A browser added while it runs (sandbox-ai browser start) leaves its display's folder: it goes with the
            # run as a start's does.
            cleanup.callback(unless_outlived, a, shutil.rmtree, load_browser_module().vnc_dir(a, launcher_namespace()),
                             True)
        if getattr(a, "cairn_container", None) and not a.probe:
            # --cairn: its runtime's configuration, the relay's folder (beside the run's directory, only yours; on
            # macOS a Podman volume of the run) and a kept board's folder; the relay's goes with the run.
            cairn = load_cairn_module()
            files[cairn.CONFIG_FILE] = json.dumps(cairn.config(a))
            relay = cairn.prepare_folders(a, launcher_namespace())
            if relay is not None:
                cleanup.callback(unless_outlived, a, shutil.rmtree, relay, True)
            else:
                cleanup.callback(remove_volume, a, cairn.relay_volume(a))
        if getattr(a, "artex_container", None) and not a.probe:
            # --artex: its runtime's configuration (no secret: its LLM's placeholders), the run's ARTEX folder
            # (beside the run's directory, only yours: the console's address and this start's admin password) and
            # the password itself, which reaches its container only through podman's environment.
            artex = load_artex_module()
            files[artex.CONFIG_FILE] = json.dumps(artex.config(a, launcher_namespace()))
            cleanup.callback(unless_outlived, a, shutil.rmtree, artex.prepare_folders(a, launcher_namespace()), True)
        if getattr(a, "audio", None) == "virtual":
            files["audio.json"] = json.dumps({"kind": "virtual"})
        if nested(a):
            files.update(nested_files(a))
        npmrc = load_publish_logins_module().npmrc(publish_kinds(a), publish_logins_of(a)) \
            if getattr(a, "publish", None) else None
        if npmrc:
            files["npmrc"] = npmrc
        if managed_hooks(a) or getattr(a, "codex_plugins", None):
            files.update(hook_files(a))  # Codex's requirements.toml: its hooks, the kits' plugins' requirements
        # the network note (network.md) and the intro (INTRO.md, agent-note.md), Claude Code's managed CLAUDE.md
        files.update(note_files(a))
        files.update(browser_session_files(a))  # browser_mcp.py: the harness's sandbox-browser
        if intro_on(a):  # what INTRO.md was made from, on the host: a live attach writes it again (intro.refresh)
            load_intro_module().write_state(a.control_dir, load_intro_module().resources(a, launcher_namespace()))
        if hermes_managed(a):
            files.update(hermes_files(a))
        if hermes_guarded(a):  # Hermes' telemetry guard, in every process of its Python (hermes_guard.py)
            files.update(load_hermes_module().guard_files())
        if agent_managed(a):
            files.update(agent_files(a))
        files.update(companion_files(a))  # the agents --with: their managed configuration, as in their own images
        # The agents' commands guarded, their managed configuration pinned (telemetry_guard.py): telemetry is always
        # off, also for an agent started from the sandbox's shell.
        files.update(telemetry_guard_files(a, files))
        restart_script = agent_restart_script(a, binary)
        if restart_script:  # `sandbox-ai kits restart-agent`: the agent again in its tmux window, its conversation on
            files[AGENT_RESTART_FILE] = restart_script
        # What an earlier run attached live (a launcher killed on the way): this start names its servers itself.
        with contextlib.suppress(FileNotFoundError):
            (session / AGENT_LIVE_MCP_FILE).unlink()
        for name, content in files.items():
            path = session / name
            path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)  # hermes/skills/NAME/SKILL.md
            path.write_text(content)
            path.chmod(0o600 if name == "config.json" else 0o644)
        for item in getattr(a, "codex_plugins", None) or []:  # the empty marketplace folders Codex is told of
            (session / CODEX_PLUGIN_MARKETPLACES / item["marketplace"]).mkdir(mode=0o755, parents=True, exist_ok=True)
        privacy_after_run = prepare_privacy(a, session)
        watching = threading.Event()
        supervisor_log = os.environ.get("SANDBOX_AI_SUPERVISOR_LOG")  # (a session's: sessions.launch; kept in bounds)
        if supervisor_log and os.path.isabs(supervisor_log):
            threading.Thread(target=load_sessions_module().watch_supervisor_log, args=(supervisor_log, watching),
                             daemon=True).start()
        if device_watch:
            threading.Thread(target=load_devices_module().watch_devices, args=(device_watch, watching),
                             daemon=True).start()
        if getattr(a, "control_dir", None) and a.workspaces and kits_apply(a):
            # The first tool list of each MCP server is pinned as the run's relay saw it, not only after the run (a run
            # that is killed, or a session that lives for days, would leave every server without a pin: report V7).
            threading.Thread(target=load_mcp_pins_module().watch,
                             args=(Path(a.workspaces[0]).expanduser().resolve(), a.control_dir, watching,
                                   lambda note: (LOG.info("mcp", printable(note)),
                                                 a.__dict__.setdefault("live_pin_notes", []).append(note))),
                             daemon=True).start()
        if asking(a) or (device_watch and devices(a, held=True)):
            # The agent's terminal is busy with the agent: questions are announced on the desktop.
            approvals = load_approvals_module()
            (a.control_dir / "approvals").mkdir(mode=0o700, exist_ok=True)
            # --ask allow: answered here at once, nobody is notified (a canary's alarm still is).
            threading.Thread(target=approvals.watch, args=(a.control_dir / "approvals", watching),
                             kwargs={"auto": True, "interval": 0.2} if asks_nobody(a) else {}, daemon=True).start()
        # DSH's web UI goes to the session browser (session_browser_opener), the rest to you (host_browser).
        sending = {"auto": asks_nobody(a), **({"session": session_browser_opener(a), "host": host_browser(a)}
                                               if dsh_session_browser(a) else {})}
        if browser_requests(a):
            approvals = load_approvals_module()
        if browser_requests(a) and on_machine(a):
            threading.Thread(target=approvals.serve_browser_files,
                             args=(a.control_dir / RUNTIME.BROWSER_REQUESTS, a.control_dir / "approvals", watching),
                             kwargs=sending, daemon=True).start()
        elif browser_requests(a):
            threading.Thread(target=approvals.serve_browser, args=(a.browser_dir / "open.sock",
                                                                   a.control_dir / "approvals", watching),
                             kwargs={**sending, "listen": RUNTIME.listen_unix},  # (not a runtime of its own)
                             daemon=True).start()
        if writeback:  # (a login given while it runs - login give - becomes its source: adopt_given_claude)
            writeback["given_dir"] = str(a.control_dir) if getattr(a, "control_dir", None) else None
        if writeback and (writeback["host_login"] or writeback["given_dir"]):
            # Refreshes reach the source (and other sandboxes' refreshes this one) during the run, not at its end.
            login_watch = threading.Thread(target=watch_claude_login, args=(home, pair, writeback, watching),
                                           daemon=True)
            login_watch.start()
        else:
            login_watch = None
        record_home_manifest(a, home, session)
        tools = tool_dirs_state(a)
        activity, status = start_activity(a, home, log_name, cfg), None
        # Every safeguard that refuses or ends something: a record and a desktop warning (safeguards.py).
        safeguard_watch = start_safeguards(a, log_name, cfg)
        # What the agent reads first on its own: hidden text in the workspaces' instruction files, said before it does.
        check_instruction_files(a, safeguard_watch.report if safeguard_watch else None)
        # Not "memory": that name holds the project memory (save_memory below).
        memory_watch = start_memory_watch(a, session, safeguard_watch.report if safeguard_watch else None)
        # The system monitor: what the run uses over time, its warnings (sandbox-ai top, stats usage; the app).
        monitor = start_monitor(a, safeguard_watch.report if safeguard_watch else None, memory_watch)
        # The budgets (sandbox-ai spend): the proxy's warnings to you, the other runs' spending to the proxy.
        try:
            spend_watch = start_spend_watch(a)
        except Exception as exc:  # noqa: BLE001 - the proxy holds the budgets anyway; only the warnings are missing
            print(f"agent-sandbox: spend: no budget warnings this run: {printable(str(exc))[:300]}", file=sys.stderr)
            spend_watch = None
        try:
            limits_watch = start_limits_watch(a, safeguard_watch.report if safeguard_watch else None)
        except Exception as exc:  # noqa: BLE001 - the answers' limits are an extra: never in the way of the run
            print(f"agent-sandbox: limits: not watched this run: {printable(str(exc))[:300]}", file=sys.stderr)
            limits_watch = None
        begun, end_watch = None, None
        try:
            with contextlib.suppress(Exception):  # (its network helper: why the run ended, never in the way)
                end_watch = start_end_watch(a, memory_watch)
            a.progress.step("starting the sandbox: its firewall, connection proxy and the agent")
            if not a.tmux_socket_dir:  # (a session's terminal says it once its sandbox is up: sessions.wait_ready)
                a.progress.ready("prepared")
            if not (a.tmux_socket_dir or a.mcp_socket_dir) and sys.stderr.isatty():
                # The agent has this terminal now: SANDBOX_AI_DEBUG's lines go to launcher.log only (a session's and
                # an MCP server's standard error is their supervisor.log: they stay there too).
                LOG.to_stderr(False)
            begun = time.monotonic()
            status = run_pod(a, session, home) if a.backend == "podman" else run_bwrap(a, session, home)
            relay_start_error(getattr(a, "control_dir", None), status)  # (why its sandbox could not start, if it says)
            return status
        finally:
            ended_at = time.time()
            if end_watch is not None:
                end_watch.stop()
            watching.set()
            phone_run_end(a, status, time.monotonic() - begun if begun is not None else 0, sys.exc_info()[1])
            # Each step on its own: whatever the agent left behind must never skip the login write-back, the
            # memory record or the privacy check after them.
            try:
                for line in memory_watch.stop() if memory_watch is not None else []:
                    print(f"agent-sandbox: {printable(line)}", file=sys.stderr)
            except Exception as exc:  # noqa: BLE001
                print(f"agent-sandbox: memory watch: {printable(str(exc))}", file=sys.stderr)
            oom_kills = getattr(memory_watch, "oom_counted", 0) or 0
            try:  # (where the watch saw no cgroup - macOS, --podman-url - the sandbox's own count: said here)
                oom_kills, said = oom_at_end(a, memory_watch)
                if said:
                    print(f"agent-sandbox: {printable(said)}", file=sys.stderr)
            except Exception as exc:  # noqa: BLE001 - never in the way of the rest of the clean-up
                LOG.debug("launcher", "the sandbox's OOM kills were not read", exc)
            try:  # why the run ended, as far as this launcher knows it (exit.json "ended_by": sandbox-ai why)
                cause = load_endcause_module()
                facts = {**cause.end_facts(getattr(a, "start_facts", None), ended_at),
                         **(end_watch.facts(ended_at) if end_watch is not None else {}),
                         **({"pod_gone": a.pod_gone} if getattr(a, "pod_gone", None) else {})}
                a.end_cause = cause.at_end(
                    status, sys.exc_info()[1], oom_kills, list(getattr(memory_watch, "ended", None) or []),
                    received=interrupted_by(sys.exc_info()[1]),
                    words=cause.read_record(END_RECORD.get("dir"), cause.LAST_WORDS, run=a.run_id), facts=facts)
                # A signal its supervisor did not get: the agent's last commands (often its own kill or pkill), in
                # launcher.log, on the terminal and in exit.json (sandbox-ai why).
                commands = end_commands(a, a.end_cause)
                if commands:
                    a.end_cause["last_commands"] = commands
                    shown = "; ".join(f"[{entry['at']}] {entry['command']}" for entry in commands)
                    LOG.warning("start", f"the agent's last commands before it ended: {shown}")
                    print(f"agent-sandbox: {printable(a.end_cause['evidence'])}", file=sys.stderr)
                    print("agent-sandbox: the agent's last commands before it ended:", file=sys.stderr)
                    for entry in commands:
                        print(f"agent-sandbox:   [{entry['at']}] {entry['command']}", file=sys.stderr)
            except Exception as exc:  # noqa: BLE001 - never in the way of the rest of the clean-up
                LOG.debug("launcher", "why the run ended was not worked out", exc)
            try:
                if spend_watch is not None:
                    spend_watch.stop()
                if limits_watch is not None:
                    limits_watch.stop()
            except Exception as exc:  # noqa: BLE001
                print(f"agent-sandbox: spend: {printable(str(exc))[:300]}", file=sys.stderr)
            try:
                if monitor is not None:
                    monitor.stop()
            except Exception as exc:  # noqa: BLE001
                print(f"agent-sandbox: monitor: {printable(str(exc))[:300]}", file=sys.stderr)
            try:  # (before the safeguard watch stops: its record is one of the run's)
                review_workspaces_after_run(a, workspace_manifest,
                                            safeguard_watch.report if safeguard_watch is not None else None)
            except Exception as exc:  # noqa: BLE001 - the agent's exit status matters more
                print(f"agent-sandbox: workspace review: {printable(str(exc))[:300]}", file=sys.stderr)
            try:
                for line in safeguard_watch.stop() if safeguard_watch is not None else []:
                    print(f"agent-sandbox: {printable(line)}", file=sys.stderr)
            except Exception as exc:  # noqa: BLE001 - the agent's exit status matters more
                print(f"agent-sandbox: safeguards: the last read failed: {printable(str(exc))[:300]}", file=sys.stderr)
            try:
                for note in tool_dirs_changed(tools):
                    print(f"agent-sandbox: warning: {printable(note)}", file=sys.stderr)
            except Exception as exc:  # noqa: BLE001 - the check could not finish: say so, as a change would be
                print(f"agent-sandbox: warning: the PATH directories in the workspaces could not be checked "
                      f"({printable(str(exc))}); check them before running anything from this shell", file=sys.stderr)
            # Each login on its own: one that fails never keeps another's refresh from the store, and the
            # agent's own exit status survives any of them.
            try:
                if login_watch is not None:
                    login_watch.join(CLAUDE_LOCK_TIMEOUT + 5)
                for note in claude_sync_notes(writeback):
                    print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
                message = claude_writeback(home, pair, writeback) if writeback else None
                if message:
                    print(f"agent-sandbox: {message}", file=sys.stderr)
            except Exception as exc:  # noqa: BLE001 - whatever the agent left, keep its exit status
                print(f"agent-sandbox: could not write back the Claude login: {exc}", file=sys.stderr)
            try:  # --auth-from-session: a refresh back into the source session's kept HOME, never a running one's
                message = load_session_login_module().write_back(a, home) if getattr(a, "session_login", None) \
                    else None
                if message:
                    print(f"agent-sandbox: {printable(message)}", file=sys.stderr)
            except Exception as exc:  # noqa: BLE001 - as below: the agent's exit status survives it
                print(f"agent-sandbox: could not write back the login of the session it came from: "
                      f"{printable(str(exc))}", file=sys.stderr)
            with contextlib.suppress(Exception):  # noqa: BLE001 - (a login of the store given while it ran, too)
                stored += given_store_states(a, stored)
            for state in stored:  # the lead's and the --with agents' logins from the store
                try:
                    message = store_writeback(home, a, state)
                    if message:
                        print(f"agent-sandbox: {message}", file=sys.stderr)
                except Exception as exc:  # noqa: BLE001 - as above
                    print(f"agent-sandbox: could not write back the {state.get('agent') or a.agent} login to the "
                          f"login store: {exc}", file=sys.stderr)
            if memory is not None:
                try:
                    save_memory(a, home, memory)
                except Exception as exc:  # noqa: BLE001 - as above
                    print(f"agent-sandbox: memory: could not keep the changes of this run: {printable(exc)}",
                          file=sys.stderr)
            if privacy_after_run is not None:
                try:
                    privacy_after_run()
                except Exception as exc:  # noqa: BLE001 - as above
                    print(f"agent-sandbox: privacy: the check after the run failed: {printable(exc)}",
                          file=sys.stderr)
            pin_mcp_tools_after_run(a)
            try:  # the agent ended by itself: what the run got, into its project file (asked on this terminal)
                keep_at_end(a, status)
            except Exception as exc:  # noqa: BLE001 - as above: the agent's exit status survives it
                print(f"agent-sandbox: what the run got was not saved: {printable(str(exc))[:300]}", file=sys.stderr)
            if log_name:
                for line in connection_summary(a.log_dir.expanduser() / log_name):
                    print(f"agent-sandbox: {printable(line)}", file=sys.stderr)
            if activity is not None:  # last (a signal here skips no other cleanup); before the HOME goes
                activity.finish(status)
            ended = sys.exc_info()[1]
            if not getattr(a, "sandbox_outlived", None):  # (one that runs on has not ended: list shows it orphaned)
                history_event(a, "exit", status if status is not None else
                              ended.code if isinstance(ended, SystemExit) and isinstance(ended.code, int) else None)
            if getattr(a, "foreground_start", False):
                name = printable(current_run_name(a))
                print(f"agent-sandbox: {name} keeps its HOME; continue it with: sandbox-ai resume {name} (or remove "
                      f"it: sandbox-ai delete {name} --yes)", file=sys.stderr)


def explain_os_error(exc):
    """What a start that ended on a file where it needs a folder (EXC: EEXIST or ENOTDIR naming a path) says, with the way
    out - not "[Errno 17] File exists: PATH". None for anything else."""
    if not isinstance(exc, OSError) or exc.errno not in (errno.EEXIST, errno.ENOTDIR) or not exc.filename:
        return None
    path = os.fsdecode(exc.filename)
    return (f"{printable(path)} is in the way: the start needs a folder there (or below it) and finds a file; in a kept "
            f"HOME or a workspace the agent may have replaced it. Move it aside (mv {shlex.quote(path)} "
            f"{shlex.quote(path + '.old')}) or remove it, then start again")


def moved_aside(exc, a, attempted, read=None, terminal=None):
    """The start A ended on a file where it needs a folder (EXC: explain_os_error's): on a terminal asked once - No
    first, it is your file - and moved aside to PATH.old (PATH.old-2 ... when that is taken), noted in ATTEMPTED (a
    path is moved once). True: moved, the start is tried again. False: not asked (no terminal, a dry run, a session's
    supervisor), declined, or the move failed (said): the refusal stands."""
    if explain_os_error(exc) is None or a is None or getattr(a, "dry_run", False) or internal_start(a) or \
            not (FIXES.on_terminal() if terminal is None else terminal):
        return False
    path = os.fsdecode(exc.filename)
    while path and path != os.path.dirname(path) and not os.path.lexists(path):  # (ENOTDIR: a file above it)
        path = os.path.dirname(path)
    if f"moved:{path}" in attempted or not os.path.lexists(path) or os.path.isdir(path) and not os.path.islink(path):
        return False
    target = next(candidate for candidate in (path + ".old", *(f"{path}.old-{n}" for n in range(2, 1000)), None)
                  if candidate is None or not os.path.lexists(candidate))
    if target is None:
        return False
    if FIXES.answer(f"{printable(path)} is in the way: the start needs a folder there and finds a file. Move it aside "
                    f"to {printable(target)} and start again? [y/N]", read) not in FIXES.YES[1:5]:
        return False
    attempted.append(f"moved:{path}")
    try:
        os.rename(path, target)
    except OSError as error:
        print(f"agent-sandbox: {printable(path)} could not be moved aside: {printable(error.strerror or error)}",
              file=sys.stderr)
        return False
    print(f"agent-sandbox: moved {printable(path)} aside to {printable(target)}; the start goes on", file=sys.stderr)
    return True


def full_text(exc):
    """What a start (or a command on starts) that ended on a full file system (EXC: an OSError ENOSPC or EDQUOT naming
    its file) says: what
    could not be written, which file system that is (mostly XDG_RUNTIME_DIR, a small tmpfs, or the state folder) with
    its free space and inodes, and the fix - not "[Errno 28] No space left on device: PATH". "" for anything else."""
    if not isinstance(exc, OSError) or exc.errno not in (errno.ENOSPC, errno.EDQUOT) or not exc.filename:
        return ""
    path = printable(os.fsdecode(exc.filename))
    reason = exc.strerror or "No space left on device"
    try:
        spec = importlib.util.spec_from_file_location("sandbox_ai_statedirs_for_full", HERE / "statedirs.py")
        statedirs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(statedirs)
        found = statedirs.space(os.fsdecode(exc.filename))
        where = printable(statedirs.space_text(found)) if found else ""
    except Exception:  # noqa: BLE001 - the words only: the start has failed anyway
        where = ""
    return (f"{path} could not be written ({reason}): a file system sandbox-ai writes is full"
            + (f" - {where}" if where else "") + "; free space there (sandbox-ai gc --check shows what sandbox-ai "
            "can free), then try again")


def current_run_name(a):
    """The name of this run's start as it is now: `sandbox-ai rename` while it ran changed it in run.json (the name
    it started with no longer finds it)."""
    try:
        name = json.loads((Path(a.control_dir) / "run.json").read_text()).get("name")
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        name = None
    return name if isinstance(name, str) and name else a.start_name


START_ERROR = "SANDBOX_AI_START_ERROR"  # a session's supervisor: the file its start's failure is written to too
START_DONE = "start-done"  # next to it (sessions.START_DONE): there once the terminal was ready - the start is over


def note_start_error(text, environ=None):
    """A session's supervisor (sessions.launch sets START_ERROR to start-error.txt in the session's folder): the
    message that ended its start written there whole - before it is said on standard error - so that the terminal
    that waits for it says it as one block, its cause first, and never in pieces among other lines
    (sessions.failed_start). Not once the start is over (START_DONE): a later exception is the run's."""
    path = (environ if environ is not None else os.environ).get(START_ERROR)
    if not path or not os.path.isabs(path):
        return
    if os.path.lexists(os.path.join(os.path.dirname(path), START_DONE)):
        return  # the terminal was ready: what ends the run now is no failure of its start (sandbox-ai why)
    with contextlib.suppress(OSError):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(str(text)[:20000])


def relay_start_error(control, status, environ=None, limit=4000):
    """A run that ended with a status other than 0 after its sandbox said why it could not start (runtime.START_ERROR_FILE
    in CONTROL, the run's control directory: the firewall nft refused): that is the start's cause, written to
    START_ERROR as note_start_error does. Never through a link; printable, short."""
    if not control or not status:
        return
    path = Path(control) / RUNTIME.START_ERROR_FILE
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
        if not stat.S_ISREG(os.fstat(fd).st_mode):  # (before Python wraps it, which refuses a folder: R2C-8)
            os.close(fd)
            return
        with os.fdopen(fd, "rb") as stream:
            text = stream.read(limit).decode(errors="replace")
    except OSError:
        return
    text = printable(text).strip()
    if text:
        note_start_error(text, environ)


def sandbox_oom_kills(control, limit=32):
    """The processes the kernel's OOM killer ended in the sandbox's cgroup, as its supervisor counted them at the
    agent's end (runtime.OOM_FILE in CONTROL, the run's control directory: runtime.record_oom_kills); 0 when there is
    none, it is no number or no regular file. Never through a link."""
    if not control:
        return 0
    try:
        fd = os.open(Path(control) / RUNTIME.OOM_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            return 0
        with os.fdopen(fd, "rb") as stream:
            text = stream.read(limit).decode(errors="replace").strip()
    except OSError:
        return 0
    return int(text) if text.isdigit() else 0


def oom_at_end(a, memory_watch):
    """(the OOM kills of the run, the line that says them or None): the resource watch's count (a local engine on
    Linux, which said them itself), or the sandbox supervisor's when it counted more (sandbox_oom_kills: macOS, whose
    container runs in podman machine's VM, --podman-url, or a run too short for the watch to find its cgroup) - said
    here then, with the memory limit it ran into."""
    counted = getattr(memory_watch, "oom_counted", 0) or 0
    seen = sandbox_oom_kills(getattr(a, "control_dir", None))
    if seen <= counted:
        return counted, None
    ended = seen - counted
    limit = str(getattr(a, "memory", "") or "").strip().lower()
    given = f" (--memory {limit})" if limit and limit != "none" else ""
    return seen, (f"the sandbox ran out of memory{given}: the kernel ended {ended} process{'es' if ended != 1 else ''}; "
                  "start with a larger --memory, or run fewer things at once")


def interrupted_by(exc):
    """SIGINT when EXC (what ended the launcher) is Ctrl+C's KeyboardInterrupt - a start interrupted before its agent
    ran, or between its steps (why: "the supervisor got SIGINT", not "not known") -, else None."""
    return signal.SIGINT if isinstance(exc, KeyboardInterrupt) else None
