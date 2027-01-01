# Part 5 of 9 of sandbox/agent_sandbox.py: not a module. agent_sandbox.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of agent_sandbox.py.
def codex_config_with(text, keys, toml):
    """TEXT (~/.codex/config.toml) with each (table, key, value, TOML) of KEYS, and [(name, value)] of those the file
    set otherwise (replaced: telemetry is always off). A key the file sets on a line of its own (key = ..., or
    table.key = ... at the top) is rewritten there; top-level keys it lacks go first, a key of a table the file has
    goes below its [table] header, a table it lacks at the end. The result must parse to the same document with
    exactly these keys set, else ValueError: nothing is written that Codex could read otherwise."""
    original, document = text, toml.loads(text)
    top, tables, below, replaced = [], {}, {}, []
    for table, key, value, literal in keys:
        holder = document if table is None else document.get(table)
        if holder is not None and not isinstance(holder, dict):
            raise ValueError(f"{table} is not a table")
        if holder is not None and key in holder:
            if holder[key] != value:
                replaced.append((".".join(filter(None, (table, key))), holder[key]))
                text = codex_config_replaced(text, table, key, literal)
            continue
        line = f"{key} = {literal}"
        if table is None:
            top.append(line)
        elif holder is None:
            tables.setdefault(table, []).append(line)
        else:
            below.setdefault(table, []).append(line)
    for table, lines in below.items():
        headers = list(re.finditer(TOML_TABLE_HEADER.format(name=re.escape(table)), text, re.M))
        if len(headers) != 1:
            raise ValueError(f"[{table}] is not written as one plain [{table}] header")
        end = headers[0].end()
        text = text[:end] + "\n" + "\n".join(lines) + text[end:]
    if top:
        # A key before every table is a top-level key, whatever the file holds below it.
        text = "\n".join(top) + "\n" + text
    for table, lines in tables.items():
        text = text + ("" if not text or text.endswith("\n") else "\n") + f"\n[{table}]\n" + "\n".join(lines) + "\n"
    expected = toml.loads(original)  # a copy of DOCUMENT, dates and all
    for table, key, value, _ in keys:
        holder = expected if table is None else expected.setdefault(table, {})
        holder[key] = value
    if toml.loads(text) != expected:
        raise ValueError("the changed file would read differently")
    return text, replaced


def codex_config_replaced(text, table, key, literal):
    """TEXT with the line that sets KEY (of TABLE; None: top level) set to LITERAL: key = ... in the table's part
    (the top's for None), or table.key = ... at the top. ValueError where no such line is found (an inline table,
    a value over several lines): codex_config_with's check would refuse what is left anyway."""
    headers = [match.start() for match in re.finditer(r"^[ \t]*\[", text, re.M)]
    regions = []
    if table is None:
        regions.append((0, headers[0] if headers else len(text), re.escape(key)))
    else:
        for match in re.finditer(TOML_TABLE_HEADER.format(name=re.escape(table)), text, re.M):
            end = next((start for start in headers if start > match.start()), len(text))
            regions.append((match.end(), end, re.escape(key)))
        regions.append((0, headers[0] if headers else len(text), rf"{re.escape(table)}[ \t]*\.[ \t]*{re.escape(key)}"))
    for start, end, name in regions:
        line = re.compile(rf'^([ \t]*)(?:{name}|"{name}")[ \t]*=[^\n]*$', re.M).search(text, start, end)
        if line:
            written = ".".join(filter(None, (table, key))) if "." in line.group(0).split("=", 1)[0] else key
            return text[:line.start()] + f"{line.group(1)}{written} = {literal}" + text[line.end():]
    raise ValueError(f"{'.'.join(filter(None, (table, key)))} is not set on a line of its own")


def codex_telemetry_defaults(home, level):
    """Codex's telemetry, always off: ~/.codex/config.toml in the sandbox HOME turns off its analytics, feedback
    uploads, metrics (statsig), OpenTelemetry exports and update check (strict: the plugin sync too). A value of a
    --state-dir's or session's own file that would turn one on is replaced, and said (the lead gets the same as -c
    overrides: codex_telemetry_args)."""
    path = check_home_path(home, home / ".codex/config.toml")
    toml = load_privacy_module()._toml_module()
    keys = codex_telemetry_keys(level)
    try:
        text = read_config_bytes(path).decode() if path.exists() else ""
        if toml is None:
            if text.strip():
                raise ValueError("no TOML parser to read it with")
            content, kept = "\n".join(f"[{t}]\n{k} = {v}" if t else f"{k} = {v}" for t, k, _, v in keys) + "\n", []
        else:
            content, kept = codex_config_with(text, keys, toml)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"agent-sandbox: Codex's ~/.codex/config.toml is left as it is ({printable(str(exc))}); its telemetry "
              "is still off for the agent sandbox-ai starts (-c overrides), not for a Codex started from its shell: "
              "set analytics.enabled = false, feedback.enabled = false, otel.metrics_exporter = \"none\" and "
              "check_for_update_on_startup = false there", file=sys.stderr)
        return
    for name, value in kept:
        print(f"agent-sandbox: Codex: {name} = {printable(json.dumps(value))} in ~/.codex/config.toml is replaced "
              "(telemetry is always off)", file=sys.stderr)
    if content != text:
        replace_private(content.encode(), home, ".codex/config.toml")


def codex_own_instructions(home):
    """developer_instructions of the sandbox HOME's ~/.codex/config.toml (yours: a kit's, a session's), or None:
    the start's note is given as -c developer_instructions, which replaces the file's for the run - so the note is
    joined after yours (agent_command). A file that cannot be read or parsed: None (the note alone, as before)."""
    toml = load_privacy_module()._toml_module()
    if toml is None:
        return None
    try:
        path = check_home_path(home, home / ".codex/config.toml")
        value = toml.loads(read_config_bytes(path).decode()).get("developer_instructions") if path.exists() else None
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    return value if isinstance(value, str) and value.strip() and len(value) <= 65536 else None


def codex_bell_defaults(home):
    """Codex rings the terminal's bell where it asks (an approval) or waits (its turn is done): [tui]
    notification_method = "bel" and notification_condition = "always" in ~/.codex/config.toml of the sandbox HOME -
    each only where the file does not set it (the human's choice stays; notifications are on by default). The app's
    terminal tab shows the bell. A file that cannot be read or changed safely is left as it is."""
    path = check_home_path(home, home / ".codex/config.toml")
    toml = load_privacy_module()._toml_module()
    try:
        text = read_config_bytes(path).decode() if path.exists() else ""
        if toml is None:
            if text.strip():
                raise ValueError("no TOML parser to read it with")
            content = "[tui]\n" + "".join(f"{key} = {literal}\n" for _, key, _, literal in CODEX_BELL)
        else:
            tui = toml.loads(text).get("tui")
            if tui is not None and not isinstance(tui, dict):
                raise ValueError("tui is not a table")
            missing = [entry for entry in CODEX_BELL if entry[1] not in (tui or {})]
            content = codex_config_with(text, missing, toml)[0] if missing else text
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"agent-sandbox: Codex's ~/.codex/config.toml is left unchanged ({printable(str(exc))}); it rings no "
              "bell where it waits, so the app's terminal tab cannot show it", file=sys.stderr)
        return
    if content != text:
        replace_private(content.encode(), home, ".codex/config.toml")


def codex_companion_defaults(home):
    """Codex --with is started from the shell, without the launcher's --sandbox: its own sandbox cannot set up
    inside sandbox-ai's, so ~/.codex/config.toml says sandbox_mode = "danger-full-access" unless it says
    otherwise (sandbox-ai's sandbox is the boundary, as for the lead)."""
    path = check_home_path(home, home / ".codex/config.toml")
    try:
        text = read_config_bytes(path).decode() if path.exists() else ""
    except (OSError, ValueError) as exc:
        print(f"agent-sandbox: left sandbox ~/.codex/config.toml unchanged ({exc}); run codex with "
              "--sandbox danger-full-access", file=sys.stderr)
        return
    toml = load_privacy_module()._toml_module()
    if toml is None:
        if text.strip():  # without a parser only a file of its own is written
            print("agent-sandbox: left sandbox ~/.codex/config.toml unchanged (no TOML parser); run codex with "
                  "--sandbox danger-full-access", file=sys.stderr)
            return
    else:
        try:
            if "sandbox_mode" in toml.loads(text):
                return  # the choice in the file stays
        except ValueError:
            print("agent-sandbox: left sandbox ~/.codex/config.toml unchanged (it is not valid TOML); run codex "
                  "with --sandbox danger-full-access", file=sys.stderr)
            return
    # A key before every table is a top-level key, whatever the file holds below it.
    content = 'sandbox_mode = "danger-full-access"\n' + text
    if toml is not None:
        toml.loads(content)  # never write a file Codex could not read
    replace_private(content.encode(), home, ".codex/config.toml")


def auth_sources(agent):
    """[(source, sandbox target)]: the login store's files if it holds a login for AGENT, else the host's."""
    if store_login(agent) or chosen_login(agent):  # (a named login is that one or none: never another account)
        return store_sources(agent)
    return host_auth_sources(agent)


def host_auth_sources(agent):
    """[(source, sandbox target)] of this computer's own login of AGENT (its agent's files on the host), whether or
    not sandbox-ai's login store holds one too (`sandbox-ai login --status` shows both: the store's wins)."""
    home = Path.home()
    if agent == "codex":
        return [(Path(os.environ.get("CODEX_HOME") or (home / ".codex")) / "auth.json", AUTH_TARGETS[agent])]
    if agent == "claude":
        config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or (home / ".claude"))
        # A custom config directory can contain .claude.json; the default
        # HOME-based installation stores it next to ~/.claude instead.
        metadata = config / ".claude.json"
        if not metadata.is_file():
            metadata = home / ".claude.json"
        return [(config / ".credentials.json", AUTH_TARGETS[agent]),
                (metadata, ".claude.json")]
    if agent == "hermes":
        return [(Path(os.environ.get("HERMES_HOME") or (home / ".hermes")) / "auth.json", AUTH_TARGETS[agent])]
    if agent == "dsh":
        return [(Path(os.environ.get("DSH_HOME") or (home / ".dsh")) / ".credentials.yaml", AUTH_TARGETS[agent])]
    if agent == "qwen":
        return [(Path(os.environ.get("QWEN_HOME") or (home / ".qwen")) / "oauth_creds.json", AUTH_TARGETS[agent])]
    if agent == "goose":
        config = Path(os.environ.get("XDG_CONFIG_HOME") or (home / ".config"))
        return [(config / "goose" / "secrets.yaml", AUTH_TARGETS[agent])]
    if agent == "openhands":
        return [(home / ".openhands" / "settings.json", AUTH_TARGETS[agent])]
    if agent == "nanobot":
        return [(home / ".nanobot" / "config.json", AUTH_TARGETS[agent])]
    if agent == "letta":
        root = Path(os.environ.get("LETTA_CONFIG_DIR") or (home / ".letta"))
        return [(root / "lc-local-backend" / "providers" / "auth.json", AUTH_TARGETS[agent])]
    if agent == "pi":
        return [(Path(os.environ.get("PI_CODING_AGENT_DIR") or (home / ".pi/agent")) / "auth.json", AUTH_TARGETS[agent])]
    data = Path(os.environ.get("XDG_DATA_HOME") or (home / ".local/share"))
    return [(data / "opencode/auth.json", AUTH_TARGETS[agent])]


def opencode_catalog():
    return Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache")) / "opencode/models.json"


def auth_mode(a):
    if a.no_auth:
        return "none"
    if a.copy_auth:
        return "copy"
    if a.auth_file:
        return "file"
    if a.import_codex_auth:
        return "codex_import"
    if getattr(a, "auth_from_session", None):
        return "session"
    targets = {AUTH_TARGETS[a.agent]}
    if a.agent == "claude":
        targets.add(".claude.json")
    if any(":" in value and str(PurePosixPath(value.rsplit(":", 1)[1])) in targets for value in a.copy):
        return "manual"
    # --llm: the endpoint is the provider; the cloud login is not needed, so it is not handed over.
    return "none" if getattr(a, "llm", None) else "auto"


def auth_plan(a):
    """Planned auth copies as [(host source, sandbox target)]; paths only, never contents.

    Automatic mode is resolved at start, so a dry run never discovers credentials."""
    mode = auth_mode(a)
    if mode == "auto":
        return "automatic at start: existing default credential files of this agent"
    if mode == "copy":
        sources = auth_sources(a.agent)
        plan = [sources[0]] + [(src, dest) for src, dest in sources[1:] if src.is_file()]
    elif mode == "file":
        plan = [(a.auth_file.expanduser(), AUTH_TARGETS[a.agent])]
    elif mode == "codex_import":
        plan = [(a.import_codex_auth.expanduser(), AUTH_TARGETS["opencode"])]
    elif mode == "session":  # (read at the start: a dry run reads no session's HOME)
        plan = [(f"session {a.auth_from_session}", AUTH_TARGETS[a.agent])] + (
            [(f"session {a.auth_from_session}", ".claude.json")] if a.agent == "claude" else [])
    elif mode == "manual":
        targets = {AUTH_TARGETS[a.agent], ".claude.json"}
        plan = [(Path(value.rsplit(":", 1)[0]).expanduser(), value.rsplit(":", 1)[1]) for value in a.copy
                if str(PurePosixPath(value.rsplit(":", 1)[1])) in targets]
    else:
        plan = []
    return [{"source": str(src), "target": "/root/" + str(PurePosixPath(dest))} for src, dest in plan]


HOME_FOLDERS = (".claude", ".codex", ".config", ".local", ".local/share", ".local/state", ".cache")


def move_aside_files(home):
    """A kept HOME is the agent's: a folder of it that the agent replaced by a file (the launcher needs the folder) is
    moved aside - NAME.moved-N, not removed - and the start goes on. The lines to say."""
    lines = []
    for relative in HOME_FOLDERS:
        path = Path(home) / relative
        try:
            # (each folder above it in the HOME is a real one: through a link there - .local a link to a folder of the
            # host - the look went outside the HOME, and a file called share or state there was renamed)
            if not all(stat.S_ISDIR(os.lstat(above).st_mode) for above in path.parents if above != Path(home)
                       and Path(home) in above.parents):
                continue
            info = os.lstat(path)
        except OSError:
            continue
        if stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):  # (a link has its own refusal: check_home_path)
            continue
        number = 1
        while os.path.lexists(f"{path}.moved-{number}"):
            number += 1
        os.rename(path, f"{path}.moved-{number}")
        lines.append(f"{relative} of the HOME was a file, not a folder (the agent replaced it?); moved to "
                     f"{relative}.moved-{number} in {home}, a new folder is made in its place")
    return lines


def prepare_home(a, home):
    """Populate sandbox HOME; returns the auth copies made as [(source, relative target)]."""
    copies, copied = [], []
    for line in move_aside_files(home):
        print(f"agent-sandbox: {printable(line)}", file=sys.stderr)
    if a.copy_auth and a.agent in NO_LOGIN_AGENTS:  # (validate says so first)
        raise ValueError(f"--copy-auth: {a.agent} has no login of its own to copy")
    if a.copy_auth:
        sources = auth_sources(a.agent)
        if not sources[0][0].is_file():
            raise ValueError(f"Auth JSON missing: {sources[0][0]}; log in with `sandbox-ai login {a.agent}` "
                             "or on the host, or use --auth-file")
        # A login already in a reused HOME is kept (Claude's is refreshed by the newest-wins sync below).
        copies.extend((src, dest, True) for src, dest in sources if src.is_file() and not (home / dest).exists())
    if a.auth_file:
        copies.append((a.auth_file, AUTH_TARGETS[a.agent], False))
    if getattr(a, "auth_from_session", None):
        # Another session's login (session_login.copy_into: read as untrusted, checked; a login already in a reused
        # HOME is kept). What write_back compares at the end goes into a.session_login.
        copied += load_session_login_module().copy_into(a, home)
    for value in a.copy:
        if ":" not in value:
            raise ValueError("Copy syntax: SRC:HOME_RELATIVE_DEST")
        src, dest = value.rsplit(":", 1)
        copies.append((Path(src), dest, False))
    for source, dest, discovered in copies:
        if not discovered and os.path.lexists(home.joinpath(*PurePosixPath(dest).parts)) and \
                not (PurePosixPath(dest).is_absolute() or ".." in PurePosixPath(dest).parts):
            # A reused HOME (a kept start resumed, --state-dir) has it from its earlier start: kept, as a login
            # there is (--copy-auth) - every resume of a start with --copy or --auth-file was refused "Refusing to
            # overwrite existing sandbox file" (review 0.2.92 launcher r1).
            continue
        (copy_auth_file if discovered else copy_private)(source, home, dest)
        copied.append((source, dest))
    if a.local_config:
        replace_private(read_config_bytes(Path(a.local_config).expanduser().resolve()), home,
                        ".config/opencode/opencode.jsonc")
    if a.import_codex_auth and not os.path.lexists(home / AUTH_TARGETS["opencode"]):  # (a reused HOME's: kept)
        imported = opencode_auth_from_codex(a.import_codex_auth)
        with tempfile.TemporaryDirectory(prefix="agent-auth-import-") as directory:
            source = Path(directory) / "auth.json"
            source.write_text(json.dumps(imported))
            source.chmod(0o600)
            copy_private(source, home, AUTH_TARGETS["opencode"])
        copied.append((a.import_codex_auth, AUTH_TARGETS["opencode"]))
    if auth_mode(a) == "auto" and a.agent not in NO_LOGIN_AGENTS:
        for source, dest in auth_sources(a.agent):
            target = home / dest
            if target.is_symlink():
                raise ValueError(f"Auth destination is a symlink: {dest}")
            if source.is_file() and not target.exists():
                copy_auth_file(source, home, dest)
                copied.append((source, dest))
    pair = claude_credential_pair(a, home)
    if pair:
        check_home_path(home, pair[1])
    if pair and pair[1].exists():
        with claude_login_lock():  # never between another run's compare and its swap
            try:
                if claude_recover_writeback(home, pair):
                    print("agent-sandbox: the Claude login refreshed in an earlier run of this HOME was never "
                          "written back; wrote it back now", file=sys.stderr)
            except (OSError, ValueError) as exc:
                print(f"agent-sandbox: could not write back the Claude login of an earlier run: {exc}",
                      file=sys.stderr)
            # The source is the authority: its login replaces whatever a previous run left.
            sync_claude_credentials(*pair, sandbox="target", newer_only=False)
    if a.state_dir:
        # Recorded only while this HOME shares the source's login; any other run (--no-auth, another
        # account) forgets it, so a later start never takes that login for a missed write-back.
        remember_sync("claude", home, oauth_token_digest(claude_oauth(pair[0])) if pair else None)
        for agent in team(a):  # the agents --with too: their logins may come from the store
            sync_store_login(a, home, agent)
    copied += companion_logins(a, home)
    if "claude" in team(a):
        claude_default_settings(home, skip_danger_prompt=a.dangerously_skip_permissions)
        claude_default_state(home, claude_api_keys(a), token=bool(getattr(a, "auth_setup_token", False)))
        claude_trusted_workspaces(a, home)
        if a.state_dir and not a.mcp_socket_dir:
            # A kept HOME: servers an attach --live of a run killed on the way left in ~/.claude.json.
            with contextlib.suppress(Exception):
                for name in load_mcp_module().forget_live_entries(home):
                    print(f"agent-sandbox: took the MCP server {printable(name)} an earlier run attached while it "
                          "ran out of ~/.claude.json (this start names its servers itself)", file=sys.stderr)
    if "codex" in team(a) and not getattr(a, "helper_of", None):
        codex_trusted_workspaces(a, home)  # a helper's /work is the lead's too: never trusted for its settings
    if "codex" in companions(a):
        codex_companion_defaults(home)
    if "codex" in team(a) and runs_agent(a):
        codex_telemetry_defaults(home, telemetry_level(a))
        codex_bell_defaults(home)
    if a.agent == "codex" and runs_agent(a):
        # Your own developer_instructions stay: the start's note (-c developer_instructions) is joined after them.
        a.codex_own_instructions = codex_own_instructions(home)
    if "opencode2" in team(a) and runs_agent(a):
        # Its shared background service off: every command runs its own server and ends with it (opencode2.py).
        relative = load_opencode2_module().SERVICE_FILE
        try:
            target = check_home_path(home, home / relative)
            try:
                current = read_config_bytes(target).decode("utf-8", "replace")
            except (FileNotFoundError, ValueError):
                current = None  # none, or not a regular file of a sane size: replaced
            settings = load_opencode2_module().service_settings(current)
            if settings is not None:
                replace_private(settings.encode(), home, relative)
        except (OSError, ValueError) as exc:
            print(f"agent-sandbox: left sandbox ~/{relative} unchanged ({exc}); OpenCode 2 may start its shared "
                  "background service", file=sys.stderr)
    if "opencode" in team(a):
        catalog = opencode_catalog()
        target = home / ".cache/opencode/models.json"
        if catalog.is_file() and not target.exists():
            copy_private(catalog, home, ".cache/opencode/models.json")
    if a.llm:
        load_llm_module().prepare_home(a, home, replace_private, update_json_defaults, CLAUDE_STATE_LIMIT)
        for agent in companions(a) if runs_agent(a) else []:
            # Each agent --with on the run's server: its configuration of that server in the HOME, as its own start
            # writes it (Claude Code's settings, OpenCode's provider file; the managed ones are companion_files').
            load_llm_module().prepare_home(companion_llm_view(a, agent), home, replace_private, update_json_defaults,
                                           CLAUDE_STATE_LIMIT)
    if "zcode" in team(a) and runs_agent(a) and not a.probe:
        zcode_home(a, home)
    if a.agent == "opencode" and thinking_shown(a) is not None and runs_agent(a):
        opencode_thinking(home, thinking_shown(a))
    if a.agent in HOME_THINKING and thinking_shown(a) is not None and runs_agent(a):
        home_thinking(home, a.agent, thinking_shown(a))
    for name in [".codex", ".claude", ".config", ".local/share", ".cache"]:
        # A symlink planted in a persistent HOME must not make us create directories elsewhere.
        check_home_path(home, home / name).mkdir(mode=0o700, parents=True, exist_ok=True)
    return copied


def zcode_home(a, home):
    """ZCode's files in the sandbox HOME (it has no variable for either, nor a read-only layer: zcode.py): its provider
    file for the Z.ai key of --api-key api.z.ai=NAME (an --llm start's was written by llm.prepare_home; a file of your own
    is kept apart and comes back when a start has none of ours to write) and the --mcp servers in its runtime configuration (the user's other settings kept)."""
    zcode = load_zcode_module()
    keys = [name for host, name, _ in api_key_values(a, check=False) if host == zcode.ZAI_HOST]
    if keys and not getattr(a, "llm", None):
        load_llm_module().zcode_write_provider(zcode.zai_provider_file(API_KEY_PLACEHOLDER.format(name=keys[0])), home,
                                               replace_private, "--api-key")
    elif not keys and not getattr(a, "llm", None):
        load_llm_module().zcode_drop_provider(home)  # an earlier start's, kept in the HOME: no model of ours this time
    names = stdio_mcp_names(a) if not getattr(a, "helper_of", None) else []
    if names:
        servers = zcode.mcp_servers(names, mcp_bridge_args, mcp_tool_timeouts(a))
        problem = update_json_defaults(home, zcode.RUNTIME_CONFIG, zcode.runtime_config_apply(servers))
        if problem:
            print(f"agent-sandbox: left sandbox ~/{zcode.RUNTIME_CONFIG} unchanged ({printable(problem)}): ZCode "
                  "does not get the --mcp servers of this start", file=sys.stderr)


def replace_private(content, home, relative):
    """Atomically replace a sandbox-HOME file with CONTENT unless it already matches; never follows symlinks."""
    target = check_home_path(home, home / relative)
    try:
        if read_config_bytes(target) == content:
            return False
    except FileNotFoundError:
        pass
    except ValueError:
        if target.is_symlink():
            raise
        # Not a regular file (FIFO, device, oversized): replaced below without reading it.
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".replace-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(content)
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return True


# Only these claudeAiOauth fields cross the sandbox boundary, with these types.
# Rotating token fields always come from the newer side; descriptive fields
# are taken from it only when the receiving side has none.
OAUTH_TOKEN_FIELDS = {"accessToken": str, "refreshToken": str, "expiresAt": (int, float),
                      "refreshTokenExpiresAt": (int, float)}
OAUTH_INFO_FIELDS = {"scopes": list, "subscriptionType": str, "subscriptionTypeSource": str,
                     "rateLimitTier": str}


def oauth_fields(oauth, fields):
    return {key: value for key, value in oauth.items() if key in fields and isinstance(value, fields[key])
            and not isinstance(value, bool) and (not isinstance(value, list) or all(isinstance(v, str) for v in value))}


def check_home_path(home, path):
    """Refuse a sandbox-HOME path whose file or parent directories are symlinks the agent planted."""
    for part in [path, *path.parents]:
        if part == home:
            return path
        if part.is_symlink():
            raise ValueError(f"Sandbox path is a symlink, refusing to use it: {part}")
    raise ValueError(f"Path outside the sandbox HOME: {path}")


STATE_LOCK = ".sandbox-ai.lock"


@contextlib.contextmanager
def state_dir_lock(home, option="--state-dir"):
    """Exclusive lock on a --state-dir for the whole run: two runs on one HOME would overwrite each
    other's logins and settings. The agent can write the HOME, so the file is never followed as a
    symlink, never waited on as a FIFO, and the PID goes only into a private file of ours. The same for a kept
    profile of the sandbox's browser (OPTION --browser-profile), which its browser can write."""
    try:
        fd = os.open(home / STATE_LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                     0o600)
    except OSError as exc:
        raise ValueError(f"{option} {home}: cannot open its lock file {STATE_LOCK}: {exc.strerror}") from None
    try:
        info = os.fstat(fd)
        # A hard link would make us overwrite another file with the PID.
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
            raise ValueError(f"{option} {home}: {STATE_LOCK} is not a private regular file; remove it")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            holder = os.pread(fd, 16, 0).decode(errors="replace").strip()
            holder = f" (PID {holder})" if holder.isdigit() else ""
            raise ValueError(f"{option} {home} is in use by another run{holder}; wait for it to end or "
                             "choose another directory") from None
        os.ftruncate(fd, 0)
        os.pwrite(fd, f"{os.getpid()}\n".encode(), 0)
        yield fd
    finally:
        os.close(fd)


def update_json_defaults(home, relative, apply, limit=CONFIG_LIMIT, keep_mode=False):
    """Let apply() add missing keys to a sandbox-HOME JSON object; existing values always win.

    apply(document) returns whether it changed anything; an unchanged file is
    never rewritten, so a Claude already running on a shared HOME keeps its
    writes. KEEP_MODE: a file replaced keeps its permission bits (else 0600). Returns None when done, else why the
    file was left untouched."""
    path = check_home_path(home, home / relative)
    exists = path.exists()
    mode = 0o600
    if keep_mode and exists:
        with contextlib.suppress(OSError):
            mode = stat.S_IMODE(path.stat().st_mode) & 0o666 or 0o600
    try:
        document = json.loads(read_config_bytes(path, limit)) if exists else {}
    except (OSError, ValueError, RecursionError) as exc:
        return str(exc) or type(exc).__name__  # Never rewrite a file we cannot parse.
    if not isinstance(document, dict):
        return f"{path} does not hold a JSON object"
    if not apply(document) and exists:
        return None
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".defaults-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), mode)
            # A lone surrogate (an agent's "\ud800" in a kept HOME's file: JSON holds it, UTF-8 text does not) is
            # written as the escape it was; everything else as it is.
            stream.write(re.sub("[\ud800-\udfff]", lambda found: f"\\u{ord(found.group()):04x}",
                                json.dumps(document, indent=2, ensure_ascii=False)))
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return None


def claude_default_settings(home, skip_danger_prompt=False):
    """Default Claude model and effort; existing settings always win. SKIP_DANGER_PROMPT
    (--dangerously-skip-permissions): Claude's "Bypass Permissions mode" confirmation is answered already;
    the choice was made on the launcher's command line, and the sandbox stays in force."""
    def apply(document):
        changed = "model" not in document or "modelSettings" not in document or "preferredNotifChannel" not in document
        document.setdefault("preferredNotifChannel", CLAUDE_DEFAULT_NOTIFICATION)
        if skip_danger_prompt and document.get("skipDangerousModePermissionPrompt") is not True:
            document["skipDangerousModePermissionPrompt"], changed = True, True
        document.setdefault("model", CLAUDE_DEFAULT_MODEL)
        models = document.setdefault("modelSettings", {})
        if isinstance(models, dict):
            changed |= CLAUDE_DEFAULT_MODEL not in models
            current = models.setdefault(CLAUDE_DEFAULT_MODEL, {})
            if isinstance(current, dict):
                changed |= "effortLevel" not in current
                current.setdefault("effortLevel", CLAUDE_DEFAULT_EFFORT)
        return changed
    update_json_defaults(home, ".claude/settings.json", apply)


CLAUDE_KEY_SUFFIX = 20  # Claude Code remembers its answer to "use this API key?" by the last 20 characters of the key


def claude_api_keys(a):
    """The values of ANTHROPIC_API_KEY this start gives Claude Code: --api-key's placeholder, --secret-env's key,
    --env's host variable (not in a run with --llm: its variables replace that one)."""
    if getattr(a, "llm", None):
        return []
    try:
        found = [api_key_environment(a).get("ANTHROPIC_API_KEY"), secret_environment(a).get("ANTHROPIC_API_KEY"),
                 os.environ.get("ANTHROPIC_API_KEY") if "ANTHROPIC_API_KEY" in a.env else None]
    except ValueError:
        return []  # (validate reports a wrong one)
    return [value for value in found if isinstance(value, str) and len(value) >= CLAUDE_KEY_SUFFIX]


def claude_default_state(home, keys=(), token=False):
    """Mark first-run onboarding done when the sandbox holds a usable login or the start gives Claude Code an API key.

    Without hasCompletedOnboarding (and a theme) in ~/.claude.json, Claude Code
    runs its setup screens, which include the login step, even though
    ~/.claude/.credentials.json is valid. That happens whenever the host has no
    ~/.claude.json to copy or a persistent sandbox HOME kept an incomplete one.
    KEYS: the values of ANTHROPIC_API_KEY of this start (claude_api_keys): with one the setup is as done, and Claude
    Code's question "Do you want to use this API key?" is answered yes for each, as it would remember it
    (customApiKeyResponses.approved: the last 20 characters). TOKEN: the start gives it a setup token
    (--auth-setup-token): the setup is as done too."""
    credentials = check_home_path(home, home / AUTH_TARGETS["claude"])
    oauth = claude_oauth(credentials, follow=False)
    if oauth is not None:
        refresh_expiry = oauth.get("refreshTokenExpiresAt")
        if (isinstance(refresh_expiry, (int, float)) and not isinstance(refresh_expiry, bool)
                and refresh_expiry / 1000 <= time.time()):
            oauth = None  # The login cannot be refreshed any more; onboarding offers a new one.
    if oauth is None and not keys and not token:
        return  # No login to keep: let Claude's onboarding offer one.
    def apply(document):
        changed = False
        # Claude never writes false here; anything but true would re-run setup.
        if document.get("hasCompletedOnboarding") is not True:
            document["hasCompletedOnboarding"] = changed = True
        if not isinstance(document.get("theme"), str) or not document["theme"]:
            document["theme"], changed = "dark", True
        if keys:
            answers = document.get("customApiKeyResponses")
            if not isinstance(answers, dict):
                answers = document["customApiKeyResponses"] = {}
                changed = True
            approved = answers.get("approved")
            if not isinstance(approved, list):
                approved = answers["approved"] = []
                changed = True
            if not isinstance(answers.get("rejected"), list):
                answers["rejected"] = []
                changed = True
            for key in keys:
                suffix = key[-CLAUDE_KEY_SUFFIX:]
                if suffix not in approved:
                    approved.append(suffix)
                    changed = True
                if suffix in answers["rejected"]:
                    answers["rejected"].remove(suffix)  # (this start gives the key on purpose)
        return changed
    problem = update_json_defaults(home, ".claude.json", apply, CLAUDE_STATE_LIMIT)
    if problem:
        print(f"agent-sandbox: left sandbox ~/.claude.json unchanged ({problem}); "
              "Claude may ask to log in again", file=sys.stderr)


def claude_trusted_workspaces(a, home):
    """Mark the sandbox paths of the workspaces as trusted, so Claude does not ask on every start:
    you chose these directories yourself. Other projects in ~/.claude.json stay as they are."""
    def apply(document):
        projects = document.setdefault("projects", {})
        if not isinstance(projects, dict):
            return False
        changed = False
        for _, dest in workspace_targets(a):
            project = projects.setdefault(dest, {})
            if isinstance(project, dict) and project.get("hasTrustDialogAccepted") is not True:
                project["hasTrustDialogAccepted"] = changed = True
        return changed
    problem = update_json_defaults(home, ".claude.json", apply, CLAUDE_STATE_LIMIT)
    if problem:
        print(f"agent-sandbox: left sandbox ~/.claude.json unchanged ({problem}); "
              "Claude may ask whether you trust the workspace", file=sys.stderr)


def codex_trusted_workspaces(a, home):
    """The same for Codex: [projects."PATH"] trust_level = "trusted" in ~/.codex/config.toml for every
    workspace without an entry; an entry already there (also "untrusted") is kept."""
    path = check_home_path(home, home / ".codex/config.toml")
    try:
        text = read_config_bytes(path).decode() if path.exists() else ""
    except (OSError, ValueError) as exc:
        print(f"agent-sandbox: left sandbox ~/.codex/config.toml unchanged ({exc}); "
              "Codex may ask whether you trust the workspace", file=sys.stderr)
        return
    toml = load_privacy_module()._toml_module()
    dests = [dest for _, dest in workspace_targets(a) if not any(c in dest for c in '"\\\n\r')]
    if toml is not None:
        try:
            projects = toml.loads(text).get("projects", {})
        except ValueError:
            print("agent-sandbox: left sandbox ~/.codex/config.toml unchanged (it is not valid TOML); "
                  "Codex may ask whether you trust the workspace", file=sys.stderr)
            return
        missing = [dest for dest in dests if not (isinstance(projects, dict) and dest in projects)]
    else:
        # Without a TOML parser (Python before 3.11, no tomli): only a file that never mentions projects.
        missing = [] if "projects" in text else dests
    if not missing:
        return
    addition = "".join(f'\n[projects."{dest}"]\ntrust_level = "trusted"\n' for dest in missing)
    new = (text.rstrip("\n") + "\n" + addition).lstrip("\n")
    if toml is not None:
        try:
            toml.loads(new)
        except ValueError:  # e.g. projects written as an inline table: a table cannot be added to it
            return
    replace_private(new.encode(), home, ".codex/config.toml")


def claude_oauth(path, follow=True):
    """Validated claudeAiOauth block, or None.

    follow=False for sandbox-side files: no symlinks, regular files of bounded
    size only, so a planted FIFO, device or huge file cannot hang or exhaust us."""
    try:
        data = Path(path).read_bytes() if follow else read_config_bytes(path)
    except (OSError, ValueError):
        return None
    return claude_oauth_from(data)


def claude_oauth_from(data):
    """The validated claudeAiOauth block of a credentials file's contents (bytes), or None."""
    try:
        oauth = json.loads(data)["claudeAiOauth"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return None
    if not (isinstance(oauth, dict) and timestamp_ms(oauth.get("expiresAt"))
            and all(isinstance(oauth.get(key), str) and oauth[key] for key in ("accessToken", "refreshToken"))):
        return None
    if "refreshTokenExpiresAt" in oauth and not timestamp_ms(oauth["refreshTokenExpiresAt"]):
        return None
    return oauth


def timestamp_ms(value):
    """A plausible millisecond timestamp: a finite number in 0 <= value < 2**53, not a bool."""
    return (isinstance(value, (int, float)) and not isinstance(value, bool) and value == value
            and 0 <= value < 2 ** 53)


# Access tokens live hours; anything claiming far longer is not a real refresh.
OAUTH_MAX_LIFETIME = 31 * 24 * 3600


def sync_claude_credentials(source, target, sandbox=None, newer_only=True, accounts=None):
    """Anthropic rotates refresh tokens: whichever side refreshed last holds the
    only valid pair. Copy it over the older side; never downgrade.

    sandbox: "source" or "target", the side the agent could have tampered with.
    newer_only=False lets SOURCE win whenever its tokens differ: the host at
    start, because the sandbox's expiresAt is the agent's to choose.
    A sandbox's login (sandbox="source") replaces only a login of the same account, checked with Anthropic
    (claude_same_account; ACCOUNTS: its cache, a state dict), never another account's or none."""
    new = claude_oauth(source, follow=sandbox != "source")
    if new is None or Path(target).exists() and Path(source).resolve() == Path(target).resolve():
        return False
    if sandbox == "source" and not 0 < new["expiresAt"] / 1000 <= time.time() + OAUTH_MAX_LIFETIME:
        return False
    old = claude_oauth(target, follow=sandbox != "target")
    if old is not None and (old["expiresAt"] >= new["expiresAt"] if newer_only else
                            all(old.get(key) == new.get(key) for key in OAUTH_TOKEN_FIELDS)):
        return False
    if sandbox == "source" and (old is None or claude_same_account(
            {} if accounts is None else accounts, target, old, new, final=True) != "same"):
        return False
    if not Path(target).parent.is_dir():
        return False
    if Path(target).is_symlink():
        raise ValueError(f"Credential target is a symlink: {target}")
    try:
        # The sandbox side is read without following links and bounded in size.
        data = read_config_bytes(target) if sandbox == "target" else Path(target).read_bytes()
    except (OSError, ValueError):
        data = None
    fd, temporary = tempfile.mkstemp(prefix=".credentials-", dir=Path(target).parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(merge_claude_login(data, new))
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return True


def merge_claude_login(data, new):
    """The credentials file DATA (bytes, or None) with the login NEW in its claudeAiOauth block, as bytes: NEW's
    token fields, descriptive fields from DATA where it has them (else NEW's), everything else in DATA kept (the
    OAuth tokens of MCP servers). Contents DATA cannot be read as a JSON object count as empty."""
    try:
        document = json.loads(data) if data is not None else {}
    except (ValueError, RecursionError):
        document = {}
    document = document if isinstance(document, dict) else {}
    current = document.get("claudeAiOauth")
    current = current if isinstance(current, dict) else {}
    document["claudeAiOauth"] = {**oauth_fields(new, OAUTH_INFO_FIELDS), **oauth_fields(current, OAUTH_INFO_FIELDS),
                                 **oauth_fields(new, OAUTH_TOKEN_FIELDS)}
    return json.dumps(document).encode()


def claude_token_status(path):
    """One line about the copied Claude login; never token contents."""
    oauth = claude_oauth(path, follow=False)
    if oauth is None:
        return "no usable Claude login in the sandbox; run `claude auth login` on the host"
    hours = (oauth["expiresAt"] / 1000 - time.time()) / 3600
    if hours <= 0:
        return "Claude access token expired; Claude refreshes it on first use (needs network)"
    return f"Claude access token valid for {hours:.1f} h"


def credential_digest(path):
    """SHA-256 of a host credential file, or None if it does not exist or cannot be read."""
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def oauth_token_digest(oauth):
    """SHA-256 of a Claude login's tokens, or None; stands for them without revealing them."""
    if oauth is None:
        return None
    return hashlib.sha256(json.dumps(oauth_fields(oauth, OAUTH_TOKEN_FIELDS), sort_keys=True).encode()).hexdigest()


# Which Anthropic account a Claude OAuth access token belongs to, asked the way Claude Code asks it itself (taken
# from the bundle of Claude Code 2.1.319: GET `${BASE_API_URL}/api/oauth/profile` with BASE_API_URL
# https://api.anthropic.com and the headers Authorization: Bearer <access token>, Content-Type: application/json;
# the answer {"account": {"uuid": ...}, "organization": {"uuid": ...}} is what Claude keeps in ~/.claude.json as
# oauthAccount.accountUuid and .organizationUuid). Should Anthropic move it, every lookup fails and no sandbox login
# is written back any more (fail closed): then this constant is the one place to change.
CLAUDE_PROFILE_URL = "https://api.anthropic.com/api/oauth/profile"
CLAUDE_PROFILE_TIMEOUT = 5
CLAUDE_PROFILE_LIMIT = 1 << 20
# Seconds after a failed lookup (network, rate limit, server error) before Anthropic is asked again during a run.
CLAUDE_ACCOUNT_RETRY = 60.0


def claude_profile_account(access_token, timeout=CLAUDE_PROFILE_TIMEOUT):
    """(account uuid, organization uuid) Anthropic names for the Claude OAuth ACCESS_TOKEN, or None when it refuses
    the token (401, 403) or names no account. OSError when it could not be asked (network, timeout, rate limit,
    server error, a redirect): then nothing is known.

    Called by the launcher on the host, never inside a sandbox. TLS is verified; a redirect is not followed (it
    would carry the token along); the token appears in no exception and no message."""
    import http.client
    import urllib.error
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None  # urllib then raises the 3xx as an HTTPError

    request = urllib.request.Request(CLAUDE_PROFILE_URL, headers={
        "Authorization": f"Bearer {access_token}", "Content-Type": "application/json", "Cache-Control": "no-cache",
        "User-Agent": f"sandbox-ai/{__version__}"})
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=timeout) as response:
            body = response.read(CLAUDE_PROFILE_LIMIT + 1)
    except urllib.error.HTTPError as exc:
        exc.close()
        if exc.code in (401, 403):
            return None
        raise OSError(f"Anthropic answered the account lookup with HTTP {exc.code}") from None
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise OSError(f"the account lookup at Anthropic failed ({type(exc).__name__})") from None
    try:
        document = json.loads(body) if len(body) <= CLAUDE_PROFILE_LIMIT else None
    except (ValueError, RecursionError):
        raise OSError("Anthropic's answer to the account lookup is no JSON") from None
    if not isinstance(document, dict):
        return None
    ids = tuple(document[key].get("uuid") if isinstance(document.get(key), dict) else None
                for key in ("account", "organization"))
    return ids if all(isinstance(value, str) and value for value in ids) else None


def claude_account_file(source):
    """The Claude account state (.claude.json) that belongs to the credentials file SOURCE, as auth_sources picks
    it: the login store's own, else the one in the config directory if it has one, else ~/.claude.json."""
    store = auth_store("claude")
    if Path(source) == store / AUTH_TARGETS["claude"] or (
            auth_store() in Path(source).parents and Path(source).name == Path(AUTH_TARGETS["claude"]).name):
        return Path(source).parent.parent / ".claude.json"  # (a login store's own, a named one's too)
    beside = Path(source).parent / ".claude.json"
    return beside if beside.is_file() else Path.home() / ".claude.json"


def claude_file_account(path):
    """(account uuid, organization uuid) of oauthAccount in the Claude account state PATH, or None. Only for the
    host's or the login store's own file: what a sandbox's file says is the agent's to write."""
    try:
        document = json.loads(read_config_bytes(Path(path).resolve(), CLAUDE_STATE_LIMIT))
    except (OSError, ValueError, RecursionError):
        return None
    account = document.get("oauthAccount") if isinstance(document, dict) else None
    if not isinstance(account, dict):
        return None
    ids = account.get("accountUuid"), account.get("organizationUuid")
    return ids if all(isinstance(value, str) and value for value in ids) else None


def claude_token_account(state, oauth, final=False):
    """The account of the Claude login OAUTH as Anthropic names it for its access token (claude_profile_account):
    the (account, organization) pair, False when Anthropic refuses the token or names none, "failed" when it could
    not be asked now, "later" while a failed lookup is less than CLAUDE_ACCOUNT_RETRY seconds ago (FINAL, the end of
    a run, asks anyway). Each token is asked about once: answers are kept in STATE["accounts"] under the token's
    digest, the time of the next try in STATE["account_retry"]."""
    cache = state.setdefault("accounts", {})
    key = hashlib.sha256(oauth["accessToken"].encode()).hexdigest()
    if key in cache:
        return cache[key]
    retry = state.get("account_retry")
    if retry is not None and time.monotonic() < retry and not final:
        return "later"
    try:
        answer = claude_profile_account(oauth["accessToken"])
    except OSError:
        state["account_retry"] = time.monotonic() + CLAUDE_ACCOUNT_RETRY
        return "failed"
    state["account_retry"] = None
    if len(cache) >= 64:
        cache.clear()
    cache[key] = tuple(answer) if answer else False
    return cache[key]


def claude_same_account(state, host, source, box, final=False):
    """Whether the sandbox's Claude login BOX belongs to the same account (and organization) as SOURCE, the login of
    the credentials file HOST (the host's or the login store's): "same"; "other" (another account); "unknown" (one
    of the two cannot be checked); "failed" or "later" (Anthropic could not be asked now; claude_token_account).
    Only "same" lets a sandbox's login replace the source's.

    The source's account is the oauthAccount of its own .claude.json (claude_account_file), else Anthropic's answer
    for the source's access token while that has not expired. The sandbox's is always Anthropic's answer for the
    sandbox's access token: the sandbox's files are the agent's to write. STATE caches the answers (a run's state,
    or {} for one check)."""
    mine = claude_file_account(claude_account_file(host))
    if mine is None:
        known = hashlib.sha256(source["accessToken"].encode()).hexdigest() in state.get("accounts", {})
        if not known and source["expiresAt"] <= time.time() * 1000:
            return "unknown"  # the source's access token has run out: Anthropic cannot be asked with it
        mine = claude_token_account(state, source, final)  # known: e.g. the sandbox's pair written back before
    if mine is False:
        return "unknown"
    if isinstance(mine, str):
        return mine
    theirs = claude_token_account(state, box, final)
    if theirs is False:
        return "unknown"
    if isinstance(theirs, str):
        return theirs
    return "same" if tuple(theirs) == tuple(mine) else "other"


def claude_refusal_note(verdict, where, retry=True):
    """The status line for a sandbox login not written back to WHERE ("the host", "sandbox-ai's login store") after
    the account check VERDICT (claude_same_account); RETRY: during a run, where it is asked again. Never a token, an
    account id or an address."""
    if verdict in ("failed", "later"):
        return (f"could not ask Anthropic which account the sandbox's Claude login belongs to: not written back to "
                f"{where}" + ("; asked again at the next change, a minute later at the earliest" if retry else ""))
    return (f"the sandbox holds a Claude login of another account (or one that could not be checked): not written "
            f"back to {where}; {where} keeps its own login")


def claude_writeback_state(pair):
    """What write-back compares against later: the source's login and the tokens copied in.

    Only the login counts, not the whole file: Claude on the host rewrites the file for other
    reasons too (MCP OAuth tokens), and refusing the write-back then would leave the source
    with a refresh token the sandbox has already used up."""
    host, sandbox = pair
    oauth, host_oauth = claude_oauth(sandbox, follow=False), claude_oauth(host)
    return {"host": oauth_token_digest(host_oauth), "host_login": host_oauth is not None,
            "tokens": None if oauth is None else oauth_fields(oauth, OAUTH_TOKEN_FIELDS)}


def claude_writeback(home, pair, before):
    """At the end of a run: the last claude_login_sync, after the agent has stopped; a status line or None.

    Only a refresh of the login the source handed in counts: the source must have had credentials, must
    still hold what it last shared with the sandbox, the sandbox tokens must differ from that, and Anthropic must
    name the same account for them (asked even if a lookup failed less than a minute ago: the last chance).
    A login the source got meanwhile (the host's own, another sandbox's refresh) always wins."""
    check_home_path(home, pair[1])
    return claude_login_sync(home, pair, before, final=True)


# Seconds between two looks at a running sandbox's Claude login and its source (lstat only, unless one changed).
CLAUDE_SYNC_INTERVAL = 2.0
CLAUDE_LOCK_TIMEOUT = 30


@contextlib.contextmanager
def claude_login_lock(timeout=CLAUDE_LOCK_TIMEOUT):
    """Exclusive lock of every sandbox-ai process on this host around comparing and replacing a Claude login
    (the source's and a sandbox's copy), so that one's compare-and-swap never interleaves with another's.
    The lock file is launcher-private, next to the login-sync record, outside every sandbox. TimeoutError
    after TIMEOUT seconds."""
    path = login_sync_store().with_name("claude-login.lock")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"another sandbox-ai process holds {path}") from None
                time.sleep(0.05)
        yield
    finally:
        os.close(fd)


def open_home_dir(home, relative):
    """A descriptor of the directory that holds RELATIVE in the sandbox HOME, reached without following a link:
    the agent may swap a directory for a link while it runs. ValueError for a link or a non-directory on the
    way, FileNotFoundError for a missing one."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    parts = PurePosixPath(relative).parts
    if not parts or any(part in ("..", "/") for part in parts):
        raise ValueError(f"Path outside the sandbox HOME: {relative}")
    fd = os.open(home, flags)
    try:
        for part in parts[:-1]:
            try:
                following = os.open(part, flags, dir_fd=fd)
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise ValueError(f"Sandbox path is a symlink or no directory, refusing to use it: "
                                     f"{Path(home) / relative}") from None
                raise
            os.close(fd)
            fd = following
        return fd
    except BaseException:
        os.close(fd)
        raise


def read_home_file(home, relative, limit=CONFIG_LIMIT):
    """Contents of the regular file RELATIVE in the sandbox HOME, read once while the agent may be writing the
    HOME: no link followed on the way or at the end, no FIFO or device, at most LIMIT bytes. FileNotFoundError
    if it is not there, ValueError for anything else than a regular file."""
    parent = open_home_dir(home, relative)
    try:
        fd = os.open(PurePosixPath(relative).name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                     dir_fd=parent)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise ValueError(f"{Path(home) / relative} is a symlink; refusing to use it") from None
        raise
    finally:
        os.close(parent)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"{Path(home) / relative} is not a regular file")
        chunks, size = [], 0
        while chunk := os.read(fd, 65536):
            size += len(chunk)
            if size > limit:
                raise ValueError(f"{Path(home) / relative} is larger than {limit} bytes")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def replace_home_file(home, relative, content, mode=0o600):
    """Atomically replace the file RELATIVE in the sandbox HOME with CONTENT (MODE, 0600 unless said) while the agent
    may be writing the HOME: written next to it and renamed over it through a directory descriptor, never through a
    link (a link in its place is replaced, not followed)."""
    parent = open_home_dir(home, relative)
    name = PurePosixPath(relative).name
    temporary = f".{name}.sandbox-ai-{os.getpid()}-{os.urandom(4).hex()}"  # (not uuid: its import is 7 ms of a start)
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600,
                     dir_fd=parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                os.fchmod(stream.fileno(), mode & 0o777)
                stream.write(content)
            os.replace(temporary, name, src_dir_fd=parent, dst_dir_fd=parent)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary, dir_fd=parent)
            raise
    finally:
        os.close(parent)


# A login given to the running sandbox (sandbox-ai login give RUN): written into its run's directory by the give,
# before the login reaches its HOME, so that its refreshes from then on go to the login given, not to the source its
# start had - before, the live sync took the given login for a refresh of the start's own and wrote it back there
# (the host's own Claude login, the unnamed login for a session given a named one: two sources sharing one rotating
# refresh token, logging each other out; for Qwen, whose write-back compares no account, another account's).
# {"version": 1, "given": {agent: {"at", "path" (the central login file given) or None (another session's), "store"
# (that file's digest when given), "sandbox" (the digest of what was put into the HOME)}}} - digests, never a token.
LOGIN_GIVEN = "login-given.json"


def login_given(directory, agent):
    """What `login give` recorded in the run's DIRECTORY for AGENT (LOGIN_GIVEN), or None."""
    if not directory:
        return None
    try:
        data = json.loads(read_config_bytes(Path(directory) / LOGIN_GIVEN, 1 << 16))
    except (OSError, ValueError, RecursionError):
        return None
    entry = (data.get("given") or {}).get(agent) if isinstance(data, dict) and isinstance(data.get("given"), dict) \
        else None
    return entry if isinstance(entry, dict) and isinstance(entry.get("at"), (int, float)) else None


def given_source(path):
    """PATH (a login given, LOGIN_GIVEN's "path") when it is a login file of sandbox-ai's login store, else None."""
    if not isinstance(path, str) or not os.path.isabs(path):
        return None
    return Path(path) if auth_store() in Path(path).parents else None


def adopt_given_claude(home, pair, state):
    """claude_login_sync's first step: a login given to the sandbox since the last look (LOGIN_GIVEN in STATE's
    "given_dir" folder) becomes its source - a central login of the store: its refreshes go there from now on;
    another session's: none goes anywhere (that session keeps its own). The pair to sync, or None: nothing to sync."""
    given = login_given(state.get("given_dir"), "claude")
    if given is not None and given["at"] != state.get("given_at"):
        state["given_at"] = given["at"]
        source = given_source(given.get("path"))
        if source is None:
            state["pair"] = None
            state["given_away"] = True
        elif source != Path((state.get("pair") or pair)[0]):
            state["pair"], state["given_away"] = (source, pair[1]), False
            oauth = claude_oauth(source)
            state["host"], state["host_login"] = oauth_token_digest(oauth), oauth is not None
            with contextlib.suppress(FileNotFoundError, ValueError):
                box = claude_oauth_from(read_home_file(home, str(Path(pair[1]).relative_to(home))))
                state["tokens"] = oauth_fields(box, OAUTH_TOKEN_FIELDS) if box is not None else None
    if state.get("given_away"):
        return None
    return state.get("pair") or pair


def claude_login_sync(home, pair, state, final=False):
    """Compare a sandbox's Claude login with its source (host or login store) once, under claude_login_lock;
    a status line or None. STATE (claude_writeback_state) holds what the two last shared and follows each sync.

    Refresh tokens rotate, so whichever side refreshed last holds the only valid pair, and it must reach the
    other side before that one refreshes with the used-up token:
    - the sandbox refreshed and the source still holds what they shared: the new tokens go to the source now
      (only a plausible pair newer than the source's, only of the source's account as Anthropic names it
      (claude_same_account); never a login into a source that had none);
    - the source holds another login than the sandbox (another sandbox's refresh, the host's own Claude, a new
      `sandbox-ai login`) and the sandbox did not refresh since: that login goes into the sandbox, where Claude
      reads its file again before refreshing and takes the newer pair instead of sending the used one;
    - both changed: the source wins.
    A sandbox login of another account (a /login in the sandbox, tokens the agent planted), or one whose account
    cannot be checked, stays in the sandbox and the source keeps its own. Anthropic is asked outside the lock, then
    both sides are compared once more under it; when it cannot be asked, nothing is written back and it is asked
    again a minute later at the earliest (at once when FINAL, the end of a run).
    The sandbox side is read and replaced without following links; tokens never appear in a status line."""
    pair = adopt_given_claude(home, pair, state)
    if pair is None:
        return None  # (another session's login was given to it: its refreshes stay in it)
    host, sandbox = pair
    if state.get("host") is None or not state.get("host_login"):
        return None  # Never create a login in the source, not even in an existing file.
    relative = str(Path(sandbox).relative_to(home))
    store = auth_store() in Path(host).parents
    where = "sandbox-ai's login store" if store else "the host"
    checked = None  # ((source digest, sandbox digest), verdict) of the account check made outside the lock
    for _ in range(2):
        with claude_login_lock():
            try:
                data = read_home_file(home, relative)
            except (FileNotFoundError, ValueError):
                data = None  # none, or nothing a login can be read from without following a link: none to sync
            box, source = (claude_oauth_from(data) if data is not None else None), claude_oauth(host)
            if source is None:
                return None  # logged out, or being rewritten: nothing to give or take now
            tokens = oauth_fields(box, OAUTH_TOKEN_FIELDS) if box is not None else None
            changed = box is not None and tokens != state["tokens"]
            if not (changed and oauth_token_digest(source) == state["host"]):
                if box is None or oauth_token_digest(box) in (oauth_token_digest(source), state.get("refused")):
                    return None
                replace_home_file(home, relative, merge_claude_login(data, source))
                state["host"], state["tokens"] = oauth_token_digest(source), oauth_fields(source, OAUTH_TOKEN_FIELDS)
                remember_sync("claude", home, state["host"])
                if changed:
                    return f"the Claude login {'in' if store else 'on'} {where} changed during the run; kept that one"
                return f"took over the newer Claude login from {where} (refreshed elsewhere)"
            # The agent chooses the sandbox's expiresAt: only a plausible pair newer than the source's goes back.
            if not source["expiresAt"] < box["expiresAt"] <= (time.time() + OAUTH_MAX_LIFETIME) * 1000:
                state["tokens"], state["refused"] = tokens, oauth_token_digest(box)
                return None
            key = oauth_token_digest(source), oauth_token_digest(box)
            if checked is not None:
                if checked[0] != key:
                    return None  # changed again while Anthropic was asked: checked at the next look
                if checked[1] in ("failed", "later"):
                    return claude_refusal_note(checked[1], where) if checked[1] == "failed" else None
                if checked[1] != "same":
                    state["tokens"], state["refused"] = tokens, oauth_token_digest(box)
                    return claude_refusal_note(checked[1], where)
                if Path(host).is_symlink():
                    raise ValueError(f"Credential target is a symlink: {host}")
                write_private_file(host, merge_claude_login(Path(host).read_bytes(), box))
                state["host"], state["tokens"] = oauth_token_digest(claude_oauth(host)), tokens
                remember_sync("claude", home, state["host"])
                return f"refreshed Claude credentials written back to {where}"
        # A write-back to check: whose login the sandbox holds is asked outside the lock (up to two requests of
        # at most CLAUDE_PROFILE_TIMEOUT seconds each), so that no other run waits for Anthropic.
        checked = key, claude_same_account(state, host, source, box, final)
    return None


def watch_claude_login(home, pair, state, stop, interval=None):
    """For the whole run, until STOP is set: whenever the sandbox's Claude login or its source changed (an
    lstat every INTERVAL seconds, by default CLAUDE_SYNC_INTERVAL), sync them (claude_login_sync), so that a
    refresh on either side reaches the other at once and not only when the run ends. Status lines are collected
    in STATE["notes"] and printed after the run, since the agent's terminal is busy meanwhile. A write-back whose
    account check could not ask Anthropic (claude_login_sync) is tried again once its retry is due, also when
    nothing changed meanwhile. Never raises."""
    interval = CLAUDE_SYNC_INTERVAL if interval is None else interval
    def signature():
        def one(path, follow):
            try:
                info = os.stat(path, follow_symlinks=follow)
            except OSError:
                return None
            return info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
        now = state.get("pair") or pair  # (a login given while it runs is its source from then on)
        return one(now[0], True), one(now[1], False), one(Path(now[1]).parent, False), \
            one(Path(state.get("given_dir") or "/nonexistent") / LOGIN_GIVEN, False)

    seen = None
    notes = state.setdefault("notes", [])
    while not stop.wait(interval):
        current = signature()
        retry = state.get("account_retry")
        if current == seen and (retry is None or time.monotonic() < retry):
            continue
        if current == seen:
            state["account_retry"] = None  # a lookup that failed a minute ago is due again, once
        # What was seen before the sync: a change that lands while it runs (the agent writing a refreshed token
        # just then) is seen at the next look, not hidden in a signature taken afterwards. The sync's own writes
        # cost one more look, which finds nothing to do.
        seen = current
        try:
            message = claude_login_sync(home, pair, state)
        except Exception as exc:  # noqa: BLE001 - the run goes on; said after it
            message = f"could not sync the Claude login during the run: {exc}"
        if message:
            notes.append(message)


def claude_sync_notes(state):
    """The status lines watch_claude_login collected during a run, each once, with how often it happened."""
    notes = (state or {}).get("notes") or []
    return [note + (f" ({notes.count(note)} times during the run)" if notes.count(note) > 1 else " (during the run)")
            for note in dict.fromkeys(notes)]


def login_sync_store():
    """Launcher-private record per persistent HOME and agent: a digest of the login it last shared
    with its source (host or login store). Digests only, never tokens."""
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return state / "sandbox-ai" / "login-sync.json"


def load_login_sync():
    try:
        record = json.loads(login_sync_store().read_text())
        return record if isinstance(record, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def sync_key(agent, home):
    return f"{agent}:{Path(home).resolve()}"


def remember_sync(agent, home, digest):
    """Record that HOME and its source share the login with DIGEST (None forgets it); entries of
    removed HOMEs are dropped. Under a lock of its own (two runs starting or ending at once must not drop each
    other's entry; not claude_login_lock, which some callers hold already)."""
    store = login_sync_store()
    try:
        store.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = os.open(store.with_name("login-sync.lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except OSError:
        return  # only a recovery aid
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        remember_sync_locked(agent, home, digest, store)
    finally:
        os.close(lock)


def remember_sync_locked(agent, home, digest, store):
    known = load_login_sync()
    record = {key: value for key, value in known.items() if Path(key.partition(":")[2]).is_dir()}
    if digest is None:
        if sync_key(agent, home) not in record and record == known:
            return  # nothing to forget: do not create or rewrite the file
        record.pop(sync_key(agent, home), None)
    else:
        record[sync_key(agent, home)] = digest
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".login-sync-", dir=store.parent)
        with os.fdopen(fd, "w") as stream:
            json.dump(record, stream)
        os.replace(temporary, store)
    except OSError:
        if temporary is not None:  # only a recovery aid, but no leftovers
            with contextlib.suppress(OSError):
                os.unlink(temporary)


def claude_recover_writeback(home, pair):
    """A persistent HOME whose previous run refreshed the login but never wrote it back (the launcher
    was killed): the source still holds exactly the tokens it last shared, so the HOME's newer pair
    is the only valid one. Write it back before the source would overwrite it."""
    source, sandbox = pair
    shared = load_login_sync().get(sync_key("claude", home))
    current, copied = claude_oauth(source), claude_oauth(sandbox, follow=False)
    if not shared or current is None or copied is None or oauth_token_digest(current) != shared:
        return False
    if oauth_token_digest(copied) == shared:
        return False
    if not 0 < copied["expiresAt"] / 1000 <= time.time() + OAUTH_MAX_LIFETIME or current["expiresAt"] >= copied["expiresAt"]:
        return False  # what sync_claude_credentials refuses anyway: not worth asking Anthropic about
    accounts = {}
    verdict = claude_same_account(accounts, source, current, copied, final=True)
    if verdict != "same":
        where = "sandbox-ai's login store" if auth_store() in Path(source).parents else "the host"
        print(f"agent-sandbox: {claude_refusal_note(verdict, where, retry=False)} (the login an earlier run of this "
              "HOME left)",
              file=sys.stderr)
        return False
    return sync_claude_credentials(sandbox, source, sandbox="source", accounts=accounts)


def store_writeback_state(a, home, agent=None):
    """Codex and OpenCode logins from the login store: what to compare at the end, to keep a refresh. AGENT: an
    agent --with (its login is copied the automatic way), by default the lead."""
    agent = agent or a.agent
    automatic = auth_mode(a) in ("auto", "copy") if agent == a.agent else companion_auth(a, agent) == "auto"
    if agent == "claude" or a.probe or not automatic or not store_login(agent):
        return None
    source = auth_store(agent) / AUTH_TARGETS[agent]
    before = {"source": source, "store": credential_digest(source), "sandbox": sandbox_digest(home, AUTH_TARGETS[agent]),
              "agent": agent}
    # Only a login that came from the store goes back to it, never one a persistent HOME had of its own.
    return before if before["store"] is not None and before["store"] == before["sandbox"] else None


def sandbox_digest(home, relative):
    try:
        return hashlib.sha256(read_config_bytes(check_home_path(home, home / relative))).hexdigest()
    except (OSError, ValueError):
        return None


def store_writeback(home, a, before):
    """Write tokens the agent refreshed in the sandbox back to the login store; a status line or None.
    Only the refreshed tokens of the stored account are taken over (merge_refreshed). The store feeds
    only sandboxes, never the host's own login."""
    agent = before.get("agent") or a.agent
    given = login_given(getattr(a, "control_dir", None), agent)
    if given is not None:  # (login give while it ran: that login's store, or none - never the start's own source)
        path = given_source(given.get("path"))
        if path is None:
            return (f"another session's {agent} login was given to it during the run (sandbox-ai login give): what it "
                    "refreshed stays in its HOME")
        if path != Path(before["source"]):
            before = {**before, "source": path, "store": given.get("store"), "sandbox": given.get("sandbox")}
    relative, source = AUTH_TARGETS[agent], before["source"]
    if credential_digest(source) != before["store"]:
        return "the stored login changed during the run; kept the stored one"
    path = check_home_path(home, home / relative)
    stored = stored_document(agent, source)
    try:
        data = read_config_bytes(path)
        sandbox = json.loads(data)
    except (OSError, ValueError, RecursionError):
        return None
    if stored is None or hashlib.sha256(data).hexdigest() == before["sandbox"]:
        return None
    problems = []
    merged = merge_refreshed(agent, stored, sandbox, problems.append)
    if merged is None:
        return f"the stored {agent} login was kept: {problems[0]}" if problems else None
    content = json.dumps(merged, indent=2).encode()
    write_private_file(source, content)
    given = sandbox_with_tokens(agent, merged, sandbox)
    if given is not None:  # the host redeemed the agent's refresh token: its own login needs the fresh tokens
        try:
            replace_home_file(home, relative, given)
        except (OSError, ValueError) as exc:
            print(f"agent-sandbox: the fresh {agent} tokens could not be put into the sandbox's HOME ({exc}); "
                  "the login store has them", file=sys.stderr)
    if a.state_dir:
        # A persistent HOME keeps exactly what the store holds, so it can follow later refreshes.
        replace_private(content, home, relative)
        remember_sync(agent, home, hashlib.sha256(content).hexdigest())
    return f"refreshed {agent} login written back to sandbox-ai's login store"


def given_store_states(a, stored):
    """store_writeback states of the agents of the run A (no Claude: its watch does that) whose start had no login of
    the store to write back - STORED holds none of them: its own file, a HOME with a login of its own - but got one of
    the store while it ran (login give: LOGIN_GIVEN): its refreshes go to that login's store at the end (final review
    0.2.91: before, the refresh token the sandbox rotated never went back, and the store's copy was used up)."""
    have = {state.get("agent") or a.agent for state in stored}
    found = []
    for agent in team(a):
        if agent == "claude" or agent in have or getattr(a, "probe", False):
            continue
        given = login_given(getattr(a, "control_dir", None), agent)
        path = given_source(given.get("path")) if given is not None else None
        if path is not None:
            found.append({"agent": agent, "source": path, "store": given.get("store"),
                          "sandbox": given.get("sandbox")})
    return found


def given_claude_watch(a, home):
    """(pair, state) of a run A whose Claude login comes from no source of sandbox-ai's (--auth-file, --auth-from-session,
    a --copy of it, --no-auth) - nothing to sync until a login of the store is given while it runs (login give); then
    that login is its source (adopt_given_claude) and its refreshes reach the store and back (final review 0.2.91:
    before, no watch ran for such a start). None: no Claude in it, or a probe."""
    if "claude" not in team(a) or getattr(a, "probe", False):
        return None
    return (Path(os.devnull), Path(home) / AUTH_TARGETS["claude"]), {"host": None, "host_login": False, "tokens": None}


def sync_store_login(a, home, agent=None):
    """A persistent HOME with a Codex or OpenCode login copied from the store, unchanged since: take over
    the store's newer tokens (another sandbox refreshed them, which used up the HOME's). AGENT: an agent --with,
    by default the lead."""
    agent = agent or a.agent
    automatic = auth_mode(a) in ("auto", "copy") if agent == a.agent else companion_auth(a, agent) == "auto"
    if agent == "claude" or a.probe or not automatic or not store_login(agent):
        if agent != "claude":
            remember_sync(agent, home, None)
        return
    relative = AUTH_TARGETS[agent]
    store = auth_store(agent) / relative
    last, current, stored = (load_login_sync().get(sync_key(agent, home)), sandbox_digest(home, relative),
                             credential_digest(store))
    if last and current == last and stored != last:
        replace_private(read_config_bytes(store), home, relative)
        print("agent-sandbox: took over the newer stored login (refreshed by another sandbox)", file=sys.stderr)
        current = sandbox_digest(home, relative)
    remember_sync(agent, home, stored if current == stored else None)


def write_private_file(path, content):
    """Atomically replace PATH (a launcher-owned file) with CONTENT, mode 0600."""
    path = Path(path)
    if path.is_symlink():
        raise ValueError(f"{path} is a symlink; refusing to write through it")
    fd, temporary = tempfile.mkstemp(prefix=".auth-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(content)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def login_state(agent):
    """(where, problem) of the login sandboxes of AGENT get: where is "store" or "host",
    problem None, "missing" or "expired" (Claude's refresh token has run out)."""
    where = "store" if store_login(agent) or chosen_login(agent) else "host"
    source = auth_sources(agent)[0][0]
    if agent != "claude":
        return where, None if source.is_file() else "missing"
    oauth = claude_oauth(source, follow=where == "host")
    if oauth is None:
        return where, "missing"
    refresh = oauth.get("refreshTokenExpiresAt")
    if refresh is not None and refresh / 1000 <= time.time():
        return where, "expired"
    return where, None


RUNTIME_KEY_VARIABLE = RUNTIME.LazyRegex(r"API_KEY|AUTH_TOKEN|OAUTH_TOKEN|ACCESS_TOKEN")  # a variable that holds a login


def login_problem(a):
    """(where, problem) of the login the start A would get: problem "missing" or "expired", None when it has one or
    needs none here (another way to sign in was chosen, a probe, a HOME that keeps its own, an agent without a login
    command); where: "store" or "host"."""
    if (auth_mode(a) not in ("auto", "copy") or a.probe or a.local_config or a.tmux_socket_dir
            or a.mcp_socket_dir or a.agent in LOGIN_COMMANDLESS):
        return None, None
    home = (Path(a.state_dir).expanduser() if a.state_dir else
            load_sessions_module().session_dir(a.session) / "home" if a.session is not None else None)
    if home and (home / AUTH_TARGETS[a.agent]).exists():
        return None, None  # a persistent HOME keeps its own login
    if a.agent == "pi" and (getattr(a, "llm", None) or getattr(a, "api_key", None)):
        return None, None  # Pi's model comes with --llm or --api-key: its login (/login's providers) is not needed
    return login_state(a.agent)


def login_fix(a):
    """The fix (fixes.py) for the login the start A would get and the host does not have (or that expired): logged
    in now inside a sandbox, in this terminal, kept for every later sandbox of that agent. Not needed - the start
    goes on without it and the agent asks for it itself - so it is offered with what else the start lacks, never a
    reason to stop. None when there is a login, or the agent runs without a terminal of its own."""
    if getattr(a, "llm", None) or getattr(a, "api_key", None) or getattr(a, "offline", False) or \
            any(RUNTIME_KEY_VARIABLE.search(str(name).partition("=")[0]) for name in [*a.env, *a.secret_env]):
        return None  # (its model comes another way - a server of yours, a key: no login is offered)
    where, problem = login_problem(a)
    if problem is None or not interactive_args(a.agent, a.agent_args):
        return None
    return FIXES.fix("login", a.agent, login_lacking(a.agent, where, problem),
                     "log in now inside a sandbox, in this terminal (kept for all its sandboxes)",
                     [[*login_words(a.agent), "--backend", a.backend]], terminal=True, needed=False)


def login_lacking(agent, where, problem):
    """What a start lacks of AGENT's login (login_state's WHERE, PROBLEM): said the same way everywhere; a named
    login (use_login) by its name."""
    name = chosen_login(agent)
    if name:
        return f"no {agent} login named {name} is kept" if problem == "missing" else \
            f"the {agent} login named {name} expired"
    place = "sandbox-ai's login store" if where == "store" else "the host"
    return f"{place} has {'no' if problem == 'missing' else 'an expired'} {agent} login"


def login_words(agent):
    """`sandbox-ai login AGENT` as words, with --name NAME for the named login this process uses (use_login)."""
    name = chosen_login(agent)
    return ["sandbox-ai", "login", agent, *(["--name", name] if name else [])]


def added_login_problems(a):
    """[(agent, way, where, problem)] of the agents the start A adds - WAY "--with" (in its sandbox: the host's login
    copied in, companion_logins) or "--helper" (a sandbox of its own, its own login) - whose login the host lacks or
    that expired (login_state), as the lead's is said (login_problem): not where their model comes another way (the
    run's --llm server, a key, --offline, --no-auth), for an agent without a login command, or one the kept HOME
    holds. The lead's own kind is the lead's (login_fix)."""
    if a.probe or a.local_config or a.tmux_socket_dir or a.mcp_socket_dir or getattr(a, "offline", False) or \
            getattr(a, "api_key", None) or a.no_auth or \
            any(RUNTIME_KEY_VARIABLE.search(str(name).partition("=")[0]) for name in [*a.env, *a.secret_env]):
        return []
    home = (Path(a.state_dir).expanduser() if a.state_dir else
            load_sessions_module().session_dir(a.session) / "home" if a.session is not None else None)
    chosen = getattr(a, "other_agents_llm", None) or {}
    found, seen = [], {a.agent}
    for agent, way in [*[(agent, "--with") for agent in companions(a)],
                       *[(agent, "--helper") for agent in dict.fromkeys(getattr(a, "helper", None) or [])]]:
        if agent in seen or agent in NO_LOGIN_AGENTS or agent in LOGIN_COMMANDLESS or agent not in AUTH_TARGETS:
            continue
        if way == "--with" and (companion_auth(a, agent) != "auto" or (home and (home / AUTH_TARGETS[agent]).exists())):
            continue
        if getattr(a, "llm", None) and (chosen.get(agent) or {}).get("on") != "provider":
            continue  # (on the run's LLM server: no login)
        where, problem = login_state(agent)
        if problem is not None:
            seen.add(agent)
            found.append((agent, way, where, problem))
    return found


def added_login_fixes(a):
    """The fixes (fixes.py) of added_login_problems: each agent logged in now inside a sandbox, in this terminal, kept
    for every later sandbox of it - offered as the lead's login is (login_fix: not needed)."""
    found = []
    for agent, way, where, problem in added_login_problems(a):
        place = "sandbox-ai's login store" if where == "store" else "the host"
        found.append(FIXES.fix("login", agent, f"{place} has {'no' if problem == 'missing' else 'an expired'} {agent} "
                               f"login ({way} {agent})", "log in now inside a sandbox, in this terminal (kept for all "
                               "its sandboxes)", [["sandbox-ai", "login", agent, "--backend", a.backend]],
                               terminal=True, needed=False))
    return found


def check_login(a):
    """Before the start: say when the login sandboxes would get is missing or expired, and in a terminal
    offer to log in now inside a sandbox (sandbox-ai login), stored for all later sandboxes. The agents it adds
    (--with, --helper) are said too (added_login_problems)."""
    if a.dry_run:
        return
    with contextlib.suppress(Exception):
        for agent, way, where, problem in added_login_problems(a):
            place = "sandbox-ai's login store" if where == "store" else "the host"
            print(f"agent-sandbox: {place} has {'no' if problem == 'missing' else 'an expired'} {agent} login "
                  f"({way} {agent}); log in with `sandbox-ai login {agent}` (kept for all sandboxes) or on the host",
                  file=sys.stderr)
    where, problem = login_problem(a)
    if problem is None:
        return
    message = login_lacking(a.agent, where, problem)
    if (problem == "expired" and sys.stdin.isatty() and sys.stdout.isatty()
            and interactive_args(a.agent, a.agent_args)):
        try:
            answer = input(f"agent-sandbox: {message}. Log in now inside a sandbox and keep that login for all "
                           f"{a.agent} sandboxes? [Y/n] ").strip().lower()
        except EOFError:
            answer = "n"
            print(file=sys.stderr)
        except KeyboardInterrupt:
            print(file=sys.stderr)
            raise SystemExit(130) from None
        if answer in ("", "y", "yes", "j", "ja"):
            login_options = ["--backend", a.backend, *(["--podman-url", a.podman_url] if a.podman_url else [])]
            # (a login that failed is offered again right here; declined, the start goes on and the agent asks for
            # its login itself - it was never a reason to stop: dead-end round R11)
            for tried in range(3):
                if load_login_module().login(a.agent, login_options) == 0:
                    return
                if tried == 2 or not FIXES.step_asked("the login failed: try it again", login_words(a.agent)):
                    break
            print(f"agent-sandbox: not logged in: {a.agent} asks for its login itself", file=sys.stderr)
            return
    if a.agent == "claude" and where == "host" and problem == "missing" and claude_keychain_login():
        # Claude Code on a Mac keeps its login in the Keychain, not in ~/.claude/.credentials.json: nothing a
        # sandbox could be given (and reading it would ask the human for the Keychain's password every start).
        print("agent-sandbox: Claude Code keeps this Mac's login in the macOS Keychain, which sandboxes cannot use; "
              "log in once with `sandbox-ai login claude` (kept for all sandboxes)", file=sys.stderr)
        return
    if chosen_login(a.agent):
        print(f"agent-sandbox: {message}; log in with `{' '.join(login_words(a.agent))}`", file=sys.stderr)
        return
    print(f"agent-sandbox: {message}; log in with `sandbox-ai login {a.agent}` (kept for all sandboxes) "
          "or on the host", file=sys.stderr)


# The Keychain item in which Claude Code keeps its login on macOS.
CLAUDE_KEYCHAIN_SERVICE = "Claude Code-credentials"


def claude_keychain_login(runner=None):
    """macOS: the Keychain holds a Claude Code login (asked for its attributes only, never its value: that would
    show the Keychain's question to the human)."""
    if sys.platform != "darwin":
        return False
    try:
        return (runner or subprocess.run)(["/usr/bin/security", "find-generic-password", "-s", CLAUDE_KEYCHAIN_SERVICE],
                                          stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
                                          check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def load_login_module():
    spec = importlib.util.spec_from_file_location("sandbox_login", HERE / "login.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_kits_module():
    def load():
        spec = importlib.util.spec_from_file_location("sandbox_kits", HERE / "kits.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return once_per_run("kits", load)


PRIVACY_DIR = "/sandbox/session/privacy"
PRIVACY_HOOKS = f"{PRIVACY_DIR}/hooks"


_privacy_module = None


def load_privacy_module():
    """privacy.py, loaded once (it keeps no state of its own): a start asked for it ten times - its rules' folder, its
    context, the proxy's push check, the hooks - each a load of 3 ms."""
    global _privacy_module
    if _privacy_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_privacy", HERE / "privacy.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _privacy_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _privacy_module = loaded
    return _privacy_module


def privacy_hooks_apply(a):
    """The agent's pre-commit and pre-push hooks run the privacy check (not in probes or MCP servers)."""
    return a.privacy_check != "off" and kits_apply(a)


def privacy_rules_dir(a):
    """--privacy-rules, else your defaults' privacy_rules (a folder that is not there stops the start: the rules
    you chose are never left out unsaid), else the built-in default folder if it exists, else None."""
    return privacy_rules_choice(a)[0]


def privacy_rules_choice(a):
    """(folder or None, where it comes from: "--privacy-rules", "defaults privacy_rules", "the built-in default
    folder", "none") of the run A's own privacy rules."""
    if a.privacy_rules:
        return Path(os.path.normpath(Path(a.privacy_rules).expanduser().absolute())), "--privacy-rules"
    configured = getattr(a, "privacy_rules_default", None)
    if isinstance(configured, str) and configured.strip():
        return Path(os.path.normpath(Path(configured).expanduser())), "defaults privacy_rules"
    default = load_privacy_module().default_rules_dir()
    return (default, "the built-in default folder") if default.is_dir() else (None, "none")


def privacy_context(a):
    """What the privacy check derives rules from: the host's values plus the private addresses, Git servers,
    account names and tokens this run is given. The host's values are asked once per start (git config: a process
    each time; the proxy's files and the hooks' rules both ask)."""
    host = getattr(a, "privacy_host_context", None)
    if host is None:
        host = a.privacy_host_context = load_privacy_module().host_context()
    context = copy.deepcopy(host)
    context["addresses"] = [address for address, _ in tcp_targets(a)]
    context["servers"], context["tokens"] = [], []
    for credential, token in git_tokens(a) + registry_git_tokens(a)[0]:
        context["servers"].append({key: credential.get(key) for key in ("host", "port", "user")})
        context["tokens"].append(token)
    return context


def workspace_mode(a, index):
    """ro or rw for the workspace at INDEX of workspace_targets(a): --workspace-ro makes every one read-only, the
    security mode high (modes.py) all but the first, --workspace-read-only DIR that one (a remote folder by its source,
    also once its mount point took its place: a.remote_given)."""
    if a.workspace_ro or (index and getattr(a, "mode_other_workspaces_ro", False)):
        return "ro"
    named = getattr(a, "workspace_read_only", None) or []
    if not named:
        return "rw"
    given = getattr(a, "remote_given", None) or {}

    def key(value):
        value = given.get(value, value)
        if isinstance(value, str) and value[:16].lower().startswith(("sshfs://", "nfs://", "smb://")):
            return load_remotefs_module().parse(value)["source"]
        return os.path.realpath(os.path.expanduser(value))
    return "ro" if key(a.workspaces[index]) in {key(value) for value in named} else "rw"


def privacy_workspaces(a):
    """[(host path, project name)] of the workspaces the privacy check looks at: the writable ones."""
    paths = [Path(src).expanduser().resolve() for index, (src, _) in enumerate(workspace_targets(a))
             if workspace_mode(a, index) == "rw"]
    return [(path, path.name) for path in paths]


def prepare_privacy(a, session):
    """Rules of the privacy check, read before the run so that a broken rule file stops the start, and the
    agent's hooks in the session directory. Returns the function the check after the run needs, or None."""
    if a.privacy_check == "off" or not kits_apply(a):
        return None
    privacy = load_privacy_module()
    context = privacy_context(a)
    derived = privacy.derived_rules(context)
    rules_dir = privacy_rules_dir(a)
    rules = {}
    try:
        for _, project in privacy_workspaces(a):
            rules[project] = privacy.builtin_rules().add(derived).add(privacy.user_rules(rules_dir, project))
    except privacy.RulesUnavailable as exc:
        raise ValueError(f"--privacy-rules: {exc}") from None
    own_hosts = privacy.private_hosts(context)
    # The agent's hooks get the built-in rules and the derived ones of what the agent is given anyway (your Git servers
    # and accounts, private addresses) - no tokens (one more copy), and not what only the host knows of itself (home
    # paths, git e-mail, machine name: the file would tell the agent your layout and what to dodge; the proxy's push
    # check has them). Your own rule files never enter the sandbox.
    hook_rules = privacy.derived_rules(dict(context, tokens=[], homes=[], email="", hostname=""))
    privacy.write_hooks(session / "privacy", f"{PRIVACY_DIR}/privacy.py", hook_rules, own_hosts)
    def rules_for(project):
        if project not in rules:
            rules[project] = privacy.builtin_rules().add(derived).add(privacy.user_rules(rules_dir, project))
        return rules[project]

    def check():
        workspaces = privacy_workspaces(a)
        for path in added_workspaces_of_run(a):
            if path not in [p for p, _ in workspaces]:
                workspaces.append((path, path.name))
        try:
            privacy.check_after_run(workspaces, rules_for, own_hosts, a.privacy_check,
                                    lambda line: print(f"agent-sandbox: privacy: {printable(line)}", file=sys.stderr))
        except privacy.RulesUnavailable as exc:
            print(f"agent-sandbox: privacy: not checked: {printable(exc)}", file=sys.stderr)
    return check


def added_workspaces_of_run(a):
    """The writable host directories `sandbox-ai workspace add` gave this run (also those removed again: what was
    committed there during the run is checked after it)."""
    try:
        data = json.loads((runs_dir() / a.run_id / "workspaces.json").read_text())
    except (OSError, ValueError, AttributeError, TypeError, RecursionError):
        return []
    entries = data.get("workspaces") if isinstance(data, dict) else None
    found = []
    for entry in entries if isinstance(entries, list) else []:
        if isinstance(entry, dict) and entry.get("mode") == "rw" and isinstance(entry.get("host"), str) \
                and entry["host"].startswith("/") and entry.get("kind", "dir") == "dir":  # a file: no project
            path = Path(entry["host"])
            if path not in found:
                found.append(path)
    return found


CGROUP_CONTROLLERS = {"memory": "memory", "cpus": "cpu", "pids": "pids", "swap": "memory"}
# Telemetry and error reporting the agents try on their own: looked up often, never worth a question.
ASK_QUIET = ("statsig.com", "statsig.anthropic.com", "featuregates.org", "sentry.io", "datadoghq.com", "segment.io",
             "segment.com", "mixpanel.com", "amplitude.com", "posthog.com", "featureassets.org",
             "prodregistryv2.org", "honeycomb.io")


def resource_limits(a):
    """{memory, cpus, pids} to enforce: the defaults (8 GiB, half the CPUs, 4096 processes) unless an option
    changes or switches them off (none)."""
    limits = {}
    memory = str(a.memory).strip().lower()
    if memory != "none":
        if not re.fullmatch(r"[1-9][0-9]{0,6}[kmg]?", memory):
            raise ValueError(f"--memory expects a size such as 4g or 512m, or none: {a.memory!r}")
        if size_bytes(memory) < MEMORY_FLOOR:  # (below it the sandbox's supervisor was killed before the agent ran)
            raise ValueError(f"--memory is at least 128m (the sandbox's own supervisor - its firewall and connection "
                             f"proxy - needs some 100m; an agent some 512m): {a.memory!r}")
        limits["memory"] = memory
    cpus = str(a.cpus).strip().lower() if a.cpus is not None else str(max(1, engine_cpus(a) // 2))
    if cpus != "none":
        try:
            value = float(cpus)
        except ValueError:
            value = 0
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", cpus) or not 0 < value <= engine_cpus(a):
            message = f"--cpus expects a number from 0.01 to {engine_cpus(a)} (the engine's CPUs), or none"
            short = machine_room(cpus=value) if re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", cpus) and value > 0 and \
                not getattr(a, "podman_url", None) else None
            if short is not None:
                # macOS: more than podman machine's VM has - its enlargement offered (asked first: it stops every
                # sandbox there), or the start with as many as it has (a choice of yours: never by --fix).
                raise FIXES.Missing(f"{message}: {short['missing']}", [
                    short, FIXES.fix("option", "cpus", short["missing"], f"start with the {engine_cpus(a)} CPUs it has",
                                     options={"add": ["--cpus", str(engine_cpus(a))], "remove": ["--cpus"]},
                                     choice="machine-size")])
            raise ValueError(message)
        limits["cpus"] = cpus
    pids = str(a.pids).strip().lower()
    if pids != "none":
        if not re.fullmatch(r"[0-9]{2,7}", pids) or int(pids) < 16:
            raise ValueError(f"--pids expects a number of at least 16, or none: {a.pids!r}")
        limits["pids"] = int(pids)
    swap = getattr(a, "swap", None)
    if swap is not None:
        swap = str(swap).strip().lower()
        if swap not in ("none", "0") and not re.fullmatch(r"[1-9][0-9]{0,6}[kmg]?", swap):
            raise ValueError(f"--swap expects a size such as 2g or 512m, 0 (no swap) or none (no limit): {a.swap!r}")
        limits["swap"] = swap
    return limits


def swap_limit(limits):
    """The swap alone the sandbox of LIMITS (resource_limits) may use - what cgroup v2's memory.swap.max and systemd's
    MemorySwapMax hold: its --swap, else as much as its memory limit (Podman's own default, kept for every backend
    and on macOS); "max" for --swap none; None: nothing to set (no memory limit and no --swap)."""
    swap = limits.get("swap")
    if swap is None:
        return limits.get("memory")
    return "max" if swap == "none" else swap


def podman_memory_swap(limits):
    """Podman's --memory-swap for LIMITS (memory and swap together, in bytes): the memory limit plus swap_limit; "-1"
    for no swap limit; None without a memory limit (Podman takes none then: check_swap refuses a --swap there)."""
    memory = limits.get("memory")
    if not memory:
        return None
    swap = swap_limit(limits)
    return "-1" if swap == "max" else str(size_bytes(memory) + size_bytes(swap))


def check_swap(a):
    """--swap with the Podman backend needs a memory limit: Podman's swap limit is memory and swap together
    (--memory-swap). Bubblewrap's systemd scope takes MemorySwapMax alone."""
    limits = resource_limits(a)
    if limits.get("swap") not in (None, "none") and "memory" not in limits and a.backend == "podman":
        # (the ways on, one question: the default memory limit, or no swap limit of its own - dead-end round R19)
        lacking = f"--swap {limits['swap']} needs a memory limit with Podman"
        raise FIXES.Missing(f"{lacking} (its swap limit counts memory and swap together): give --memory too, or "
                            "--swap none", [
                                without_options_fix(a, {"--memory": None}, lacking, "swap",
                                                    title="start with the default memory limit (without --memory "
                                                          "none)"),
                                without_options_fix(a, {"--swap": None}, lacking, "swap")])


def delegated_controllers(path=None):
    """The cgroup controllers systemd delegates to this user (rootless limits need them), or None if unknown."""
    path = Path(path or f"/sys/fs/cgroup/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service/"
                       "cgroup.controllers")
    try:
        return set(path.read_text().split())
    except OSError:
        return None


def local_engine(a):
    """True where the container engine runs on this host's own kernel: Linux without --podman-url. Its cgroups,
    routes, /dev and systemd are this host's. On macOS Podman runs in a Linux VM (podman machine): as remote as
    --podman-url, so the same checks are left to the VM (TODO.md: macOS support)."""
    return not a.podman_url and sys.platform == "linux"


# podman machine's address of the Mac (gvproxy's host address, which it forwards to the Mac's loopback; what
# host.containers.internal names in the VM). SANDBOX_AI_MACHINE_HOST overrides it for a machine set up otherwise.
MACHINE_HOST = "192.168.127.254"


def on_machine(a):
    """This run's Podman container runs in podman machine's VM on this Mac: Unix sockets do not cross its shared
    folders, so the run's sockets stay in the VM and the host reaches them through `podman exec` (TODO.md: macOS
    support, stage 2)."""
    return sys.platform == "darwin" and a.backend == "podman" and not a.podman_url


def machine_host():
    """The Mac's address as the sandbox's supervisor reaches it in podman machine (MACHINE_HOST)."""
    value = os.environ.get("SANDBOX_AI_MACHINE_HOST") or MACHINE_HOST
    try:
        return str(ipaddress.IPv4Address(value))
    except ValueError:
        raise ValueError(f"SANDBOX_AI_MACHINE_HOST must be an IPv4 address: {value!r}") from None


# Set in podman machine's VM for the processes of an MCP server's bridge (mcp_machine.MACHINE_SIDE_ENV): the runs they
# serve are the Mac's, their sockets in the VM as for the Mac.
MACHINE_SIDE_ENV = "SANDBOX_AI_MACHINE_SIDE"


def machine_record(record):
    """A run (its run.json RECORD) whose sockets are in podman machine's VM: started on this Mac with Podman (asked
    from the Mac, or from the VM by an MCP server's bridge there: MACHINE_SIDE_ENV)."""
    return (sys.platform == "darwin" or os.environ.get(MACHINE_SIDE_ENV) == "1") and isinstance(record, dict) and \
        record.get("backend") == "podman" and not record.get("podman_url")


def run_container(record):
    """The Podman container of the agent of the run RECORD (run.json or session.json): "container", else POD-agent."""
    container = record.get("container") if isinstance(record, dict) else None
    if isinstance(container, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,200}", container):
        return container
    pod = record.get("pod") if isinstance(record, dict) else None
    if isinstance(pod, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,190}", pod):
        return f"{pod}-agent"
    raise ValueError("the run's record names no Podman container to reach it through")


def machine_exec(record, args, interactive=True, tty=False):
    """`podman exec` of runtime.py ARGS in the container of the run RECORD (macOS): how the host reaches the
    supervisor's control socket and the terminal relay in podman machine's VM. Only runtime.py's clients run there,
    never a command the sandbox chose. Your choice of what the sandbox's output may do on your terminal
    (SANDBOX_AI_TERMINAL_FILTER, runtime.TerminalFilter) goes with it: the attach and shell clients filter there."""
    choice = (os.environ.get(RUNTIME.TERMINAL_FILTER_ENV) or "").strip().lower()
    return ["podman", *(["--remote", "--url", record["podman_url"]] if record.get("podman_url") else []), "exec",
            *(["--interactive"] if interactive else []), *(["--tty"] if tty else []), "--user=0:0",
            *(["--env", f"{RUNTIME.TERMINAL_FILTER_ENV}={choice}"] if choice in RUNTIME.TERMINAL_FILTERS else []),
            run_container(record), *RUNTIME.SUPERVISOR_PYTHON, "/sandbox/runtime.py", *args]


_machine = None


def podman_machine(runner=None):
    """`podman machine inspect` of the default machine (macOS), read once: {} when there is none."""
    global _machine
    if _machine is None or runner is not None:
        try:
            out = (runner or subprocess.run)(["podman", "machine", "inspect"], capture_output=True, text=True,
                                              timeout=30, check=False).stdout
            data = json.loads(out)
            found = data[0] if isinstance(data, list) and data and isinstance(data[0], dict) else {}
        except (OSError, ValueError, subprocess.TimeoutExpired, RecursionError):
            found = {}
        if runner is not None:
            return found
        _machine = found
    return _machine


MACHINE_FILE_LIMIT = 1 << 20  # bytes of podman machine's own file read at most


def machine_mounts(machine):
    """The shares of podman machine MACHINE (its `podman machine inspect`): its "Mounts", or - Podman 6, whose inspect
    lists none - those of the machine's own file (ConfigDir/NAME.json). [] when neither tells."""
    mounts = machine.get("Mounts") if isinstance(machine, dict) else None
    if isinstance(mounts, list):
        return mounts
    folder = (machine.get("ConfigDir") or {}).get("Path") if isinstance(machine, dict) and \
        isinstance(machine.get("ConfigDir"), dict) else None
    name = machine.get("Name") if isinstance(machine, dict) else None
    if not isinstance(folder, str) or not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
        return []
    try:
        with open(os.path.join(folder, name + ".json"), "rb") as file:
            data = json.loads(file.read(MACHINE_FILE_LIMIT))
    except (OSError, ValueError, RecursionError):
        return []
    found = data.get("Mounts") if isinstance(data, dict) else None
    return [m for m in found if isinstance(m, dict)] if isinstance(found, list) else []


def machine_paths(a):
    """[(what, host path)] a start mounts from this host into podman machine's VM."""
    paths = [("the workspace", Path(w).expanduser()) for w in a.workspaces if w]
    paths += [("--mount", Path(src)) for src, _, _ in map(parse_mount, a.mount)]
    paths += [("--state-dir", a.state_dir.expanduser())] if a.state_dir else []
    # The folders mounted for the logs and the display's VNC socket (both bind mounts into the VM's container too).
    paths += [(option, Path(value).expanduser()) for option, value in (("--log-dir", a.log_dir),
                                                                       ("--gui-vnc", a.gui_vnc)) if value]
    paths += [("sandbox-ai's files", HERE), ("$TMPDIR (the run's session)", Path(tempfile.gettempdir()))]
    return paths


def check_machine_shares(a, machine=None):
    """macOS: every host path a start mounts must lie in a share of podman machine (by default /Users, /private and
    /var/folders), or the VM mounts an empty directory in its place. Refused with the share to add."""
    if sys.platform != "darwin" or a.backend != "podman" or a.podman_url:
        return
    machine = podman_machine() if machine is None else machine
    shares = [str(m.get("Source", "")).rstrip("/") for m in machine_mounts(machine) if isinstance(m, dict)]
    shares = [s for s in shares if s]
    if not shares:
        return  # no machine to ask (doctor says so); podman itself refuses then
    for what, path in machine_paths(a):
        real = os.path.realpath(path)
        if not any(real == share or real.startswith(share + "/") for share in shares):
            raise ValueError(f"{what} {real} is not shared with podman machine (shares: {', '.join(shares)}); "
                             f"keep it under one of them, or add one: podman machine stop; podman machine set -v "
                             f"{real}:{real}")


MACHINE_SIZE_OWN_MIB = 1024  # podman machine's VM itself, beside a sandbox's memory (artex, doctor count the same)


def mac_memory_mib():
    """This Mac's memory in MiB (sysctl hw.memsize), or None."""
    with contextlib.suppress(OSError, ValueError, subprocess.SubprocessError):
        out = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=5,
                             check=False).stdout.strip()
        return int(out) >> 20 if out.isdigit() else None
    return None


def machine_runs(net=None):
    """The names of the sandboxes that run now (`sandbox-ai list`'s; NET: net.py, loaded here), [] when that cannot
    be told: what an enlargement of podman machine ends."""
    try:
        if net is None:
            spec = importlib.util.spec_from_file_location("sandbox_ai_net_for_machine", HERE / "net.py")
            net = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(net)
        return sorted(str(record.get("name") or run) for run, record in net.running().items())
    except Exception as exc:  # noqa: BLE001 - the question then names none
        LOG.debug("machine", "the running sandboxes were not listed", exc)
        return []


def machine_room(memory=None, cpus=None, machine=None, runs=None, host=None):
    """macOS: the fix (fixes.py, kind engine, id engine:machine-size) when MEMORY (bytes) or CPUS ask for more than
    podman machine's VM has (podman machine inspect: Resources.Memory in MiB, CPUs): the machine stopped, enlarged
    (the memory asked for and the VM's own, in whole GiB; the CPUs asked for) and started again. Never done without
    the human's yes: not needed (never by --fix or "all"), and its question names what the stop ends (RUNS: the
    sandboxes running now). Manual when this Mac (HOST: (memory MiB, CPUs)) has not that much. None elsewhere, when
    the VM has enough, or when it cannot be told."""
    if sys.platform != "darwin":
        return None
    machine = podman_machine() if machine is None else machine
    name, resources = machine.get("Name"), machine.get("Resources") or {}
    has_mib, has_cpus = resources.get("Memory"), resources.get("CPUs")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", name) or not all(
            isinstance(value, int) and not isinstance(value, bool) and value > 0 for value in (has_mib, has_cpus)):
        return None
    want_mib = -(-int(memory) // (1 << 20)) if memory else 0
    short_memory, short_cpus = want_mib > has_mib, bool(cpus) and float(cpus) > has_cpus
    if not (short_memory or short_cpus):
        return None
    new_mib = max(has_mib, -(-(want_mib + MACHINE_SIZE_OWN_MIB) // 1024) * 1024) if short_memory else has_mib
    new_cpus = max(has_cpus, int(-(-float(cpus) // 1))) if short_cpus else has_cpus
    asked = [*([f"{want_mib / 1024:g} GiB of memory"] if short_memory else []),
             *([f"{float(cpus):g} CPUs"] if short_cpus else [])]
    missing = (f"this sandbox asks for {' and '.join(asked)}, more than podman machine {name} has ({has_mib / 1024:g} "
               f"GiB, {has_cpus} CPUs)" + ("" if short_cpus else ": its limit does not hold, the VM runs out first"))
    title = f"enlarge podman machine {name} to {new_mib // 1024} GiB and {new_cpus} CPUs (stopped, changed, started)"
    commands = [["podman", "machine", "stop", name],
                ["podman", "machine", "set", "--memory", str(new_mib), "--cpus", str(new_cpus), name],
                ["podman", "machine", "start", name]]
    mac_mib, mac_cpus = host if host is not None else (mac_memory_mib(), os.cpu_count())
    if (mac_mib and new_mib > mac_mib * 3 // 4) or (mac_cpus and new_cpus > mac_cpus):
        return FIXES.fix("engine", "machine-size", missing, title, commands, needed=False, manual=(
            f"this Mac has {(mac_mib or 0) / 1024:g} GiB and {mac_cpus} CPUs: ask for less"))
    runs = machine_runs() if runs is None else runs
    return FIXES.fix("engine", "machine-size", missing, title, commands, needed=False, duration="~1 min",
                     choice="machine-size" if short_cpus else "",
                     security="it stops podman machine: every sandbox on this Mac ends ("
                              + (f"running now: {', '.join(printable(run) for run in runs[:12])}" if runs
                                 else "none runs now") + ")")


def machine_room_block(item, again):
    """The words of a machine_room fix for where nobody is asked: what is short, then its commands as the block the
    app and the web interface offer to run in a terminal (said_fix), and what they end."""
    return "\n".join([f"{item['missing']}.", f"What fixes it (copy these lines), then {again}:",
                       *(f"  {FIXES.command_text(command)}" for command in item["commands"]),
                       f"({item['security'] or item['why']})"])


_engine_cpus = {}  # {--podman-url or "": the CPUs that engine said} (engine_cpus asks once per run)


def engine_cpus(a):
    """The CPUs the engine's machine has: this host's on Linux, podman machine's VM on macOS, the other host's with
    --podman-url. Where podman machine names none (a machine of another name, CONTAINER_HOST) and with --podman-url
    the engine itself is asked (podman info) - never this machine's count for another's (a default --cpus 9 of the
    Mac's 18 for a VM of 4)."""
    # getattr: `sandbox-ai limits` validates its values with a namespace of the three limits alone.
    url = getattr(a, "podman_url", None)
    if sys.platform == "darwin" and not url:
        cpus = (podman_machine().get("Resources") or {}).get("CPUs")
        if isinstance(cpus, int) and cpus > 0:
            return cpus
    if url or sys.platform == "darwin":
        if (url or "") not in _engine_cpus:
            _engine_cpus[url or ""] = podman_info_cpus(["podman", *(["--remote", "--url", url] if url else [])])
        if _engine_cpus[url or ""]:
            return _engine_cpus[url or ""]
    return os.cpu_count() or 1


def podman_info_cpus(podman, timeout=30):
    """The CPUs the engine PODMAN (its command: ["podman", "--remote", "--url", URL]) says it has (podman info), or
    None when it cannot say (not there, no answer, no number)."""
    try:
        done = subprocess.run([*podman, "info", "--format", "{{.Host.CPUs}}"], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (done.stdout or "").strip()
    return int(text) if done.returncode == 0 and text.isdigit() and int(text) > 0 else None


def check_platform(a):
    """Refuse what needs Linux on this host when it is macOS: Bubblewrap, this host's devices and Wayland."""
    if sys.platform != "darwin":
        return
    # (each with its ways on as fixes of the plan - Podman, the start without the devices, the virtual display -,
    # never only named to retype: dead-end R02)
    if a.backend == "bwrap":
        raise option_ways(a, "--backend bwrap needs Linux (Bubblewrap); on macOS sandbox-ai runs with Podman "
                             "(podman machine)", None, [], lacking="--backend bwrap needs Linux",
                          add={"add": ["--backend", "podman"], "remove": ["--backend"]}, title="start it with Podman")
    if a.device or a.gpu in ("dri", "rocm"):
        raise option_ways(a, "--device and --gpu dri|rocm hand devices of a Linux host to the sandbox; on macOS the "
                             "sandbox runs in Podman's Linux VM, which has none of the Mac's", None,
                          [option for option, value in (("--device", a.device), ("--gpu", a.gpu)) if value],
                          lacking="--device and --gpu dri|rocm need a Linux host")
    if a.gpu == "nvidia" and not getattr(a, "podman_url", None):
        # (a Mac has no NVIDIA GPU, podman machine's VM none at all: the start without it - dead-end round R19)
        raise option_ways(a, "--gpu nvidia needs a Linux host with an NVIDIA GPU (or --podman-url of one); on macOS "
                             "the sandbox runs in Podman's Linux VM, which has no GPU of the Mac", "--gpu", [],
                          lacking="--gpu nvidia needs a Linux host with an NVIDIA GPU")
    if getattr(a, "gui_wayland", False):
        raise virtual_display_ways(a, "--gui-wayland needs a Wayland session (Linux); use --gui or --gui-vnc DIR")


# The smallest --memory: what the sandbox's supervisor needs before the agent runs (live on podman machine, 2026-12-31:
# 32m and 64m ended with exit status 137 before the agent ran, its supervisor killed - not a word, nothing to count;
# 96m killed one of its helpers; 128m started). Podman's own smallest (6 MB) lies far below.
MEMORY_FLOOR = 128 << 20


def enforced_limits(a):
    """(limits that can be enforced here, notes about those that cannot)."""
    limits, notes = resource_limits(a), []
    if limits and local_engine(a) and not user_manager_running():
        # Without a systemd user session rootless Podman falls back to cgroupfs, where it cannot set limits,
        # and Bubblewrap has no scope to run in.
        return {}, ["no systemd user session (podman: cgroupfs), so --memory, --swap, --cpus and --pids are not "
                    "enforced; `loginctl enable-linger` or a desktop login provides one"]
    controllers = delegated_controllers() if local_engine(a) else None
    if controllers is not None:
        for key, controller in CGROUP_CONTROLLERS.items():
            if key in limits and controller not in controllers:
                del limits[key]
                notes.append(f"the {controller} controller is not delegated to your user, so --{key} is not "
                             "enforced (systemd: Delegate=yes in user@.service; see sandbox-ai doctor)")
    return limits, notes


def user_manager_running():
    """True if a systemd user manager runs for this user and its bus is there (systemd-run --user, and
    rootless Podman's systemd cgroup manager, need it)."""
    return Path(f"/run/user/{os.getuid()}/bus").exists()


def systemd_booted():
    """True if systemd runs this machine (sd_booted: /run/systemd/system) - without it no user session can come
    (loginctl enable-linger fails: a container, WSL without systemd, another init)."""
    return Path("/run/systemd/system").is_dir()


def user_bus_environment():
    """The environment systemd-run --user needs, independent of the caller's XDG_RUNTIME_DIR."""
    runtime = f"/run/user/{os.getuid()}"
    return {**os.environ, "XDG_RUNTIME_DIR": runtime, "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime}/bus"}


def limits_prefix(a):
    """Command prefix that runs Bubblewrap in a systemd scope with the limits, or [] if there is none."""
    limits = enforced_limits(a)[0]
    if not limits or not shutil.which("systemd-run") or not user_manager_running():
        return []
    properties = []
    if "memory" in limits:
        properties += ["-p", f"MemoryMax={limits['memory'].upper()}"]
    swap = swap_limit(limits)
    if swap is not None:
        # The swap alone (cgroup v2): --swap, else as much as the memory, as Podman's --memory gives (swap_limit).
        properties += ["-p", f"MemorySwapMax={'infinity' if swap == 'max' else swap.upper()}"]
    if "cpus" in limits:
        properties += ["-p", f"CPUQuota={int(round(float(limits['cpus']) * 100))}%"]
    if "pids" in limits:
        properties += ["-p", f"TasksMax={limits['pids']}"]
    return ["systemd-run", "--user", "--scope", "--quiet", "--collect", *properties, "--"]


def load_llm_module():
    spec = importlib.util.spec_from_file_location("sandbox_llm", HERE / "llm.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_secret_store_module():
    """secret_store.py, once per run (once_per_run)."""
    def load():
        spec = importlib.util.spec_from_file_location("sandbox_secret_store", HERE / "secret_store.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return once_per_run("secret_store", load)


# -- ssh key agent (docs/design/ssh-keys.md, variant 1: --ssh-key NAME of a key with mode agent) ----------------------
def load_ssh_key_agent_module():
    spec = importlib.util.spec_from_file_location("sandbox_ssh_key_agent", HERE / "ssh_key_agent.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ssh_key_secret(name):
    """The private key kept as the secret NAME (never in a log, whatever line it reaches)."""
    value = load_secret_store_module().get(name)
    if value is not None:
        LOG.secret(value)
    return value


def secret_environment(a):
    """{NAME: value} of --secret-env NAME[=SECRET], read from sandbox-ai secrets; values never printed. Read once per
    start (the secret guard registers the same values with the proxy: secret_guard_values)."""
    cached = getattr(a, "_secret_environment", None)
    if cached is not None and cached[0] == tuple(a.secret_env):
        return dict(cached[1])
    result = {}
    for value in a.secret_env:
        name, _, secret = value.partition("=")
        secret = secret or name
        for part in (name, secret):
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", part):
                raise ValueError(f"--secret-env expects NAME or NAME=SECRET (letters, digits, _): {value!r}")
        if name in ("HOME", "PATH", "CODEX_HOME", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            raise ValueError(f"Sandbox-owned variable cannot be overridden: {name}")
        token = load_secret_store_module().get(secret)
        if token is None:
            raise ValueError(f"--secret-env {value}: no secret {secret}; keep one with: sandbox-ai secrets set {secret}")
        LOG.secret(token)  # never in launcher.log, whatever line it reaches
        result[name] = token
    a._secret_environment = (tuple(a.secret_env), dict(result))
    return result


API_KEY_HOST = RUNTIME.LazyRegex(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}")
API_KEY_PLACEHOLDER = "sandbox-ai-api-key-placeholder-{name}"
SANDBOX_OWNED = ("HOME", "PATH", "CODEX_HOME", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME")


def api_key_values(a, check=True):
    """[(host, NAME, SECRET)] of --api-key HOST=NAME[=SECRET]. CHECK: ValueError for a wrong one; otherwise wrong
    ones are left out (validate() reports them)."""
    found = []
    for value in getattr(a, "api_key", []) or []:
        host, _, rest = value.partition("=")
        name, _, secret = rest.partition("=")
        host, secret = host.lower().rstrip("."), secret or name
        ok = bool(API_KEY_HOST.fullmatch(host)) and bool(
            re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}(?:=[A-Za-z_][A-Za-z0-9_]{0,63})?", rest))
        if not ok:
            if check:
                raise ValueError(f"--api-key expects HOST=NAME or HOST=NAME=SECRET (a host name, not an address; "
                                 f"NAME and SECRET letters, digits, _): {value!r}")
            continue
        found.append((host, name, secret))
    return found


def check_api_keys(a, get=None):
    """--api-key: well-formed, each variable once, not one of the sandbox's own, only where the proxy opens the
    request (with the proxy, the host inspected), and each secret kept (GET reads the store; False skips that)."""
    keys = api_key_values(a)
    names = [name for _, name, _ in keys]
    secret_names = {value.partition("=")[0] for value in a.secret_env} | set(a.env)
    for host, name, _ in keys:
        if names.count(name) > 1 or name in secret_names:
            raise ValueError(f"--api-key: the variable {name} is given twice")
        if name in SANDBOX_OWNED:
            raise ValueError(f"Sandbox-owned variable cannot be overridden: {name}")
        if any(host_matches_any(host, value) for value in a.no_inspect):  # *.DOMAIN too
            raise ValueError(f"--api-key {host}: the proxy adds the key only to requests it opens; drop "
                             f"--no-inspect {host} (from {option_origin(a, '--no-inspect')})")
    if keys and a.no_proxy:
        raise proxy_ways(a, "--api-key needs the connection proxy (it adds the key on the wire); drop "
                         + given_from(a, "--no-proxy"), "--api-key")
    if keys and get is not False:
        api_key_entries(a, get)  # a secret that is not kept stops a dry run too, before anything runs


def api_key_environment(a):
    """{NAME: placeholder} for --api-key: what the agent sees instead of the key."""
    return {name: API_KEY_PLACEHOLDER.format(name=name) for _, name, _ in api_key_values(a)}


def api_key_entries(a, get=None):
    """proxy.json's "api_keys": host, placeholder and key, in the proxy's directory the agent cannot read; ValueError
    when a secret is not kept."""
    get = get or load_secret_store_module().get
    entries = []
    for host, name, secret in api_key_values(a):
        key = get(secret)
        if key is None:
            raise ValueError(f"--api-key {host}={name}: no secret {secret}; keep one with: sandbox-ai secrets set {secret}")
        if not key or any(ord(c) < 33 or ord(c) == 127 for c in key):
            raise ValueError(f"--api-key {host}={name}: the secret {secret} is not usable in a header")
        entries.append({"host": host, "port": 443, "name": name, "placeholder": API_KEY_PLACEHOLDER.format(name=name),
                        "key": key})
    return entries


_publish_logins_module = None


def load_publish_logins_module():
    global _publish_logins_module
    if _publish_logins_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_publish_logins", HERE / "publish_logins.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _publish_logins_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                loaded._launcher = RunningLauncher()
                _publish_logins_module = loaded
    return _publish_logins_module


def publish_kinds(a):
    """The kinds of --publish, each once (ValueError for an unknown one)."""
    return load_publish_logins_module().kinds_value(getattr(a, "publish", []))


def publish_hosts(a):
    """The hosts --publish opens ([] when a kind or its login is wrong: validate() reports that)."""
    try:
        return [host for entry in load_publish_logins_module().plan(publish_kinds(a), publish_logins_of(a))
                for host in entry["hosts"]]
    except ValueError:
        return []


NPMRC_TARGET = "/sandbox/session/npmrc"


def publish_environment(a):
    """The agent's variables for --publish: placeholders and user names, never a token; npm's configuration."""
    kinds = publish_kinds(a)
    if not kinds:
        return {}
    module = load_publish_logins_module()
    env = module.environment(kinds, publish_logins_of(a))
    if module.npmrc(kinds, publish_logins_of(a)):
        env["NPM_CONFIG_GLOBALCONFIG"] = NPMRC_TARGET  # yours, ~/.npmrc, still applies
    return env


def publish_login_fix(a, kind):
    """The fix (fixes.py) for --publish KIND without a login (yours, or the identity's with --identity): its token
    kept as the secret KIND_TOKEN (asked in this terminal, never shown; one kept already is taken) and the login
    added with it. Security-relevant, said: the agent can publish as you (the proxy adds the token on the wire, each
    upload is asked first)."""
    secret = f"{kind.upper()}_TOKEN"
    try:
        kept = load_secret_store_module().get(secret) is not None
    except Exception as exc:  # noqa: BLE001 - not read: asked for
        LOG.debug("fixes", f"whether the secret {secret} is kept was not read", exc)
        kept = False
    name, _identity = identity_of(a)
    add = (["sandbox-ai", "identities", "publish", name, kind, "--secret", secret] if name else
           ["sandbox-ai", "publish-logins", "add", kind, "--secret", secret])
    return FIXES.fix("publish", kind, f"there is no publish login for {kind}" + (f" of the identity {name}" if name
                                                                                   else ""),
                     ("add it with your token, kept as the secret " + secret
                      + (" (kept already)" if kept else " (its value is asked in this terminal, never shown)")),
                     [*([] if kept else [["sandbox-ai", "secrets", "set", secret]]), add], duration="seconds",
                     terminal=not kept,
                     security=f"the agent can publish to {kind} as you: the connection proxy adds the token on the "
                              "wire (the agent never sees it), each upload is asked first")


def check_publish(a, get=None):
    """--publish: known kinds with a login each, the proxy to add the tokens, their hosts inspected, no variable
    given twice, never in an MCP server's sandbox, and each token kept (GET reads the store; False skips that)."""
    kinds = publish_kinds(a)
    if not kinds:
        return
    module = load_publish_logins_module()
    logins = publish_logins_of(a)
    try:
        found = module.plan(kinds, logins)
    except ValueError as exc:
        have = {entry["kind"] for entry in (module.load() if logins is None else logins)}
        lacking = [kind for kind in kinds if kind not in have]
        if not lacking:
            raise
        fixes = [publish_login_fix(a, kind) for kind in lacking]
        if logins is None:
            raise FIXES.Missing(str(exc), fixes) from None
        raise FIXES.Missing(f"--publish {lacking[0]}: the identity {a.identity} has no login for it; add one with: "
                            f"sandbox-ai identities publish {a.identity} {lacking[0]} --secret NAME", fixes) from exc
    if a.no_proxy:
        raise proxy_ways(a, "--publish needs the connection proxy (it adds the tokens on the wire); drop "
                         + given_from(a, "--no-proxy"), "--publish")
    if getattr(a, "mcp_socket_dir", None):
        raise ValueError("--publish is for an agent's sandbox, not an MCP server's")
    inspected_off = {h.lower() for h in a.no_inspect}
    for entry in found:
        for host in entry["hosts"]:
            if any(host_matches_any(host, value) for value in inspected_off):
                raise ValueError(f"--publish {entry['kind']}: the proxy adds the token only to requests it opens; "
                                 f"drop --no-inspect {host} (from {option_origin(a, '--no-inspect')})")
    taken = {value.partition("=")[0] for value in a.secret_env} | set(a.env) | {n for _, n, _ in api_key_values(a)}
    for name in module.environment(kinds, logins):
        if name in taken:
            raise ValueError(f"--publish: the variable {name} is given twice")
    if "github" in kinds and not a.token_proxy:
        urls = set()
        for kind, value in git_token_values(a):
            with contextlib.suppress(ValueError):  # a wrong one: validate() reports it
                urls.add(git_token_credential(value, kind)["url"])
        if "https://github.com" in urls:
            raise ValueError("--publish github: a --git-token-* option for https://github.com gives the agent "
                             "GH_TOKEN itself; add --token-proxy or drop one of them")
    if get is not False:
        module.proxy_entries(kinds, get or load_secret_store_module().get, logins)


PRIVACY_HELPER = "sandbox-ai-privacy-check"  # in the session's bin folder: the agent's pre-check of a text


def write_privacy_helper(directory):
    """sandbox-ai-privacy-check for the sandbox (DIRECTORY is the session's bin/): a text checked by the proxy's rules,
    which stay outside the sandbox (runtime.privacy_precheck)."""
    directory.mkdir(mode=0o755, exist_ok=True)
    path = directory / PRIVACY_HELPER
    path.write_text('#!/bin/sh\nexec python3 -I /sandbox/agent_helpers.py --internal-privacy-check "$@"\n')
    path.chmod(0o755)
    return path


def write_browser_shims(directory):
    """xdg-open and friends for the sandbox (DIRECTORY is the session's bin/, /sandbox/session/bin there)."""
    directory.mkdir(mode=0o755, exist_ok=True)
    for name in BROWSER_SHIMS:
        path = directory / name
        path.write_text('#!/bin/sh\nexec python3 -I /sandbox/agent_helpers.py --internal-open "$@"\n')
        path.chmod(0o755)


def load_keep_module():
    """keep.py (what a run got during its run, saved into its project file), with this launcher as its net's."""
    spec = importlib.util.spec_from_file_location("sandbox_keep", HERE / "keep.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # The run's starts.py and net.py when it has them (a run's end loaded a starts.py of its own, with a sessions.py,
    # a net.py and more of its own: 3 MiB and 40 ms when the agent has ended).
    if run_module("starts") is not None:
        module._modules.setdefault("starts", run_module("starts"))
    if run_net_module() is not None:
        module._modules.setdefault("net", run_net_module())
    # (this launcher, as every submodule gets it: a run's end - remember_at_end - never loads a second one)
    module.module("net")._launcher = RunningLauncher()
    return module


def keep_at_end(a, status):
    """A terminal start whose agent ended by itself (no `sandbox-ai stop` asked already): what the run got that its
    project file lacks, asked on this terminal (or saved: your keep_at_stop) while its run directory is there. Not for
    an MCP server, a probe or a start that did not run. A session (its terminal is tmux's) is asked nothing: what its
    run released for the run is kept with it for its next resume (keep.remember_at_end), which asks - so too a run
    that ended abnormally (STATUS None: an exception, a signal) or with no terminal to ask on (review 2026-12-21 R2-1)."""
    if a.mcp_socket_dir or a.probe or not getattr(a, "control_dir", None):
        return None
    if a.tmux_socket_dir or status is None or not (sys.stdin.isatty() and sys.stdout.isatty()):
        try:
            load_keep_module().remember_at_end(a.control_dir)
        except Exception as exc:  # noqa: BLE001 - the end of the run goes on: the resume offers what was kept
            print(f"agent-sandbox: what the run released for the run was not kept: {printable(str(exc))[:300]}",
                  file=sys.stderr)
        return None
    try:
        return load_keep_module().at_end(a.control_dir)
    except KeyboardInterrupt:  # Ctrl-C at the question: nothing saved, the rest of the run's end goes on
        print("\nagent-sandbox: nothing saved into the project file", file=sys.stderr)
        return None


def load_kept_module():
    """kept_always.py: what you kept 'always' for the project and whether a start has it."""
    spec = importlib.util.spec_from_file_location("sandbox_kept_always", HERE / "kept_always.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def kept_unapplied(a, typed=(), document=None):
    """What the start A lacks of what you kept 'always' in the project file (kept_always.unapplied: {"why", "path",
    "items", "state"}), or None; TYPED: the options it was given, DOCUMENT: the project file it does read."""
    if getattr(a, "helper_of", None) or getattr(a, "mcp_socket_dir", None) or a.probe:
        return None  # (a helper's, an MCP server's and a probe's sandbox is no start of the project)
    try:
        return load_kept_module().unapplied(launcher_namespace(), a, typed, document)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError):
        return None


def kept_notes(a):
    """The note of a start that does not read the project file and so lacks what you kept 'always' in it: taken in
    (--take-kept) or the question's words with the options that add it (--take-kept, --no-take-kept)."""
    found = getattr(a, "kept_lacking", None)
    if not found:
        return []
    kept = load_kept_module()
    if a.kept_taken:
        return [f"note: {kept.taken(launcher_namespace(), found)}"]
    first, *rest = kept.note(launcher_namespace(), found)
    return [f"note: {first}", *rest]


def load_approvals_module():
    def load():
        spec = importlib.util.spec_from_file_location("sandbox_approvals", HERE / "approvals.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    # (a start ran it 5 times, and its supervisor once more at every budget, limit and memory notification: 4 ms and
    # about 1 MiB each, two copies held while the run lasts - its watch and its browser requests)
    return once_per_run("approvals", load)


def asking(a):
    """Approvals are asked for: the proxy runs and --ask is on or allow (not in probes). With allow the launcher
    answers each question itself (asks_nobody)."""
    return proxy_enabled(a) and a.ask in ("on", "allow") and not a.probe


def tor_run(a):
    """A start behind a Tor profile (--vpn)."""
    return (getattr(a, "vpn_profile", None) or {}).get("type") == "tor"


def network_note(a):
    """The run's network note (vpn.agent_note: how this run reaches the network through its Tor or VPN profile) for an
    agent the sandbox runs itself, else None. Every agent sees it from its start (NOTE_PLACES)."""
    if not getattr(a, "vpn", None) or not getattr(a, "vpn_profile", None) or not runs_agent(a) or a.probe:
        return None
    return load_vpn_module().agent_note(a)


# Where each agent reads the start's note (start_note: the run's network note and the line that names its intro,
# /sandbox/session/INTRO.md) from its start - beside /sandbox/session/network.md, which the skill names. Never a file
# of the user's repository.
NOTE_PLACES = {"claude": "/etc/claude-code/CLAUDE.md (Claude Code's managed instructions, read-only)",
               "codex": "-c developer_instructions (a developer message of its own)",
               "opencode": "OPENCODE_CONFIG_CONTENT's instructions: /sandbox/session/network.md (your AGENTS.md stays)",
               "qwen": "--append-system-prompt",
               "dsh": "/etc/dsh/sandbox-ai.patch.yml: the system-prompt row's personaPrefix",
               "goose": "GOOSE_MOIM_MESSAGE_FILE /etc/goose/sandbox-ai-loop-guard.md (Top Of Mind: every turn)",
               "hermes": "/etc/hermes/skills/sandbox-ai-network (a skill Hermes loads in every session)",
               "openhands": "/etc/openhands/settings.json: the agent's system_message_suffix",
               "pi": "/etc/pi/sandbox-ai.json: a section of Pi's system prompt (sandbox-ai's extension)",
               "omp": "/etc/omp/sandbox-ai.json: a section of oh-my-pi's system prompt (sandbox-ai's extension)",
               "vibe": "~/.agents/skills/sandbox-ai-run (a skill of sandbox-ai's, read-only: its name and description "
                       "are in Vibe's system prompt, the rest it loads when the model asks)",
               "zcode": "~/.agents/skills/sandbox-ai-run (a skill of sandbox-ai's, read-only: ZCode lists its name and "
                        "description and loads the rest when the model asks)",
               "opencode2": "OPENCODE_CONFIG_CONTENT's instructions: /sandbox/session/network.md (your AGENTS.md "
                            "stays)",
               "nanobot": "~/.nanobot/workspace/skills/sandbox-ai-network (an always-loaded skill: in its system "
                          "prompt every turn; read-only)",
               "letta": "~/.letta/mods/sandbox-ai-network.mjs (a mod of sandbox-ai's: a system reminder before the "
                        "first message of each conversation)"}


_intro_module = None


def load_intro_module():
    """intro.py: the agent's intro (/sandbox/session/INTRO.md: what its sandbox has) and the line that names it."""
    global _intro_module
    if _intro_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_intro", HERE / "intro.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _intro_module = module
    return _intro_module


INTRO_VARIABLE = "SANDBOX_AI_INTRO"  # =0: no start of this environment tells its agent (=1: each does); over your
