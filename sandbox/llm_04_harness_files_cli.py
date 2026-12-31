# Part 4 of 4 of sandbox/llm.py: not a module. llm.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of llm.py.
def zcode_llm(a):
    """ZCode's model for --llm: its provider file in the sandbox HOME (zcode.provider_file) with a provider ZCODE_PROVIDER -
    the OpenAI Chat Completions API at the server's /v1 URL, the placeholder as key (the file holds keys as plain text; the
    proxy swaps it) - and the model, with its context window when known (a model its catalog does not know is assumed to
    have 1,000,000 tokens), as the default model; no reasoning levels. The loop guard's instructions go into the start's note
    (a skill; ZCode has no turn limit). {"url", "model", "context", "key", "output", "instructions", "steps"}."""
    found, model = selection(a)
    context = llm_context(a, found, model)
    unknown_window_note(a, found, model, context, "zcode")
    loop = loop_guard_of(a, found)
    outputs = model_limits(a, found, [model])[1]
    return {"url": agent_url(found), "model": model, "context": context, "key": placeholder_for(a, found),
            "output": outputs.get(model), "instructions": loop_text(loop) if loop.get("instructions") else None,
            "steps": loop.get("steps")}


def zcode_provider_text(setup):
    """The provider file of zcode_llm's SETUP: the document zcode.provider_file builds (zcode.py, loaded here: one builder,
    the shape of ZCode's strict schema is kept in one place)."""
    global _zcode_module
    if _zcode_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_zcode_llm", HERE / "zcode.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _zcode_module = loaded
    return _zcode_module.provider_file(setup)


_zcode_module = None


def zcode_ours(text):
    """Whether TEXT (a provider file) is one sandbox-ai wrote: its providers are all ours (zcode.is_ours)."""
    try:
        rules = json.loads(text)["config"]["providerConfigRules"]["providerRules"]
        return bool(rules) and all(rule.get("providerId") in (ZCODE_PROVIDER, ZCODE_ZAI_PROVIDER) for rule in rules)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return False


def zcode_write_provider(text, home, replace_private, what="--llm"):
    """The provider file TEXT in the sandbox HOME (replace_private: the launcher's write that never follows a symlink). A
    provider file of the user's own (not ours) is kept first as ZCODE_BACKUP (once), and said. Returns the HOME-relative
    paths written."""
    path = Path(home) / ZCODE_PROVIDER_FILE
    written = []
    try:
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= 1 << 20:
            old = path.read_bytes()
            backup = Path(home) / ZCODE_BACKUP
            if not zcode_ours(old.decode("utf-8", "replace")) and not backup.exists():
                replace_private(old, home, ZCODE_BACKUP)
                written.append(ZCODE_BACKUP)
                print(f"agent-sandbox: {what}: your ZCode provider file is kept as ~/{ZCODE_BACKUP}; sandbox-ai's "
                      f"~/{ZCODE_PROVIDER_FILE} names the server for this run", file=sys.stderr)
    except OSError:
        pass
    replace_private(text.encode(), home, ZCODE_PROVIDER_FILE)
    return [*written, ZCODE_PROVIDER_FILE]


def zcode_drop_provider(home, what="this start"):
    """The provider file of ours (zcode_ours) left in the sandbox HOME by an earlier start, removed by a start that has no
    model of its own to write (the HOME is kept between starts: ZCode would take the old server, with a placeholder key,
    for its model): the user's own file that ZCODE_BACKUP kept comes back in its place. A file that is not ours, or a
    symlink, is never touched. Returns the HOME-relative paths changed."""
    path = Path(home) / ZCODE_PROVIDER_FILE
    backup = Path(home) / ZCODE_BACKUP
    changed = []
    try:
        for part in (path, path.parent, path.parent.parent):
            if part.is_symlink():
                return []
        if not path.is_file() or path.stat().st_size > 1 << 20 \
                or not zcode_ours(path.read_bytes().decode("utf-8", "replace")):
            return []
        if backup.is_file() and not backup.is_symlink() and backup.stat().st_size <= 1 << 20:
            os.replace(backup, path)
            print(f"agent-sandbox: {what}: sandbox-ai's ZCode provider of an earlier start is removed; your own provider "
                  f"file is back as ~/{ZCODE_PROVIDER_FILE}", file=sys.stderr)
            return [ZCODE_BACKUP, ZCODE_PROVIDER_FILE]
        path.unlink()
        print(f"agent-sandbox: {what}: sandbox-ai's ZCode provider of an earlier start is removed "
              f"(~/{ZCODE_PROVIDER_FILE}): this start has no model of its own to give it", file=sys.stderr)
        changed.append(ZCODE_PROVIDER_FILE)
    except OSError:
        pass
    return changed


def omp_models_text(setup):
    """The models.yml of omp_llm's SETUP."""
    return OMP_MARK + "\n" + json.dumps(setup["models"], indent=2) + "\n"


def omp_write_models(a, home, replace_private):
    """models.yml for --llm in the sandbox HOME (replace_private: the launcher's write that never follows a symlink).
    A models.yml of the user's own (no OMP_MARK) is kept first as OMP_BACKUP (once), and said. Returns the
    HOME-relative paths written."""
    path = Path(home) / OMP_MODELS
    written = []
    try:
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= 1 << 20:
            old = path.read_bytes()
            backup = Path(home) / OMP_BACKUP
            if not old.startswith(OMP_MARK.encode()) and not backup.exists():
                replace_private(old, home, OMP_BACKUP)
                written.append(OMP_BACKUP)
                print(f"agent-sandbox: --llm: your oh-my-pi models.yml is kept as ~/{OMP_BACKUP}; sandbox-ai's "
                      f"~/{OMP_MODELS} names the server for this run", file=sys.stderr)
    except OSError:
        pass
    replace_private(omp_models_text(omp_llm(a)).encode(), home, OMP_MODELS)
    return [*written, OMP_MODELS]


# The agents' wait for a model server of your own (local_model_server) where stream_idle_timeout is not set: a fresh
# 50-100k prompt on a large local model takes 2-6 minutes before its first token, and the agents' own waits (Qwen Code
# 120 s per request, OpenCode and Codex 300 s, Goose 600 s) gave up during that prefill and sent everything again, for
# ever (the local-model research's mock server: evidence/timeouts_mock.txt). An hour: the proxy's own idle limit
# (runtime.IDLE_TIMEOUT), so sandbox-ai's path never cuts a stream sooner either.
LOCAL_WAIT = 3600
# Two agents have no setting for that wait (Claude Code, DeepSeek Harness: 300 s without a byte, then the request
# again and the server's prefill from its beginning; the research's round 1, evidence/waits.txt). For Claude Code -
# and whatever else stands between an agent and a silent server - the connection proxy keeps a streamed answer of a
# model server of your own alive: a line every reader of server-sent events skips, after this many seconds without
# a byte from the server (proxy.json's "keepalive", runtime.llm_kept_alive). DeepSeek Harness gives up all the same
# (its limit is not reset by such a line, nor by an empty chunk): with it a prompt must be read within 300 s.
KEEPALIVE = 20


def agent_wait(a, found, model):
    """The seconds the agent waits for a streamed answer's first and next part: stream_idle_timeout of the start or
    the server, else LOCAL_WAIT for a model server of your own, else None (a public service: the agent's own)."""
    try:
        override = start_params(a, found)[0]
    except ValueError:
        override = {}  # validate() reports it
    wait = effective_params(found, model, override)[0].get("stream_idle_timeout")
    return wait or (LOCAL_WAIT if local_model_server(found) else None)


CLAUDE_WAITS = ("CLAUDE_STREAM_IDLE_TIMEOUT_MS", "CLAUDE_STREAM_FIRST_BYTE_TIMEOUT_MS")
# Pi's waits (1.4.0), 300000 ms each by default: httpIdleTimeoutMs - its HTTP client's wait for the response headers
# and between two parts of the body (core/http-dispatcher.js: undici's headersTimeout and bodyTimeout) - and
# retry.provider.timeoutMs, the provider request's (core/sdk.js; httpIdleTimeoutMs where it is not set). Through a
# silent prefill of 420 s Pi ended three requests after 300 s each ("terminated", "Request timed out.") and the run
# failed; with both raised it waited and answered (the local-model research's runs/delay_*_pi, delayfix3_pi). Pi reads
# them from its user's settings only - no managed layer, no variable, no option (pi.py) - so a --llm start sets them
# there, in the sandbox's HOME (prepare_home), from agent_wait like the other agents' waits.
PI_USER_SETTINGS = ".pi/agent/settings.json"


def pi_wait_settings(wait):
    """Pi's settings for a wait of WAIT seconds (agent_wait)."""
    return {"httpIdleTimeoutMs": wait * 1000, "retry": {"provider": {"timeoutMs": wait * 1000}}}


def pi_wait_apply(wait):
    """apply(document) for the launcher's update_json_defaults: pi_wait_settings(WAIT) set in Pi's settings
    DOCUMENT, every other setting of the user's kept (the rest of "retry" too); whether it changed anything. The
    start's wait goes over a value that is there: stream_idle_timeout is how it is chosen."""
    def apply(document):
        wanted = wait * 1000
        retry = document.get("retry") if isinstance(document.get("retry"), dict) else {}
        provider = retry.get("provider") if isinstance(retry.get("provider"), dict) else {}
        if document.get("httpIdleTimeoutMs") == wanted and provider.get("timeoutMs") == wanted and \
                type(document["httpIdleTimeoutMs"]) is int and type(provider["timeoutMs"]) is int:
            return False
        document["httpIdleTimeoutMs"] = wanted
        document["retry"] = {**retry, "provider": {**provider, "timeoutMs": wanted}}
        return True
    return apply


def passed_names(a):
    """The variables you pass to the start yourself (--env NAME, --secret-env NAME=SECRET)."""
    return set(getattr(a, "env", None) or []) | {value.partition("=")[0]
                                                 for value in getattr(a, "secret_env", None) or []}


def claude_wait_environment(a, found, model):
    """Claude Code's waits for agent_wait (your own --env of them wins)."""
    wait = agent_wait(a, found, model)
    given = passed_names(a)
    return {name: str(wait * 1000) for name in CLAUDE_WAITS if name not in given} if wait else {}


def agent_environment(a, windows=True):
    """The agent's variables for --llm: placeholders and addresses, nothing secret. WINDOWS=False: without Claude
    Code's window variables (which ask the server; yours of them win, so they are never refused)."""
    found, model = selection(a)
    if a.agent == "openhands":
        return {}  # its model is in the settings its start applies (openhands_llm)
    if a.agent == "letta":
        if windows:  # Letta Code takes no window: what it assumes is said (which asks the server)
            unknown_window_note(a, found, model, start_context(a, found, model), "letta")
        return letta_environment(a, found)
    if a.agent == "claude":
        return {**claude_environment(found, model, passed_names(a)), **claude_wait_environment(a, found, model),
                **(claude_window_environment(a, found, model) if windows else {})}
    if a.agent == "goose":
        return goose_environment(a, found, model)
    if a.agent == "qwen":
        # Its OpenAI-compatible auth reads these too (the system settings name the same server and model); its waits.
        return {"OPENAI_API_KEY": PLACEHOLDER, "OPENAI_BASE_URL": agent_url(found), "OPENAI_MODEL": model,
                **qwen_wait_environment(a, found, model)}
    if a.agent == "dsh":
        return {KEY_VARIABLE: PLACEHOLDER}
    if a.agent == "hermes":
        # Hermes reads OpenRouter's key from OPENROUTER_API_KEY; every other server's from its configuration.
        return {"OPENROUTER_API_KEY": placeholder_for(a, found)} if found["parsed"]["host"] == HERMES_OPENROUTER_HOST \
            else {}
    if a.agent == "codex":
        return {KEY_VARIABLE: PLACEHOLDER}
    if a.agent == "nanobot":
        return {}  # its provider, key placeholder included, is in sandbox-ai's settings (nanobot_config)
    if a.agent == "pi":
        return {}  # its provider, key placeholder included, is registered by sandbox-ai's extension (pi_llm)
    if a.agent == "omp":
        return {}  # its provider, key placeholder included, is in the models.yml prepare_home writes (omp_llm)
    if a.agent == "vibe":
        return {VIBE_KEY_VARIABLE: placeholder_for(a, found)}  # its provider is in the variables vibe.environment sets
    if a.agent == "zcode":
        return {}  # its provider, key placeholder included, is in the provider file prepare_home writes (zcode_llm)
    env = {"OPENCODE_CONFIG": "/root/" + OPENCODE_CONFIG, "OPENCODE_DISABLE_MODELS_FETCH": "1",
           "OPENCODE_DISABLE_AUTOUPDATE": "1"}
    if a.agent == "opencode2":
        # OpenCode 2 reads OpenCode 1's file (the v1 shape), read-only in its managed directory; -D is its
        # configuration layer's allow-all rule (it has no OPENCODE_PERMISSION and no doom_loop question: the loop
        # guard's steps and notes hold).
        return {**env, "OPENCODE_CONFIG": OPENCODE2_CONFIG}
    # --dangerously-skip-permissions gives OpenCode {"*": "allow"} (agent_sandbox.DANGER_ENV), which also allows its
    # doom_loop question (OpenCode 1.x: the same tool with the same input three times in one answer; its rules: the
    # last match wins). With the loop guard on, that question stays OpenCode's default, ask.
    if getattr(a, "dangerously_skip_permissions", False) and loop_guard_of(a, found)["enabled"] and \
            "OPENCODE_PERMISSION" not in (getattr(a, "env", None) or []):
        env["OPENCODE_PERMISSION"] = json.dumps({"*": "allow", "doom_loop": "ask"}, separators=(",", ":"))
    return env


def loop_guard_of(a, endpoint):
    """The start's loop guard: its layers (loop_config) with the start's --llm-param loop_guard... over them."""
    try:
        start = start_params(a, endpoint)[1]
    except ValueError:
        start = {}  # validate() reports it
    return loop_config(endpoint, start)


def opencode_layer(a, found, model, prune=True, instructions="/root/" + LOOP_INSTRUCTIONS, agent="opencode"):
    """(OpenCode's provider configuration for --llm, the loop guard's layers): the models the start offers
    (offered_models) with the context windows and output limits it gives them, and the waits (opencode_config)."""
    names = offered_models(a)[0]
    contexts, outputs = model_limits(a, found, names)
    contexts[model] = start_context(a, found, model)
    unknown_window_note(a, found, model, contexts[model], agent)
    loop = loop_guard_of(a, found)
    config = opencode_config(found, model, only=a.no_provider_defaults, allowed=names, contexts=contexts,
                             outputs=outputs, loop=loop, wait=agent_wait(a, found, model), prune=prune,
                             instructions=instructions, vision=vision_models(a, found))
    return config, loop


# opencode2.py's LLM_CONFIG and LOOP_FILE (this module loads no sibling): OpenCode 2's --llm file and the loop guard's
# instructions, read-only in its managed directory (OPENCODE_CONFIG names the first).
OPENCODE2_CONFIG = "/etc/opencode2/sandbox-ai-llm.json"
OPENCODE2_LOOP_FILE = "/etc/opencode2/sandbox-ai-loop-guard.md"


def opencode2_files(a):
    """OpenCode 2's managed files for --llm: {name in its managed directory: content} - OpenCode 1's provider file
    (the v1 shape OpenCode 2 reads, without compaction.prune) and the loop guard's instructions when they are on."""
    found, model = selection(a)
    note = keep_loaded(found, model, a, behind_vpn=bool(getattr(a, "vpn", None)))
    if note:
        print(printable(f"agent-sandbox: {'WARNING: ' if note.startswith('WARNING: ') else ''}--llm {found['name']}: "
                        f"{note[9:] if note.startswith('WARNING: ') else note}"), file=sys.stderr)
    config, loop = opencode_layer(a, found, model, prune=False, instructions=OPENCODE2_LOOP_FILE, agent="opencode2")
    files = {OPENCODE2_CONFIG.rsplit("/", 1)[1]: json.dumps(config, indent=2) + "\n"}
    if loop["instructions"]:
        files[OPENCODE2_LOOP_FILE.rsplit("/", 1)[1]] = loop_text(loop)
    return files


def opencode2_model(a):
    """OpenCode 2's model for --llm, as its configuration layer names it (provider/model): the layer above every
    file, so a project's opencode.json cannot point it elsewhere (OpenCode 2 falls back to its maker's free models
    when the model it is given does not exist)."""
    found, model = selection(a)
    return f"{provider_id(found)}/{model}"


def loop_given(a, endpoint):
    """The loop guard's layers set somewhere (your defaults.json, the endpoint's, the start's --llm-param), not
    sandbox-ai's defaults."""
    try:
        start = start_params(a, endpoint)[1]
    except ValueError:
        start = {}
    return {**user_loop(), **(endpoint.get("loop_guard") or {}), **start}


def agent_arguments(a):
    """Arguments put before the agent's own: Codex selects the profile written by prepare_home."""
    if a.agent == "letta" and not getattr(a, "helper_of", None):
        return ["--model", letta_model(a)]  # its provider's handle (a helper's Letta Code finds the model itself)
    if a.agent == "pi" and not getattr(a, "helper_of", None):
        return ["--model", f"{PI_PROVIDER}/{selection(a)[1]}"]  # the provider sandbox-ai's extension registers
    if a.agent == "omp" and not getattr(a, "helper_of", None):
        return ["--model", f"{OMP_PROVIDER}/{selection(a)[1]}"]  # the provider of the models.yml prepare_home writes
    if a.agent == "qwen":
        # The loop guard's instructions: Qwen Code appends them to its system prompt for this run.
        try:
            found, _ = selection(a)
        except ValueError:
            return []
        loop = loop_guard_of(a, found)
        return ["--append-system-prompt", loop_text(loop)] if loop.get("instructions") else []
    if a.agent == "claude":
        # Claude Code gets no loop-guard text; the progress_notes line, where a profile or the start switches it on,
        # goes into its system prompt
        try:
            found, _ = selection(a)
        except ValueError:
            return []
        loop = loop_guard_of(a, found)
        return ["--append-system-prompt", PROGRESS_TEXT.strip()] if loop.get("progress_notes") else []
    return ["--profile", CODEX_PROFILE] if a.agent == "codex" else []


def prepare_home(a, home, replace_private, update_json_defaults, state_limit):
    """Write the agent's configuration for the endpoint into the sandbox HOME with the launcher's helpers, which never
    follow a symlink the agent planted. Returns the HOME-relative paths written."""
    found, model = selection(a)
    if a.agent == "omp":
        return omp_write_models(a, home, replace_private)
    if a.agent == "zcode":
        return zcode_write_provider(zcode_provider_text(zcode_llm(a)), home, replace_private)
    if a.agent == "pi":
        # Pi's provider is registered by sandbox-ai's extension at /etc/pi; only its waits are settings of the user's
        # (PI_USER_SETTINGS): set there for a server that is waited for (agent_wait), left alone otherwise.
        wait = agent_wait(a, found, model)
        if not wait:
            return []
        problem = update_json_defaults(home, PI_USER_SETTINGS, pi_wait_apply(wait))
        if problem:
            print(f"agent-sandbox: left sandbox ~/{PI_USER_SETTINGS} unchanged ({printable(problem)}): Pi gives up "
                  "after 5 minutes without a byte from the model unless it says otherwise (httpIdleTimeoutMs, "
                  "retry.provider.timeoutMs)", file=sys.stderr)
            return []
        return [PI_USER_SETTINGS]
    if a.agent in ("hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "opencode2", "vibe"):
        # Their configuration is managed (Mistral Vibe's: variables, vibe.environment) (/etc/hermes, /etc/dsh, /etc/qwen-code, /etc/openhands, OpenCode 2's
        # /etc/opencode2; Goose's and Letta Code's variables; nanobot's laid over its own file from /etc/nanobot at
        # its start), nothing in the HOME.
        return []
    note = keep_loaded(found, model, a, behind_vpn=bool(getattr(a, "vpn", None)))
    if note and note.startswith("WARNING: "):
        print(printable(f"agent-sandbox: WARNING: --llm {found['name']}: {note[9:]}"), file=sys.stderr)
    elif note:
        print(printable(f"agent-sandbox: --llm {found['name']}: {note}"), file=sys.stderr)
    if a.agent == "opencode":
        config, loop = opencode_layer(a, found, model)
        replace_private((json.dumps(config, indent=2) + "\n").encode(), home, OPENCODE_CONFIG)
        if loop["instructions"]:
            replace_private(loop_text(loop).encode(), home, LOOP_INSTRUCTIONS)
            return [OPENCODE_CONFIG, LOOP_INSTRUCTIONS]
        return [OPENCODE_CONFIG]
    if a.agent == "codex":

        relative = f".codex/{CODEX_PROFILE}.config.toml"
        context = start_context(a, found, model)
        unknown_window_note(a, found, model, context_value(context), "codex")
        wait = agent_wait(a, found, model)
        replace_private(codex_profile(found, model, context, wait).encode(), home, relative)
        written = [relative]
        # The server's other models: a profile each (Codex switches models of another catalog only when it starts).
        names = offered_models(a)[0]
        contexts = model_limits(a, found, names)[0] if names[1:] else {}
        for name, profile in codex_profiles(names[1:CODEX_PROFILES + 1]).items():
            relative = f".codex/{profile}.config.toml"
            replace_private(codex_profile(found, name, contexts.get(name), wait, profile).encode(), home, relative)
            written.append(relative)
        return written
    written = []
    for relative, apply, limit in ((".claude/settings.json", claude_settings, None), (".claude.json", claude_state,
                                                                                         state_limit)):
        problem = update_json_defaults(home, relative, apply, *([limit] if limit else []))
        if problem:
            print(f"agent-sandbox: left sandbox ~/{relative} unchanged ({problem})", file=sys.stderr)
        else:
            written.append(relative)
    return written


def plan(a):
    """The dry-run plan's "llm": what the start would open and write; secrets by name only."""
    found, model = selection(a)
    parsed = found["parsed"]
    if parsed["loopback"]:
        opens = f"127.0.0.1:{parsed['port']} (the host's loopback, --allow-host-port)"
    elif parsed["address"]:
        opens = f"{parsed['hostform']}:{parsed['port']}"
    else:
        opens = f"{parsed['host']}:{parsed['port']} (pinned at the start)"
    config = {"opencode": "/root/" + OPENCODE_CONFIG, "opencode2": OPENCODE2_CONFIG, "codex": f"/root/.codex/{CODEX_PROFILE}.config.toml",
              "claude": "environment (ANTHROPIC_BASE_URL ...)", "hermes": HERMES_CONFIG, "dsh": DSH_PATCH,
              "qwen": QWEN_SETTINGS, "goose": "environment (GOOSE_PROVIDER, OPENAI_BASE_URL ...)",
              "openhands": OPENHANDS_SETTINGS,
              "nanobot": NANOBOT_SETTINGS,
              "letta": f"environment ({LETTA_URL_VARIABLE}, {LETTA_KEY_VARIABLE}) and --model {LETTA_PROVIDER}/MODEL",
              "pi": f"{PI_SETTINGS} (sandbox-ai's extension), --model {PI_PROVIDER}/MODEL and its waits in "
                    f"/root/{PI_USER_SETTINGS}",
              "omp": f"{OMP_SETTINGS} (read-only: every model role and the waits), /root/{OMP_MODELS} (sandbox-ai's "
                     f"provider) and --model {OMP_PROVIDER}/MODEL",
              "vibe": f"environment (VIBE_PROVIDERS, VIBE_MODELS, VIBE_ACTIVE_MODEL={VIBE_PROVIDER}, {VIBE_KEY_VARIABLE}): "
                      "no file",
              "zcode": f"/root/{ZCODE_PROVIDER_FILE} (sandbox-ai's provider {ZCODE_PROVIDER} and its default model)"
              }[a.agent]
    offered, limited = offered_models(a)
    return {"name": found["name"], "kind": found["kind"], "url": found["url"], "model": model,
            # The models the agent offers (the start's first; ONE_MODEL: that one alone); "models_limited": the
            # relay refuses any other.
            "models": [model] if a.agent in ONE_MODEL else offered, "models_limited": limited,
            "agent_url": agent_url(found, "anthropic" if a.agent == "claude" else "openai"),
            "api": {"claude": "anthropic-messages", "codex": "openai-responses", "opencode": "openai-chat",
                    "opencode2": "openai-chat",
                    "hermes": "openai-chat", "dsh": "openai-chat", "qwen": "openai-chat",
                    "goose": "openai-chat", "openhands": "openai-chat", "nanobot": "openai-chat", "letta": "openai-chat",
                    "pi": "openai-chat", "omp": "openai-chat", "vibe": "openai-chat",
                    "zcode": "openai-chat"}[a.agent],
            "opens": opens, "path_prefix": parsed["prefix"] or None, "http_rule": prefix_rule(a, found),
            "config": config,
            "key_secret": found["api_key_secret"], "header_secrets": found["headers"],
            "ca": str(ca_dir() / found["ca"]) if found["ca"] else None, "vpn": found["vpn"],
            "placeholder": placeholder_for(a, found), "insecure_http": found["insecure_http"],
            "params": plan_params(a, found, model),
            # The API translation of this start (translation_text): the agent's API and Chat Completions, or None
            # (the agent speaks the server's own API)
            "translation": ({"api": "anthropic-messages" if a.agent == "claude" else "openai-responses",
                             "to": "openai-chat", "policy": translate_policy(found, getattr(a, "llm_translate", None))}
                            if translation_text(found, a.agent, getattr(a, "llm_translate", None)) else None),
            # Claude Code's own tools the proxy keeps in its requests (--llm-tools; None: no Claude Code in this start).
            "claude_tools": claude_tools_plan(a),
            # The model profile of this model in this agent (None: no family matches): profile_report.
            "profile": profile_report(a, found, model),
            # --use-case: what it chose and why, the settings it puts over the profile (None without it)
            "use_case": getattr(a, "_llm_use_case", None)}


def claude_tools_plan(a):
    """The dry run's "claude_tools": --llm-tools as it applies ("tools": all, core or the list; "from": --llm-tools,
    profile or default; "kept": the built-in tools kept, None for all), None when no Claude Code runs."""
    if not runs_claude(a):
        return None
    tools, source = start_tools(a)
    return {"tools": tools_text(tools), "from": source, "kept": kept_tools(tools)}


def plan_params(a, endpoint, model):
    """The dry run's "params": what the proxy sets for MODEL (forced: in place of the agent's own), what it never
    sends to this kind, and the loop guard."""
    override, start = start_params(a, endpoint)
    values, forced = effective_params(endpoint, model, override, profile=False)  # the profile's: plan()'s "profile"
    sent = set().union(*SENT[endpoint["kind"]].values())
    loop = loop_config(endpoint, start)
    load = LOAD_ONLY.get(endpoint["kind"], ())
    return {"values": values, "forced": sorted(forced & set(values)),
            "not_sent": sorted(key for key in values if key not in sent),
            # Where the values that are not sent go: the model's load (LM Studio) and the agents' configuration.
            "at_load": {key: values[key] for key in values if key in load},
            "agents_told": {key: values[key] for key in values if key in AGENT_ONLY},
            # The seconds the agent waits for the server's answer (agent_wait): None is the agent's own.
            "agent_wait": agent_wait(a, endpoint, model),
            "server_only": server_only(endpoint["kind"]),
            "family": (family_preset(model) or None) if loop["sampling"] else None, "loop_guard": loop}


def apply_vpn(a):
    """The endpoint's VPN profile (llm add --vpn) becomes the start's --vpn: the sandbox starts behind it, and the
    server's name is resolved through it (pinned_names). Another --vpn is refused: a sandbox has one VPN. Returns a
    note when it set --vpn, else None; a.vpn_origin names the endpoint for the VPN's own messages."""
    try:
        found, _ = selection(a)
    except ValueError:
        return None  # validate() reports it
    profile, chosen = found.get("vpn"), getattr(a, "vpn", None)
    if not profile or chosen == profile:
        return None
    if chosen:
        clash = ValueError(f"--llm {found['name']} is reached through the VPN profile {profile}, but this start has "
                           f"--vpn {chosen}; a sandbox has one VPN: drop --vpn {chosen}, or register the server "
                           f"without one (sandbox-ai llm add {found['name']} ... --replace)")
        clash.vpn_clash = True  # (the launcher offers the start without one of them: option_ways - dead-end R29)
        raise clash
    a.vpn, a.vpn_origin = profile, f"--llm {found['name']}"
    return f"--llm {found['name']} is reached through the VPN profile {profile}: the sandbox starts behind it " \
           f"(--vpn {profile})"


def pinned_names(a):
    """The server's host name, when the start resolves it (neither an address nor loopback). With --vpn the
    launcher resolves it through the tunnel, with the other names, so a name only the VPN's resolver knows works."""
    parsed = selection(a)[0]["parsed"]
    return [] if parsed["loopback"] or parsed["address"] else [parsed["host"]]


# --- llm check ----------------------------------------------------------------------------------------------

def probe(client, path):
    """Whether the server has the API at PATH: a POST of an empty object is refused as a bad request by a server
    that has it, and as unknown (404, 405, LM Studio's "Unexpected endpoint") by one that does not. Nothing is
    generated. Returns "yes", "no", "auth" (key refused) or an error text."""
    import ssl
    try:
        status, data = client.call(path, body={})
    except (OSError, ssl.SSLError) as exc:
        return printable(getattr(exc, "reason", exc))
    if status in (401, 403):
        return "auth"
    if status in (404, 405, 501) or b"Unexpected endpoint" in data[:4096]:
        return "no"
    return "yes"


def resolve(host, port):
    """The addresses of HOST as the host resolves it."""
    import socket
    return sorted({str(ipaddress.ip_address(row[4][0])) for row in
                   socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)})


def token_text(value):
    return f"{value // 1000}k" if value >= 10000 else str(value)


def provider_checks(endpoint, client, models, agent, wanted, line):
    """llm check for a cloud provider's endpoint (OpenRouter, Mistral, Melious): whether AGENT can use the model WANTED
    there - tool calling (coding agents work through tool calls) and chat, as the listing says, the provider's notes
    for the agent - and what the listing says of its context, output and prices; for OpenRouter the key's own limit
    (GET /v1/key). LINE(ok, text) is check's reporter."""
    provider = provider_of(endpoint)
    if not provider:
        return
    module = providers_module()
    label = module.PROVIDERS[provider]["label"]
    found = {m["name"]: m for m in models}.get(wanted) if wanted else None
    if found is not None:
        capabilities = found.get("capabilities") or []
        reports_tools = any("tools" in (m.get("capabilities") or []) for m in models)
        failing = False if agent else None  # (without --agent: a note)
        if found.get("chat") is False:
            line(failing, f"{wanted} is no chat model at {label} (its listing says it takes no chat completions)")
        elif "tools" in capabilities:
            line(True, f"{wanted} has tool calling at {label}, which the coding agents work through")
        elif reports_tools:
            line(failing, f"{wanted}: {label} lists no tool calling for it; the coding agents work through tool "
                          "calls and would only chat with it")
        else:
            line(None, f"{wanted}: {label} does not say in its listing whether the model has tool calling")
        facts = []
        if found.get("context"):
            facts.append(f"context {token_text(found['context'])} tokens")
        if found.get("max_output"):
            facts.append(f"output up to {token_text(found['max_output'])}")
        if found.get("price_in") is not None or found.get("price_out") is not None:
            facts.append(f"USD per million tokens {price_text(found.get('price_in'))} in / "
                         f"{price_text(found.get('price_out'))} out")
        if "vision" in capabilities:
            facts.append("reads images")
        if facts:
            line(None, f"{wanted}: " + ", ".join(facts))
    for name in [agent] if agent else []:
        note = module.agent_note(provider, name, wanted)
        if note:
            line(None, note)
    if provider == "openrouter":
        try:
            key = client.json("/v1/key").get("data")
        except (ValueError, AttributeError):
            key = None
        if isinstance(key, dict):
            # (the answer is data: a number that is none - NaN, infinite, an integer too large - says nothing)
            remaining, limit, used = (module.amount(key.get(name)) for name in ("limit_remaining", "limit", "usage"))
            if remaining is not None:
                line(remaining > 0, f"the key has USD {remaining:.2f} left of its limit"
                                    + (f" of {limit:.2f}" if limit is not None else "")
                     if remaining > 0 else "the key's limit is used up: OpenRouter answers HTTP 402 until it is raised")
            elif used is not None:
                line(None, f"the key has no limit of its own; USD {used:.2f} used so far (credits: openrouter.ai)")


def check(endpoint, agent=None, model=None, get=None, out=print, connect=None, client=None,
          tunnel=None):
    """Reachability, TLS, the key, the models and the APIs the agents need, line by line; True if nothing failed.
    TUNNEL (an endpoint added with --vpn: its profile's tunnel, vpn.channel): every lookup, connection and request
    goes through it, as the agent's will."""
    import socket
    import ssl
    connect = socket.create_connection if connect is None else connect
    parsed, failed = endpoint["parsed"], []

    def line(ok, text):
        if ok is False:
            failed.append(text)
        out(f"  {'ok  ' if ok else 'FAIL' if ok is False else 'note'}  {printable(text)}")
    out(f"{endpoint['name']}: {KINDS[endpoint['kind']]['label']} at {endpoint['url']}")
    if tunnel is not None:
        line(True, f"through the VPN profile {endpoint['vpn']}: its tunnel is up and checked")
    elif endpoint.get("vpn"):
        line(None, f"reached through the VPN profile {endpoint['vpn']}; this check runs from the host's network")
    try:
        if parsed["address"] or parsed["loopback"]:
            addresses = [parsed["address"]] if parsed["address"] else ["127.0.0.1"]
        elif tunnel is not None:
            try:
                addresses = tunnel.request("resolve", names=[parsed["host"]])["hosts"][parsed["host"]]
            except (ValueError, KeyError) as exc:
                raise OSError(f"through the VPN: {exc}") from None
        else:
            addresses = resolve(parsed["host"], parsed["port"])
    except OSError as exc:
        line(False, f"{parsed['host']} does not resolve: {exc}")
        return False
    line(True, f"address {', '.join(addresses)}" + ("" if parsed["address"] else f" ({parsed['host']})"))
    if parsed["scheme"] == "http":
        problem = plain_http_problem(parsed, addresses)
        if problem and not endpoint.get("insecure_http"):
            line(False, problem + ("; the key is not sent" if endpoint.get("api_key_secret") or endpoint.get("headers")
                                   else ""))
            return False
        elif problem:
            line(None, "WARNING: plain http to a public address (--insecure-http): prompts, code and the key "
                       "cross the network unencrypted")
        else:
            line(True, "plain http to " + ("the host's loopback" if parsed["loopback"] else "a local address"))
    if tunnel is not None:
        try:
            reached = tunnel.request("connect", wait=TIMEOUT + 15, url=endpoint["url"], timeout=TIMEOUT,
                                     ca=ca_text(endpoint) or None)
        except ValueError as exc:
            line(False, f"{addresses[0]} port {parsed['port']} through the VPN: {exc}")
            return False
        line(True, f"TLS {reached['tls']}, certificate verified for {parsed['host']} through the VPN"
             + (" with the endpoint's own CA" if endpoint.get("ca") else "") if reached.get("tls") else
             f"port {parsed['port']} answers through the VPN")
        client = client or VPNClient(endpoint, tunnel, get)
    else:
        try:
            with connect((addresses[0], parsed["port"]), timeout=TIMEOUT) as sock:
                if parsed["scheme"] == "https":
                    with tls_context(endpoint).wrap_socket(sock, server_hostname=parsed["host"]) as tls:
                        line(True, f"TLS {tls.version()}, certificate verified for {parsed['host']}"
                             + (" with the endpoint's own CA" if endpoint.get("ca") else ""))
                else:
                    line(True, f"port {parsed['port']} answers")
        except (OSError, ssl.SSLError, ValueError) as exc:
            line(False, f"{addresses[0]} port {parsed['port']}: {getattr(exc, 'reason', None) or exc}")
            return False
    try:
        client = client or Client(endpoint, get)
    except ValueError as exc:
        line(False, str(exc))
        return False
    try:
        models = endpoint_models(endpoint, client=client)
    except ValueError as exc:
        line(False, f"models: {exc}")
        return False
    line(True, ("the key is accepted; " if endpoint.get("api_key_secret") else "")
         + f"{len(models)} model(s) listed")
    wanted = model or endpoint.get("model")
    if wanted:
        plain = listed_name(endpoint, wanted)  # (Melious: a routing flavor is the plain model's, routed another way)
        listed = plain in [m["name"] for m in models]
        line(listed, f"model {wanted}" + (" is listed" if listed else " is not listed")
             + (f" (as {plain}, routed {wanted.rpartition(':')[2]})" if listed and plain != wanted else ""))
    elif not models:
        line(False, "the server lists no model; load or pull one first")
    apis = [("claude", "/v1/messages", "the Anthropic Messages API (Claude Code)"),
            ("codex", "/v1/responses", "the OpenAI Responses API (Codex)"),
            ("opencode", "/v1/chat/completions", "the OpenAI Chat Completions API (OpenCode)"),
            ("opencode2", "/v1/chat/completions", "the OpenAI Chat Completions API (OpenCode 2)"),
            ("hermes", "/v1/chat/completions", "the OpenAI Chat Completions API (Hermes)"),
            ("dsh", "/v1/chat/completions", "the OpenAI Chat Completions API (DeepSeek Harness)"),
            ("qwen", "/v1/chat/completions", "the OpenAI Chat Completions API (Qwen Code)"),
            ("goose", "/v1/chat/completions", "the OpenAI Chat Completions API (Goose)"),
            ("openhands", "/v1/chat/completions", "the OpenAI Chat Completions API (OpenHands)"),
            ("nanobot", "/v1/chat/completions", "the OpenAI Chat Completions API (nanobot)"),
            ("letta", "/v1/chat/completions", "the OpenAI Chat Completions API (Letta Code)"),
            ("pi", "/v1/chat/completions", "the OpenAI Chat Completions API (Pi)"),
            ("omp", "/v1/chat/completions", "the OpenAI Chat Completions API (oh-my-pi)"),
            ("vibe", "/v1/chat/completions", "the OpenAI Chat Completions API (Mistral Vibe)"),
            ("zcode", "/v1/chat/completions", "the OpenAI Chat Completions API (ZCode)")]
    found_messages, chat_answer, native_found = False, None, {}
    for name, path, label in apis:
        path = api_path(endpoint, path)
        if agent and agent != name or not agent and name in ("opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode"):  # OpenCode's API
            continue
        answer = probe(client, path)
        required = agent == name
        if answer in ("yes", "no") and name in ("claude", "codex"):
            native_found["messages" if name == "claude" else "responses"] = answer == "yes"
        if answer == "yes":
            found_messages = found_messages or name == "claude"
            line(True, f"{label} at {path}")
        elif answer == "auth":
            line(False, f"{label}: the server refused the key at {path}")
        elif answer == "no":
            hint = {"claude": f" (needs {', '.join(ANTHROPIC_SINCE.values())} or later)",
                    "codex": " (Codex needs it; see sandbox-ai llm --help)"}.get(name, "")
            if name in ("claude", "codex"):  # what this check found counts at once (a server older than its kind's API)
                api = "messages" if name == "claude" else "responses"
                found_now = dict(endpoint, native=[x for x in endpoint.get("native") or () if x != api],
                                 native_not=[*(endpoint.get("native_not") or ()), api])
            translated = translation_text(found_now if name in ("claude", "codex") else endpoint, name)
            if translated and chat_answer is None:
                chat_answer = probe(client, "/v1/chat/completions")
            if translated and chat_answer == "yes":
                line(True, f"{label} is not at {path}; {translated}")
            elif translated and chat_answer == "auth":
                line(False, f"{label}: the server refused the key at /v1/chat/completions, which the translation uses")
            else:
                line(False if required else None, f"no {label} at {path}{hint}")
        else:
            line(False if required else None, f"{label}: {answer}")
    provider_checks(endpoint, client, models, agent, wanted, line)
    for text in evict_notes(endpoint):
        line(None, text)
    if native_found and not endpoint.get("shared_from"):
        # (what the probes found is kept: "auto" then uses the server's own API where it has it)
        with contextlib.suppress(OSError, ValueError):
            remember_native(endpoint["name"], native_found)
            if native_found != {api: api in (endpoint.get("native") or ()) for api in native_found}:
                line(None, "remembered which of these APIs the server has: a start translates for the ones it has "
                           "not and uses its own API for the others (--translate always|never overrides)")
    if agent:
        problem = agent_problem(endpoint, agent)
        if agent == "claude" and found_messages and not anthropic_api(endpoint) and \
                translate_policy(endpoint) != "never":
            # The server has it; the endpoint is only not marked as having it: Claude Code goes through the
            # translation (works), the server's own API is better where it does.
            line(None, f"the server has the Anthropic Messages API, but the endpoint {endpoint['name']} is not marked "
                       f"with it, so Claude Code goes through the API translation; to use the server's own: sandbox-ai "
                       f"llm add {endpoint['name']} --kind {endpoint['kind']} --url {endpoint['url']} --anthropic "
                       "--replace")
        elif problem and agent == "claude" and found_messages:
            line(False, f"the server has the Anthropic Messages API, but the endpoint {endpoint['name']} is not marked "
                        f"with it: add it again with sandbox-ai llm add {endpoint['name']} --kind {endpoint['kind']} "
                        f"--url {endpoint['url']} --anthropic --replace")
        elif problem:
            line(False, problem)
        translated = translation_text(endpoint, agent)
        # (any agent: what the model cannot do is said; a cloud provider's own lines said the tools already)
        for text in missing_features(endpoint, wanted, models) if translated or not provider_of(endpoint) else []:
            line(None, f"{wanted}: {text} (the listing says so); {agent} still runs, and a request that needs it "
                       + ("gets a clear error in its own API's shape" if translated else "gets the server's own error"))
        if translated:
            if not models or not any(m.get("capabilities") for m in models):
                line(None, "the listing says nothing of the models' tool calling, images or reasoning: what a model "
                           "cannot do shows as the server's own error, translated")
            line(None, "streaming is not probed (nothing is generated here): a server that answers a streamed request "
                       "with one document is streamed to the agent by the relay all the same")
    return not failed


# --- the matrix agent x server (docs/guide/llm.md carries it; a test keeps both the same) -----------------------------

AGENT_TITLES = {"claude": "Claude Code", "codex": "Codex", "opencode": "OpenCode", "opencode2": "OpenCode 2",
                "hermes": "Hermes", "dsh": "DeepSeek Harness", "qwen": "Qwen Code", "goose": "Goose",
                "openhands": "OpenHands", "nanobot": "nanobot", "letta": "Letta Code", "pi": "Pi", "omp": "oh-my-pi",
                "vibe": "Mistral Vibe", "zcode": "ZCode"}
# The agents' APIs: the one each agent speaks to a server (Claude Code Anthropic's, Codex OpenAI's Responses API, every
# other one Chat Completions).
AGENT_API = {"claude": "messages", "codex": "responses"}
# The kinds of server the matrix has a column for: (id, label, the endpoint's record). The cloud providers come from
# cloud_providers.py, OpenAI (its Responses API) by its host.
MATRIX_KINDS = (
    ("ollama", "Ollama", {"kind": "ollama", "url": "http://127.0.0.1:11434"}),
    ("lmstudio", "LM Studio", {"kind": "lmstudio", "url": "http://127.0.0.1:1234"}),
    ("llamacpp", "llama.cpp", {"kind": "llamacpp", "url": "http://127.0.0.1:8080"}),
    ("vllm", "vLLM", {"kind": "vllm", "url": "http://127.0.0.1:8000"}),
    ("openai-compatible", "OpenAI-compatible", {"kind": "openai-compatible", "url": "https://gw.example.org"}),
    ("anthropic-gateway", "+ --anthropic", {"kind": "openai-compatible", "url": "https://gw.example.org",
                                            "anthropic": True}),
    ("openai", "OpenAI", {"kind": "openai-compatible", "url": "https://api.openai.com/v1"}))
MATRIX_WORDS = {
    "en": {"agent": "Agent", "speaks": "Speaks", "works": "works", "translated": "translated",
           "chat": "Chat Completions", "messages": "Messages", "responses": "Responses",
           "notes": {"openrouter-claude": "OpenRouter's Anthropic-compatible API is documented for Anthropic's models "
                                           "(anthropic/...) only; a start with another model says so",
                     "openrouter-codex": "OpenRouter offers the Responses API as a beta"}},
    "de": {"agent": "Agent", "speaks": "Spricht", "works": "funktioniert", "translated": "übersetzt",
           "chat": "Chat Completions", "messages": "Messages", "responses": "Responses",
           "notes": {"openrouter-claude": "OpenRouters Anthropic-kompatible API ist nur für Anthropics Modelle "
                                           "(anthropic/...) dokumentiert; ein Start mit einem anderen Modell sagt das",
                     "openrouter-codex": "OpenRouter bietet die Responses-API als Beta an"}}}
MATRIX_NOTE_IDS = {("openrouter", "claude"): "openrouter-claude", ("openrouter", "codex"): "openrouter-codex"}


def matrix_servers():
    """[(id, label, endpoint)] of the columns of the matrix: MATRIX_KINDS and the cloud providers (cloud_providers.py),
    each as a checked endpoint (check_record) - what the start works from."""
    module = providers_module()
    columns = [(name, label, check_record(name.replace("-", "x"), dict(record))) for name, label, record in MATRIX_KINDS]
    for name, entry in module.PROVIDERS.items():
        preset = module.preset(name)
        columns.append((name, entry["label"].split(" (")[0], check_record(name, {
            "kind": preset["kind"], "url": preset["url"], "anthropic": preset["anthropic"]})))
    return columns


def agent_matrix():
    """The matrix agent x server as the code has it: {"servers": [{"id", "label"}], "agents": [{"id", "title", "api",
    "cells": {server id: {"via": "native" | "translation", "note": id of a note or None}}}], "notes": [ids]} - the API
    each agent speaks (AGENT_API) and, per server, whether the server has it (native) or the connection proxy
    translates (translation: the endpoint's policy auto), and the provider's own note for the pair
    (cloud_providers.agent_status). The same code a start works from: translation(), anthropic_api(), native_responses()."""
    servers = matrix_servers()
    module = providers_module()
    agents, used = [], []
    for agent in AGENTS:
        api = AGENT_API.get(agent, "chat")
        cells = {}
        for name, _, found in servers:
            via = "translation" if api != "chat" and translation(found)[api] else "native"
            note = MATRIX_NOTE_IDS.get((name, agent)) if name in module.PROVIDERS and \
                module.agent_status(name, agent)[0] == "note" else None
            if note and note not in used:
                used.append(note)
            cells[name] = {"via": via, "note": note}
        agents.append({"id": agent, "title": AGENT_TITLES[agent], "api": api, "cells": cells})
    return {"servers": [{"id": name, "label": label} for name, label, _ in servers], "agents": agents, "notes": used}


def matrix_markdown(lang="en"):
    """The matrix as the Markdown table of the guide (docs/guide/llm.md, LANG en; docs/guide/de/llm.md, de): one row per
    agent, one column per kind of server, "works" (the server's own API) or "translated" (the connection proxy
    translates), a lettered note where a provider has one, and the notes below."""
    words = MATRIX_WORDS[lang]
    matrix = agent_matrix()
    letters = {note: chr(ord("a") + index) for index, note in enumerate(matrix["notes"])}
    lines = ["| " + " | ".join([words["agent"], words["speaks"], *(s["label"] for s in matrix["servers"])]) + " |",
             "|" + "---|" * (2 + len(matrix["servers"]))]
    for row in matrix["agents"]:
        cells = []
        for server in matrix["servers"]:
            cell = row["cells"][server["id"]]
            cells.append(words["translated" if cell["via"] == "translation" else "works"]
                         + (f" ({letters[cell['note']]})" if cell["note"] else ""))
        lines.append("| " + " | ".join([row["title"], words[row["api"]], *cells]) + " |")
    lines.append("")
    lines += [f"({letters[note]}) {words['notes'][note]}" for note in matrix["notes"]]
    return "\n".join(lines).rstrip("\n") + "\n"


# --- llm status ------------------------------------------------------------------------------------------------

WATCH_MIN = 2


def statuses(name=None, get=None, read=None):
    """[endpoint_status] of the endpoint NAME (ValueError when there is none) or of every endpoint, read at the same
    time (a server that does not answer holds up no other). An endpoint the store cannot use is listed with why."""
    read = read or (lambda found: vpn_status(found, get))
    if name is not None:
        found = [endpoint(name)]
        broken = []
    else:
        store = load_store()
        found, broken = [], []
        for key in sorted(store["endpoints"]):
            try:
                found.append(check_record(key, store["endpoints"][key]))
            except ValueError as exc:
                record = store["endpoints"][key] if isinstance(store["endpoints"][key], dict) else {}
                broken.append({"name": printable(key)[:32], "kind": record["kind"] if isinstance(record.get("kind"), str) and record["kind"] in KINDS
                               else None, "url": None, "reachable": False, "error": f"unusable: {printable(exc)}"[:600],
                               "read_at": now_text(), "models": None, "loaded": None, "usage": {}, "reported_by": [],
                               "not_reported": list(REPORTABLE)})
    if not found:
        return broken
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(found))) as pool:
        read_all = list(pool.map(read, found))
    try:  # (what the answers said of its limits: an extra, never in the way - and no entry's trouble costs another's)
        seen = limits_module().load()
        usage = limits_module().load_defaults_settings()
        warn, show = usage["warn"], usage["show"]
    except Exception:  # noqa: BLE001 - the limits are an extra: listed without them
        seen = None
    for entry in read_all if seen is not None else []:
        with contextlib.suppress(Exception):
            mine = limits_module().accounts(seen, entry.get("name"), strict=True, show=show) if entry.get("name") else []
            if not mine:
                continue
            entry["limits"] = [limits_module().json_safe(  # (NaN and Infinity are no JSON: None)
                {k: account.get(k) for k in ("key", "label", "line", "age", "seen_at", "status", "windows", "credits",
                                             "plan", "probes", "show") if account.get(k) is not None}) for account in mine]
            # (the usage model the apps draw, at the warn share of the setting: the web page has no Python)
            entry["limit_models"] = limits_module().usage_models(mine, time.time(), warn, show)
            entry["limit_warn"] = warn
    return sorted(read_all + broken, key=lambda entry: entry["name"])


def show_status(args, out, get=None, read=None):
    """sandbox-ai llm status [NAME] [--json] [--watch SECONDS]."""
    if args.watch is not None and args.watch < WATCH_MIN:
        raise ValueError(f"--watch: at least {WATCH_MIN} seconds")
    while True:
        found = statuses(args.name, get, read)
        if args.json:
            out(json.dumps(found, separators=(",", ":")) if args.watch else json.dumps(found, indent=2))
        else:
            if args.watch and out is print and sys.stdout.isatty():
                sys.stdout.write("\033[H\033[J")  # each reading in place of the one before
            elif args.watch:
                out(f"--- {now_text()}")
            if not found:
                textout().prose("no LLM endpoints; add one with: sandbox-ai llm add NAME --kind KIND --url URL",
                                out=out)
            for entry in found:
                lines = status_lines(entry) if entry.get("kind") in KINDS else \
                    [printable(f"{entry['name']}: {entry.get('error') or '?'}")]
                for line in lines:
                    for part in textout().fit(line):  # (never wider than the terminal: an error, a long model list)
                        out(part)
        if not args.watch:
            return 0 if all(entry.get("reachable") for entry in found) else 1
        try:
            watch_sleep(args.watch)
        except KeyboardInterrupt:
            return 0


def show_limits(args, out, get=None, http=None):
    """sandbox-ai llm limits [NAME] [--json] [--poll]: the limits seen (limits.py); with --poll first one active poll
    of everything usage_limits allows (the servers named in "poll", the plan logins with their switch, the admin keys):
    from this host, with the key of the server; what could not be asked is said."""
    limits = limits_module()
    # (with --json the only thing on standard output is the JSON: what the poll did goes to standard error)
    say = (lambda text: print(text, file=sys.stderr)) if getattr(args, "json", False) else out
    if args.poll:
        settings = limits.load_defaults_settings()
        wanted = [endpoint(args.name)] if args.name and args.name in settings["poll"] else []
        if not wanted and not args.name:
            wanted = [check_record(n, r) for n, r in sorted(load_store()["endpoints"].items())
                      if n in settings["poll"]]
        secret = get or load_secret_store_module().get
        jobs = limits.jobs_for(settings, wanted, lambda found: secret_values(found, get)[0],
                               ["claude", "codex"], secret)
        if args.name and not wanted and not [j for j in jobs if args.name in (j.provider, j.alias)]:
            # (allowed when asked - No first: its key goes to its provider's usage API from now on - then asked now;
            # dead-end r9 s5a: the defaults line was one to type)
            if args.name in load_store()["endpoints"] and not getattr(args, "json", False) and \
                    fixes_module().choice_asked(f"poll {printable(args.name)}'s usage limits from this host (with its "
                                                "key, now and from now on)") and \
                    fixes_module().run_one(limits.poll_allowed_command(args.name))[0] == 0:
                return show_limits(args, out, get, http)
            say(f"nothing to ask for {printable(args.name)}: allow it first (sandbox-ai defaults set usage_limits "
                "'{\"poll\": [\"NAME\"]}'); a plan login has its own switch (\"subscription\")")
        poller = limits.Poller(jobs, settings["interval"] * 60, lambda events: None, warn=settings["warn"], http=http)
        for job in jobs:
            if args.name and args.name not in (job.provider, job.alias):
                continue
            found = poller.poll(job, force=True)
            state = limits.load()["polls"].get(job.id) or {}
            say(printable(f"{job.id}: " + ("asked" if not state.get("error") else f"not asked: {state['error']}")
                          + (" (unofficial endpoint)" if job.unofficial else "")))
            for text in [e["text"] for e in found or []]:
                say(printable(text))
    return limits.show(args, out)


WATCH_MAX = 86400


def watch_seconds(value):
    """--watch's SECONDS: a finite number of at most a day (inf, 1e400 or nan: refused by the parser, never a
    traceback out of time.sleep - class review R2C-9)."""
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {value!r}") from None
    if not math.isfinite(seconds) or seconds > WATCH_MAX:
        raise argparse.ArgumentTypeError(f"at most {WATCH_MAX} seconds (a day): {value!r}")
    return seconds


def watch_sleep(seconds):
    """The pause between two readings of `llm status --watch`: a function of its own, so that a test replaces this
    pause alone - time.sleep is every thread's (on CI a thread another test had left running took a replaced
    time.sleep's KeyboardInterrupt, and the watch read on without a pause)."""
    time.sleep(seconds)


# --- the command -----------------------------------------------------------------------------------------------

def describe(endpoint):
    """Lines that show an endpoint; secrets by name only."""
    lines = [f"{endpoint['name']}: {KINDS[endpoint['kind']]['label']} at {endpoint['url']}"]
    if endpoint["parsed"]["loopback"]:
        lines.append("  on this host's loopback: Podman only, reached with --allow-host-port "
                     f"{endpoint['parsed']['port']}")
    provider = provider_of(endpoint)
    if provider:
        lines.append(f"  cloud provider: {providers_module().PROVIDERS[provider]['label']} "
                     f"(sandbox-ai llm providers; data: {providers_module().PROVIDERS[provider]['data']})")
    lines.append(f"  key: secret {endpoint['api_key_secret']}" if endpoint["api_key_secret"] else "  key: none")
    lines += [f"  header {header}: secret {secret}" for header, secret in sorted(endpoint["headers"].items())]
    if endpoint["ca"]:
        lines.append(f"  CA: {ca_dir() / endpoint['ca']}")
    if endpoint["vpn"]:
        lines.append(f"  VPN profile: {endpoint['vpn']}")
    if endpoint.get("no_v1"):
        lines.append("  the URL is the OpenAI base itself (--no-v1): the agents add no /v1 to it")
    if endpoint["model"]:
        lines.append(f"  default model: {endpoint['model']}")
    if endpoint["models"]:
        lines.append(f"  models ({endpoint['checked'] or 'listed earlier'}): {', '.join(endpoint['models'][:20])}"
                     + (" ..." if len(endpoint["models"]) > 20 else ""))
    lines.append("  agents: " + ", ".join(a for a in AGENTS if not agent_problem(endpoint, a)))
    if endpoint.get("native"):
        lines.append("  APIs its last check found: " + ", ".join(
            {"messages": "Anthropic Messages", "responses": "OpenAI Responses"}[api] for api in endpoint["native"]))
    if endpoint.get("native_not"):
        lines.append("  APIs its last check did not find: " + ", ".join(
            {"messages": "Anthropic Messages", "responses": "OpenAI Responses"}[api] for api in endpoint["native_not"]))
    for agent in ("claude", "codex"):
        if api_gap(endpoint, agent):  # the same words as a start's WARNING (the start goes on)
            lines.append(f"  {agent}: {'Anthropic Messages' if agent == 'claude' else 'OpenAI Responses'} API not at the "
                         "server and the translation is off (translate never): the agent meets the server's own "
                         "refusal; a start says so and goes on")
        if translation_text(endpoint, agent):
            lines.append(f"  {agent}: via API translation to Chat Completions"
                         + (f" (translate {endpoint['translate']})" if endpoint.get("translate") not in (None, "auto")
                            else ""))
    if endpoint.get("memory_gb"):
        lines.append(f"  memory: {endpoint['memory_gb']} GB (what fits: llm recommend, --use-case)")
    lines += params_lines(endpoint)
    if endpoint["insecure_http"]:
        lines.append("  WARNING: plain http to a public address (--insecure-http)")
    if endpoint.get("shared_from"):
        lines.append(share_module().managed_text(endpoint))
        with contextlib.suppress(OSError, ValueError):  # (whether this host keeps its key: said, never a value)
            missing = share_module().key_here_text(endpoint, share_module().key_here(endpoint))
            if missing:
                lines.append(missing)
    return field_lines([printable(line) for line in lines])


FIELD_LINE = re.compile(r"  ([A-Za-z][\w' .-]{0,25}): (.*)")


def field_lines(lines):
    """LINES of llm show/add laid out: the first (the server) as it is, each "  KEY: value" after it as a field with
    the keys aligned and the value wrapped under itself; a line of its own (no short KEY) under the values."""
    items = []
    for line in lines[1:]:
        found = FIELD_LINE.fullmatch(line)
        items.append((found.group(1), found.group(2)) if found else ("", line.strip()))
    shown = lines[:1]
    textout().fields(items, out=shown.append)
    return shown


def public_view(endpoint):
    """An endpoint as --json shows it (no secret values: there are none in the store)."""
    view = {key: endpoint[key] for key in ("name", "kind", "url", "api_key_secret", "headers", "ca", "vpn", "model",
                                           "anthropic", "insecure_http", "models", "checked")}
    # The parameters as stored, the loop guard as it applies (0: off), the context windows the server reported.
    view.update(params=endpoint.get("params") or {}, forced=endpoint.get("forced") or {},
                loop_guard=loop_config(endpoint), loop_guard_own=endpoint.get("loop_guard") or {},
                contexts=endpoint.get("contexts") or {},
                evict=endpoint.get("evict") or "never", memory_gb=endpoint.get("memory_gb"))
    view["agents"] = [a for a in AGENTS if not agent_problem(endpoint, a)]
    view["translate"] = endpoint.get("translate") or "auto"
    view["native"] = endpoint.get("native") or []  # the APIs `llm check` found at the server (messages, responses)
    view["native_not"] = endpoint.get("native_not") or []  # the ones it did not find
    view["translation"] = translation(endpoint)  # the agents' APIs the proxy translates to Chat Completions
    view["provider"] = provider_of(endpoint)  # openrouter, mistral or melious by the URL's host, else None
    view["gaps"] = {agent: api_gap(endpoint, agent) for agent in ("claude", "codex") if api_gap(endpoint, agent)}
    view["no_v1"] = bool(endpoint.get("no_v1"))  # the URL is the OpenAI base itself (no /v1 added)
    view["shared_from"] = endpoint.get("shared_from")
    if endpoint.get("shared_from"):  # a copy: whether this host keeps the key it names (none, there, missing, locked)
        try:
            view["key_here"] = share_module().key_here(endpoint)
        except (OSError, ValueError):
            view["key_here"] = None
    return view


def detect_offered(found, out=print):
    """After llm detect: each server FOUND that no endpoint names yet (by its URL) asked about once on a terminal -
    "add ollama at http://127.0.0.1:11434 as ollama now (...)? [Y/n]" (--fix: yes) - and added right here, its models
    remembered (register); without a terminal its own line to type, its name and URL filled in. The number added
    (dead-end round R10: "add one with: sandbox-ai llm add NAME --kind KIND --url URL" was a line to fill in)."""
    store = load_store()
    known = {record.get("url") for record in store["endpoints"].values() if isinstance(record, dict)}
    taken, fixes, added = set(store["endpoints"]), fixes_module(), 0
    for entry in found:
        if entry.get("url") in known:
            continue
        name = suggested_name(entry["kind"], entry["host"], taken)
        command = ["sandbox-ai", "llm", "add", name, "--kind", entry["kind"], "--url", entry["url"]]
        if not fixes.step_asked(f"add {entry['kind']} at {entry['url']} as {name}", command):
            out(printable(f"add it with: {fixes.command_text(command)}"))
            continue
        register(name, entry["kind"], entry["url"], out=out, models=entry.get("models"))
        taken.add(name)
        added += 1
    return added


def key_kept_now(error):
    """The secrets the refusal ERROR of an llm command names as not kept ("no secret NAME; keep one with: sandbox-ai
    secrets set NAME" - llm models, check, status, loaded, load, unload, limits), each asked about once on a terminal
    and kept right there (fixes.secret_offered: its value typed, never shown). True: all of them are kept now, the
    command runs once more (dead-end round R10: the line was to type, then the command again)."""
    fixes = fixes_module()
    found = fixes.recognised(error)
    return bool(found) and all(fixes.secret_offered(item["name"], "the LLM server") for item in found)


def replace_asked(name, url):
    """`llm add NAME` while an endpoint NAME is kept: on a terminal asked once - No first, every start that uses it
    then sends its prompts to URL - and replaced (as --replace). True when it is to be replaced; else the refusal
    (dead-end round R19: "remove it first or add --replace" to type, then the command again)."""
    if fixes_module().choice_asked(f"there is an LLM endpoint {printable(name)} already: replace it (every start that "
                                   f"uses it then sends its prompts to {printable(str(url or 'its new address'))})"):
        return True
    raise ValueError(f"there is an LLM endpoint {name} already; remove it first or add --replace")


def fixes_module():
    """fixes.py (the fix plan: a secret that is not kept is asked about and kept on a terminal)."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_fixes_for_llm_cli", HERE / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    return fixes


def add(args, out=print, get=None, offer=None):
    """sandbox-ai llm add: check everything that can be checked offline, copy the CA, then store."""
    if args.name is None:
        raise ValueError("llm add needs a name for the endpoint: sandbox-ai llm add NAME ...")
    if not NAME.fullmatch(args.name):
        raise ValueError(name_refusal(args.name))
    url_given = bool(getattr(args, "url", None))
    provider = apply_provider(args)
    if not args.replace and args.name in load_store()["endpoints"]:
        args.replace = replace_asked(args.name, args.url)
    no_v1 = bool(getattr(args, "no_v1", False))
    previous = (load_store()["endpoints"].get(args.name) or {}) if args.replace else {}
    if not no_v1 and previous.get("no_v1") is True and not provider and \
            isinstance(previous.get("url"), str) and previous["url"].rstrip("/") == args.url.rstrip("/"):
        no_v1 = True  # (a form that knows no --no-v1 changes the endpoint: the flag of the same address stays)
    parsed = parse_url(args.url, keep_v1=no_v1)
    if parsed["note"] and not (provider and not url_given):
        out(f"note: {parsed['note']}")
    store = load_store()
    if args.name in store["endpoints"] and not args.replace:
        raise ValueError(f"there is an LLM endpoint {args.name} already; remove it first or add --replace")
    headers = {}
    for value in args.header_secret:
        header, sep, secret = value.partition("=")
        if not sep or not HEADER.fullmatch(header) or not SECRET.fullmatch(secret):
            raise ValueError(f"--header-secret expects HEADER=SECRET (a header name, a secret's name): "
                             f"{printable(value)!r}")
        if header.lower() in RESERVED_HEADERS:
            raise ValueError(f"--header-secret: the proxy cannot set {header}")
        headers[header] = secret
    record = {"kind": args.kind, "url": parsed["url"], "api_key_secret": args.api_key_secret, "headers": headers,
              "vpn": args.vpn, "model": args.model, "anthropic": args.anthropic, "insecure_http": args.insecure_http,
              "no_v1": no_v1}
    record = {key: value for key, value in record.items() if value not in (None, False, {})}
    problem, unresolved = plain_http_resolved(parsed)
    if unresolved:
        out(f"note: {parsed['host']} does not resolve here now; plain http is checked again at every start "
            "(local addresses only)")
    if problem and not args.insecure_http:
        raise ValueError(problem)
    if args.insecure_http:
        if parsed["scheme"] != "http":
            raise ValueError("--insecure-http is for plain http URLs")
        out("WARNING: plain http to a server outside your local networks: prompts, your code and the key cross "
            "every network on the way unencrypted, and anyone on the path can read or change them.")
    elif parsed["scheme"] == "http" and (args.api_key_secret or headers) and not parsed["loopback"]:
        out("note: plain http: the key crosses your local network unencrypted")
    check_record(args.name, record)  # every field as a start will check it
    if args.anthropic and args.kind != "openai-compatible":
        out(f"note: --anthropic is implied for {KINDS[args.kind]['label']} (since {ANTHROPIC_SINCE[args.kind]})")
    if parsed["loopback"]:
        textout().prose(f"note: on this host's loopback: sandboxes reach it with Podman only (--allow-host-port "
                        f"{parsed['port']}), at 127.0.0.1, so the server must listen there", out=out)
    usual = KINDS[args.kind]["port"]
    if usual and usual != parsed["port"] and not re.match(r"https?://(\[[^]]*\]|[^/:]*):[0-9]", args.url):
        out(f"note: no port given, so {parsed['port']} is used; {KINDS[args.kind]['label']} listens on {usual} "
            "by default")
    get = get or load_secret_store_module().get
    for name in [args.api_key_secret, *headers.values()]:
        # (asked on a terminal and kept right there - OFFER: the tests' - else the note with its command)
        if name and get(name) is None and not (offer or fixes_module().secret_offered)(
                name, f"the LLM server {args.name}"):
            out(f"note: there is no secret {name} yet; keep it with: sandbox-ai secrets set {name}")
    old = store["endpoints"].get(args.name) if isinstance(store["endpoints"].get(args.name), dict) else {}
    if old.get("models") and old.get("url") == record.get("url") and old.get("kind") == record.get("kind"):
        # The same server at the same address: its model list stays until it is read again.
        record["models"], record["checked"] = old["models"], old.get("checked")
    if old.get("native") and old.get("url") == record.get("url") and old.get("kind") == record.get("kind"):
        record["native"] = old["native"]  # (what a check found at that server stays until it checks again)
    if old.get("native_not") and old.get("url") == record.get("url") and old.get("kind") == record.get("kind"):
        record["native_not"] = old["native_not"]
    add_params(args, record, old, out)  # refused here: the stored endpoint and its CA stay as they are
    if isinstance(old.get("shared_from"), str):
        # A copy another machine shares (llm share there): it stays marked as one - its next change there replaces it.
        record["shared_from"] = old["shared_from"]
        out(printable(f"note: {args.name} is managed from {old['shared_from']} (shared from there): its next change "
                      "there replaces this one; to keep one of your own, add it under another name"))
    if args.ca:
        source = Path(args.ca).expanduser()
        try:
            text = source.read_bytes()[:CA_LIMIT + 1]
        except OSError as exc:
            raise ValueError(f"--ca {source}: {exc.strerror}") from None
        if len(text) > CA_LIMIT:
            raise ValueError(f"--ca {source} is larger than {CA_LIMIT >> 10} KiB")
        try:
            text = text.decode("ascii")
        except UnicodeDecodeError:
            raise ValueError(f"--ca {source}: not PEM text") from None
        check_ca(text, source)
        if parsed["scheme"] != "https":
            raise ValueError("--ca is for https URLs")
        # A copy of our own: the agent may be able to change the original later, and the store names only files here.
        write_private(ca_dir() / f"{args.name}.pem", text.encode())
        record["ca"] = f"{args.name}.pem"
    elif old.get("ca") and not args.no_ca:
        # --replace without --ca keeps the CA that is stored: a front end cannot send the file again (the store
        # holds only a copy of it). --no-ca drops it.
        record["ca"] = old["ca"]
    elif args.name in store["endpoints"]:
        (ca_dir() / f"{args.name}.pem").unlink(missing_ok=True)
    store["endpoints"][args.name] = record
    save_store(store)
    kept = check_record(args.name, record)
    for line in describe(kept):
        out(line)
    out(f"Kept in {textout().home_short(str(store_path()))}. Check it with: sandbox-ai llm check {args.name}")
    for line in provider_lines(kept, provider):
        out(line)
    if offer is None:  # (the check it names, asked once on a terminal and run here - audit r2, C26)
        fixes_module().next_offered("check it", ["sandbox-ai", "llm", "check", args.name])
    return 0


def clone(source, name, out=print, api_key_secret=None, model=None):
    """llm clone SOURCE NAME: SOURCE's entry copied under NAME - kind, URL, key secret (by name: one key, two
    entries; API_KEY_SECRET gives the copy its own), headers, VPN, model (MODEL changes it), flags, parameters - with
    a copy of SOURCE's CA. The copy is the user's own (never managed from a host that shared SOURCE). NAME must be
    free: a clone never replaces an entry. 1 with what is wrong; 0 and the copy described."""
    if not isinstance(name, str) or not NAME.fullmatch(name):
        out(printable(f"{name}: a name is letters, digits, - and _ (up to 32, starting with a letter or digit)"))
        return 1
    store = load_store()
    record = store["endpoints"].get(source) if isinstance(source, str) else None
    if not isinstance(record, dict):
        out(printable(f"{source}: no such LLM endpoint (sandbox-ai llm list)"))
        return 1
    if name in store["endpoints"]:
        out(printable(f"{name} is in use: a clone never replaces an entry (choose another name, or llm remove {name})"))
        return 1
    copied = json.loads(json.dumps(record))  # (a deep copy: nothing shared with the source)
    copied.pop("shared_from", None)
    if api_key_secret is not None:
        copied["api_key_secret"] = api_key_secret
    if model is not None:
        copied["model"] = model
    ca_text = None
    if copied.get("ca"):
        ca_text = read_private(ca_dir() / copied["ca"], CA_LIMIT, f"The CA of LLM endpoint {source}")
        copied["ca"] = f"{name}.pem"
    try:
        kept = check_record(name, copied)
    except ValueError as exc:
        out(printable(str(exc)))
        return 1
    if ca_text is not None:
        write_private(ca_dir() / copied["ca"], ca_text)
    store["endpoints"][name] = copied
    save_store(store)
    out(printable(f"{name}: a copy of {source}"))
    for line in describe(kept):
        out(line)
    if kept["api_key_secret"] and kept["api_key_secret"] == record.get("api_key_secret"):
        out(printable(f"note: {name} and {source} use the same key ({kept['api_key_secret']}); a key of its own: "
                      f"sandbox-ai llm add {name} --replace --api-key-secret SECRET (the others kept)"))
    out(f"Kept in {textout().home_short(str(store_path()))}. Check it with: sandbox-ai llm check {name}")
    fixes_module().next_offered("check it", ["sandbox-ai", "llm", "check", name])  # (asked once on a terminal)
    return 0


def apply_provider(args):
    """llm add --provider NAME: ARGS get the preset's kind, URL (--url wins), Anthropic marking and key secret
    (--api-key-secret wins); the provider's id, or None without --provider. ValueError for what does not fit the
    provider; without --provider --kind and --url are required."""
    provider = getattr(args, "provider", None)
    if not provider:
        if not args.kind or not args.url:
            raise ValueError("llm add needs --kind and --url (or --provider openrouter|mistral|melious: "
                             "sandbox-ai llm providers)")
        return None
    module = providers_module()
    if args.kind not in (None, "openai-compatible"):
        raise ValueError(f"--provider {provider} is an OpenAI-compatible service: --kind {args.kind} does not fit "
                         "(drop --kind)")
    preset = module.preset(provider, args.url, args.api_key_secret)
    if args.anthropic and not preset["anthropic"]:
        raise ValueError(f"{provider} has no Anthropic API (Claude Code works with it through the connection proxy's "
                         "API translation: drop --anthropic)")
    args.kind, args.url = preset["kind"], preset["url"]
    args.api_key_secret = preset["api_key_secret"]
    args.anthropic = bool(args.anthropic or preset["anthropic"])
    return provider


def provider_lines(endpoint, provider=None):
    """What `llm add` says after a cloud provider's endpoint was kept: its models, a start per agent style, what to
    know of the data, and where Claude Code cannot go."""
    provider = provider or provider_of(endpoint)
    if not provider:
        return []
    module = providers_module()
    entry = module.PROVIDERS[provider]
    name, model = endpoint["name"], endpoint.get("model") or entry["example_model"]
    lines = [f"{entry['label']}: models: sandbox-ai llm models {name}; "
             f"check one: sandbox-ai llm check {name} --agent opencode --model {model}",
             f"  start: sandbox-ai opencode --llm {name}:{model} --no-provider-defaults",
             f"  data: {entry['data']}"]
    lines.insert(2, f"  Claude Code: sandbox-ai claude --llm {name}:{model} --no-provider-defaults"
                 + ("" if anthropic_api(endpoint) else "   (via API translation: no Anthropic Messages API)"))
    if not native_responses(endpoint):
        lines.insert(3, f"  Codex: sandbox-ai codex --llm {name}:{model} --no-provider-defaults   (via API translation: "
                        "no Responses API)")
    return lines


def add_params(args, record, old, out):
    """llm add: --param/--force-param (every model's) and --loop-guard into RECORD; with --replace the parameters and
    the loop guard stored (OLD) are kept, those the (new) kind does not take dropped with a note."""
    kind, params, forced = record["kind"], {}, {}
    for scope, values in (old.get("params") or {}).items() if isinstance(old.get("params"), dict) else ():
        if not isinstance(values, dict):
            continue
        kept = {}
        for key, value in values.items():
            try:
                kept[key] = param_value(kind, key, value)
            except ValueError:
                out(f"note: {printable(key)} of {printable(scope)} dropped: {KINDS[kind]['label']} does not take it")
        if kept:
            params[scope] = kept
            strong = (old.get("forced") or {}).get(scope) if isinstance(old.get("forced"), dict) else None
            forced[scope] = [k for k in strong or [] if k in kept]
    every, strong = params.get("*", {}), set(forced.get("*", []))
    for text, force in [(t, False) for t in getattr(args, "param", None) or []] + \
            [(t, True) for t in getattr(args, "force_param", None) or []]:
        key, value = parse_param(kind, text, "--force-param" if force else "--param")
        every[key] = value
        (strong.add if force else strong.discard)(key)
    if every:
        params["*"], forced["*"] = every, [key for key in every if key in strong]
    params = {scope: values for scope, values in params.items() if values}
    forced = {scope: keys for scope, keys in forced.items() if keys and scope in params}
    if params:
        record["params"] = params
    if forced:
        record["forced"] = forced
    kept = old.get("loop_guard") if isinstance(old.get("loop_guard"), dict) else {}
    guard = parse_loop(getattr(args, "loop_guard", None) or [], into=kept)
    if guard:
        record["loop_guard"] = guard
    evict = getattr(args, "evict", None) or old.get("evict")
    if evict == "allow":
        record["evict"] = "allow"
    translate = getattr(args, "translate", None) or old.get("translate")
    if translate in ("always", "never"):
        record["translate"] = translate
    memory = getattr(args, "memory", None)
    if memory is not None and memory != 0 and memory_value(memory) is None:
        raise ValueError(f"--memory: the server's memory in GB, 1 to {MEMORY_MAX_GB}")
    memory = memory_value(memory) if memory else None if memory == 0 else memory_value(old.get("memory_gb"))
    if memory:
        record["memory_gb"] = memory


def param_options(parser, every=False):
    """--param, --force-param and --loop-guard of llm add and llm set."""
    scope = "every model's" if every else "of the model (--model; every model without)"
    parser.add_argument("-p", "--param", action="append", default=[], metavar="KEY=VALUE",
                        help=f"a sampling parameter {scope}, set where the agent's request has none (sandbox-ai llm "
                             "params lists them; max_tokens is a ceiling); repeatable")
    parser.add_argument("-F", "--force-param", action="append", default=[], metavar="KEY=VALUE",
                        help="the same, but in place of the agent's own value too; repeatable")
    parser.add_argument("-g", "--loop-guard", action="append", default=[], metavar="on|off|LAYER=VALUE",
                        help="the loop guard of this server: on or off as a whole, or one layer (steps, compaction, "
                             "instructions, sampling, context, warn, block, failures, text, watchdog_requests, "
                             "watchdog_minutes; LAYER=default: as your defaults say); repeatable")
    parser.add_argument("-e", "--evict", choices=EVICT,
                        help="never (the default): a start keeps the other models of the server loaded where the "
                             "server lets it (LM Studio: the model is loaded explicitly, which Auto-Evict leaves "
                             "alone); allow: the server's own loading and unloading")
    parser.add_argument("-T", "--translate", choices=TRANSLATE,
                        help="auto (the default): the connection proxy translates Claude Code's Anthropic Messages API "
                             "and Codex's Responses API to Chat Completions where the server has no such API of its "
                             "own (Mistral, a plain OpenAI-compatible server), and passes them as they are where it "
                             "has; always: translate even then (a server whose own API works badly); never: never "
                             "(Claude Code and Codex then meet the server's own refusal where it lacks their API: the start "
                             "says so and goes on)")
    parser.add_argument("-M", "--memory", type=float, metavar="GB",
                        help="the server's memory in GB (its RAM, or the GPU's VRAM), for what fits it: llm recommend "
                             "and --use-case (a server on this host's loopback: this host's own); 0 forgets it")


def textout():
    """textout.py beside this file (tables, aligned fields, state colours; colour only for a terminal): the one copy
    of this process."""
    loaded = sys.modules.get("sandbox_ai_textout")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout", HERE / "textout.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_textout", made)
    return loaded


def show_profiles(args, out=print):
    """sandbox-ai llm profiles [MODEL] [--agent AGENT] [--json]: every family's profiles (its settings for every
    harness as "*"), or MODEL's; the settings a start applies under yours, the status and the evidence; for MODEL
    also what we know of each pair: works (✓), does not work (✗), not known yet (?)."""
    if args.model is not None and not MODEL_NAME.fullmatch(args.model):
        raise ValueError(f"not a model name: {printable(args.model)!r}")
    table = profile_table()
    if table is None:
        raise ValueError("the model profiles (model_profiles.json beside sandbox-ai) cannot be read")
    module = profiles_module()
    rows = module.rows(table, args.model, args.agent)
    # the traffic light of each family MODEL names: the harnesses it is green, yellow, red in
    support = None if args.model is None else \
        [module.family_support(family, args.model, table) for family in module.families_of(args.model, table)]
    # the MCP tools MODEL copes with (its class's budget: a start with more says so), None: no class known
    budget = module.tool_budget(args.model, table) if args.model and hasattr(module, "tool_budget") else None
    if args.json:
        out(json.dumps({"schema": table["schema"], "profiles": rows, "support": support,
                        **({"tool_budget": budget} if args.model else {})}, indent=2))
        return 0
    for found in support or []:
        for part in textout().wrap(printable(f"{found['label']}: {found['symbol']} {found['text']}"), textout().width()):
            out(part)
    if budget is not None:
        how = f"{budget['params']}B, from its name" if budget["from"] == "name" else f"its family {budget['family']}"
        budget_line = printable(f"MCP tools: about {budget['tools']} at most (a {budget['class']} model: {how}; a "
                                f"start with more says so) - {budget['evidence']}")
    if not rows:
        out(printable(f"no profile for {args.model}: nothing is known about this model (no family of the research "
                      "matches it); the agents' and the server's own settings apply" if args.model else "no profiles"))
        if budget is not None:
            out(budget_line)
        return 0
    if args.model and len({row["family"] for row in rows}) > 1:
        names = ", ".join(dict.fromkeys(row["family"] for row in rows))
        out(printable(f"{args.model} names several families ({names}): give a family's id to see just that one"))
    family_wide = {}  # the family's own warnings (its "*" row): not repeated under each of its pairs
    t, cells, under = textout(), [], []
    for row in rows:
        every = row["agent"] == "*"
        status = "every agent" if every and row["status"] == module.UNTESTED else \
            "no data yet" if row["status"] == module.UNTESTED else row["status"]  # (the id: never shown)
        symbol = " " if status == "every agent" else row.get("symbol", " ")  # the traffic light's shape
        cells.append([printable(row["name"]), f"{symbol} {t.state(status)}" if symbol.strip() else t.state(status),
                      printable(module.values_text(module.settings(row)) or "-")])
        if every:
            family_wide[row["family"]] = set(row["warnings"])
        details = [row["reason"] if every else row["evidence"],
                   *(text for text in row["warnings"] if text not in family_wide.get(row["family"], ()) or every)]
        if args.model:
            details += [f"reasoning: {row['reasoning']}" if row["reasoning"] else None, *row["notes"],
                        *(f"sandbox-ai sets itself: {text}" for text in row["builtin"])]
            if not row["pair"]:
                details.append("no data yet for this pair: the model's settings for every agent apply")
        lines = [(4, line) for line in filter(None, details)]
        known = module.knowledge_lines(row) if args.model and hasattr(module, "knowledge_lines") else []
        if known:  # what we know of one model: works (✓), does not work (✗), not known yet (?)
            lines += [(4, "what we know:")] + [(6, line) for line in known]
        under.append(lines)
    # One table (a row per pair, its columns aligned), each row's evidence and notes under it, wrapped
    laid = []
    t.table(["PROFILE", "STATUS", "SETTINGS"], cells, out=laid.append, indent=0)
    out(laid[0])
    index = -1
    for line in laid[1:] + [None]:
        if line is None or not line.startswith(" "):  # (a row's first line; its wrapped rest starts with spaces)
            for indent, text in under[index] if index >= 0 else ():
                for part in t.wrap(printable(text), max(20, t.width() - indent)):
                    out(" " * indent + part)
            index += 1
        if line is not None:
            out(line)
    if budget is not None:
        out(budget_line)
    for part in textout().wrap("A start with --llm NAME:MODEL applies its profile under your own values (llm set, "
                               "--llm-param, --env); --no-llm-profile switches it off.", textout().width()):
        out(part)
    return 0


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def main(argv, out=print, get=None, again=True):
    parser = argparse.ArgumentParser(prog="sandbox-ai llm", description=__doc__.split("\n\n")[0],
                                     formatter_class=help_style,
                                     epilog="\n\n".join(__doc__.split("\n\n")[1:5]))
    commands = parser.add_subparsers(dest="command", required=True)
    adding = commands.add_parser("add", help="add (or with --replace change) an endpoint")
    adding.add_argument("name", nargs="?", help="the endpoint's name (not with --provider list)")
    adding.add_argument("-k", "--kind", choices=list(KINDS), help="the kind of server (required without --provider)")
    adding.add_argument("-u", "--url", help="http(s)://HOST[:PORT][/PREFIX], the server's root (required without "
                                            "--provider; with it, a URL of the provider's other API)")
    adding.add_argument("-P", "--provider", choices=[*providers_module().PROVIDERS, "list"], metavar="PROVIDER",
                        help="a cloud provider's preset: openrouter, mistral or melious fill the kind, the URL, the "
                             "Anthropic API (where it has one) and the key's secret name (OPENROUTER_API_KEY, "
                             "MISTRAL_API_KEY, MELIOUS_API_KEY; --api-key-secret changes it); list shows them "
                             "(sandbox-ai llm providers)")
    adding.add_argument("-s", "--api-key-secret", metavar="SECRET",
                        help="the secret (sandbox-ai secrets) holding the API key; the proxy sends it as a Bearer "
                             "token (or in x-api-key, where the agent puts its key)")
    adding.add_argument("-H", "--header-secret", action="append", default=[], metavar="HEADER=SECRET",
                        help="a header the proxy adds with the value of SECRET, e.g. for a gateway; repeatable")
    adding.add_argument("-c", "--ca", metavar="FILE", help="PEM CA that signed the server's certificate (copied)")
    adding.add_argument("-v", "--vpn", metavar="PROFILE", help="the VPN profile the server is reached through")
    adding.add_argument("-m", "--model", help="the model a start uses when --llm names none")
    adding.add_argument("-a", "--anthropic", action="store_true",
                        help="openai-compatible: the server also offers the Anthropic Messages API (Claude Code)")
    adding.add_argument("--no-v1", action="store_true",
                        help="the URL is the OpenAI-compatible base itself and the agents add no /v1 to it "
                             "(Gemini: https://generativelanguage.googleapis.com/v1beta/openai); a later --replace of the same "
                             "URL keeps it, a form that knows no --no-v1 changes the endpoint all the same")
    adding.add_argument("-i", "--insecure-http", action="store_true",
                        help="allow plain http to an address outside your local networks (unencrypted)")
    adding.add_argument("-r", "--replace", action="store_true", help="replace an endpoint of the same name")
    adding.add_argument("--no-ca", action="store_true", help="with --replace: drop the CA it has (without --ca the "
                                                             "stored one is kept)")
    param_options(adding, every=True)
    setting = commands.add_parser("set", help="sampling parameters of a model and the loop guard",
                                         description="Sampling parameters of a model (every model without --model) "
                                                     "and the loop guard.")
    setting.add_argument("name")
    setting.add_argument("-m", "--model", help="the model whose parameters change (default: every model's)")
    param_options(setting)
    setting.add_argument("-U", "--unset", action="append", default=[], metavar="KEY",
                         help="drop a parameter of the model (or of every model); repeatable")
    setting.add_argument("-R", "--reset", action="store_true",
                         help="drop all parameters of the model (or of every model) before the others apply")
    catalogue = commands.add_parser("params", help="the sampling parameters, their ranges and the servers taking them",
                                              description="The sampling parameters, their ranges and the servers "
                                                          "that take them.")
    catalogue.add_argument("name", nargs="?", help="a server's name: the parameters its kind takes")
    catalogue.add_argument("-k", "--kind", choices=list(KINDS), help="the kind of server")
    catalogue.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    profiling = commands.add_parser("profiles", help="the model x harness profiles a start applies under your values",
                                                description="The model x harness profiles a start applies under "
                                                            "your own values (the local-model research's settings "
                                                            "and status, with its traffic light: ✓ verified, ~ partly "
                                                            "working, ✗ does not work); for MODEL first the agents "
                                                            "it is verified, partly working and not working in.")
    profiling.add_argument("model", nargs="?", help="a model's name: its profile (in every harness, or --agent's) "
                                                    "and what we know of it: what works, what does not, what "
                                                    "has no data yet")
    profiling.add_argument("-a", "--agent", choices=list(AGENTS), metavar="AGENT", help="only for this agent: " + ", ".join(AGENTS))
    profiling.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    recommending = commands.add_parser(
        "recommend", help="the best measured model and harness per use case, from the models your servers have",
        description="The best measured model and harness per use case of the local-model research (model_usecases.json:"
                    " coding, sandbox behaviour, web research, code review ...), chosen from the models your LLM "
                    "servers have now - what is loaded, what fits their memory (llm set NAME --memory GB; a server on "
                    "this host's loopback: this host's) - else the nearest, with why, the evidence, the settings and "
                    "the command that starts it; a use case with no data yet says so. One use case (USE_CASE or "
                    "--use-case) also lists every model of your servers as a pair - model x its best harness -, "
                    "best first: the table's, then those not measured for it, then those it marks unsafe (with the "
                    "reason: never chosen on their own); with --agent, where it is not the pair's harness, what is "
                    "known of the model in it.")
    recommending.add_argument("use_case_word", nargs="?", metavar="USE_CASE",
                              help="only this use case, in detail, with the pairs (model x harness) of the models "
                                   "your servers have, best first (the same as --use-case)")
    recommending.add_argument("-u", "--use-case", metavar="NAME", help="only this use case, in detail (default: every "
                                                                       "use case, one line each)")
    recommending.add_argument("-s", "--server", "--llm", dest="server", metavar="NAME",
                              help="only this LLM server (default: every one); --llm NAME is the same")
    recommending.add_argument("-a", "--agent", choices=list(AGENTS), metavar="AGENT",
                              help="for this agent: the choices measured in it first (" + ", ".join(AGENTS) + ")")
    recommending.add_argument("-H", "--host", metavar="HOST", help="on a host of sandbox-ai hosts (over SSH)")
    recommending.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    cloud = commands.add_parser("providers", help="the cloud providers llm add --provider knows",
                                description="The cloud model providers with presets (OpenRouter, Mistral, Melious): "
                                            "their APIs, the key's secret name, what each agent can do with them, and "
                                            "what to know of your data there.")
    cloud.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    listing = commands.add_parser("list", help="the endpoints")
    listing.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    showing = commands.add_parser("show", help="one endpoint")
    showing.add_argument("name")
    showing.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    commands.add_parser("remove", help="forget an endpoint (its secrets stay in sandbox-ai secrets)").add_argument("name")
    cloning = commands.add_parser("clone", help="copy an endpoint under a new name (key secret, settings, CA)",
                                  description="Copy an endpoint under a new name: its key secret by name, its settings, "
                                              "a copy of its CA. Change the copy with llm add NEW --replace or llm set.")
    cloning.add_argument("source", help="the endpoint to copy")
    cloning.add_argument("name", help="the new endpoint's name (not in use)")
    cloning.add_argument("-s", "--api-key-secret", metavar="SECRET",
                         help="the copy's own key secret (default: the same secret as SOURCE)")
    cloning.add_argument("-m", "--model", help="the copy's default model (default: SOURCE's)")
    sharing = commands.add_parser(
        "share", help="copy an endpoint to every host of sandbox-ai hosts and keep it in sync",
        description="Copy the endpoint to every host of sandbox-ai hosts (a host added later too) and keep the copies "
                    "in sync with it: a session there reaches the server directly, and each host checks that it can. "
                    "Nothing secret is copied; the key (the secrets the endpoint names) goes only to the hosts named "
                    "with --key-to, over SSH into that host's secret store. Run again, it sends the keys again (after "
                    "a new value of theirs here).")
    sharing.add_argument("name")
    keying = sharing.add_mutually_exclusive_group()
    keying.add_argument("-K", "--key-to", metavar="HOST,...",
                        help="the hosts that get the key as well (comma-separated; default: as before, none at first); "
                             "a host left out has the key sent there deleted")
    keying.add_argument("--no-key", action="store_true", help="no host gets the key (those sent are deleted)")
    commands.add_parser("unshare", help="remove the copies of a shared endpoint (and the keys sent) from the hosts",
                        description="Remove the copies of the endpoint from every host it was shared with, and the "
                                    "keys sent there; the endpoint here stays.").add_argument("name")
    syncing = commands.add_parser("sync", help="copy the shared endpoints again where a copy is missing or old",
                                  description="Copy each shared endpoint (or NAME) to every host again where its copy "
                                              "is missing or out of date - a host that did not answer, too - and "
                                              "check from each host whether the server is reachable there.")
    syncing.add_argument("name", nargs="?")
    receiving = commands.add_parser(  # llm share's step on the other host, over SSH (not for a human: not listed)
        "receive", help=argparse.SUPPRESS,
        description="The step of llm share on the host a server is shared with: keeps the copy of the entry on standard "
                    "input (JSON), never in place of an LLM server of this host's own; one JSON object answers.")
    receiving.add_argument("--from", dest="origin", required=True, metavar="MACHINE",
                           help="the machine that shares the server (the copy is marked as managed from there)")
    target = receiving.add_mutually_exclusive_group()
    target.add_argument("--remove", metavar="NAME", help="remove the copy NAME shared from MACHINE instead")
    target.add_argument("--check", metavar="NAME",
                        help="check whether the server of the copy NAME is reachable from this host instead")
    target.add_argument("--free-port", action="store_true",
                        help="name a free port of this host's loopback (for a tunnel) instead")
    receiving.add_argument("--via", type=int, metavar="PORT",
                           help="with --check: as if the server were at 127.0.0.1:PORT here (the end of a tunnel)")
    tunnelling = commands.add_parser(
        "tunnel", help="reach a shared server a host cannot reach through a tunnel from this machine",
        description="A server shared with the hosts (llm share) that HOST cannot reach but this machine can: say so "
                    "(--check), or open an SSH tunnel to it - after the question, or --yes - and hold it until "
                    "SIGTERM, ^C or the end of the run RUN. It is bound to 127.0.0.1 on HOST; start there with "
                    "--llm-via PORT (hosts run HOST --llm-tunnel yes does all of it).")
    tunnelling.add_argument("name")
    tunnelling.add_argument("host", help="a host of sandbox-ai hosts")
    tunnelling.add_argument("--check", action="store_true", help="only say what is offered (direct, possible, ...)")
    tunnelling.add_argument("-y", "--yes", action="store_true", help="answer the question: yes")
    tunnelling.add_argument("--run", metavar="RUN", help="the start (its name) the tunnel is for: it ends with it")
    tunnelling.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    tunnels = commands.add_parser("tunnels", help="the tunnels open now, and close them")
    tunnels.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    closing = tunnels.add_mutually_exclusive_group()
    closing.add_argument("--close", metavar="ID", help="close this tunnel")
    closing.add_argument("--close-all", action="store_true", help="close every tunnel")
    models = commands.add_parser("models", help="the models the server offers now, each with its traffic light",
                                 description="The models the server offers now. SUPPORT is the traffic light of "
                                             "sandbox-ai's local-model research (model_profiles.json): green ✓ "
                                             "verified, yellow ~ partly working, red ✗ does not work, grey ? no "
                                             "data yet (only measured agents have a colour), with the agents of the "
                                             "model's best colour; --json has the "
                                             "details per agent (\"support\": what worked and failed, the "
                                             "recommended settings, the speed, the round and its date).")
    models.add_argument("name")
    models.add_argument("-s", "--sort", choices=["name", "size", "loaded"], default="loaded", help="the order of the models: name, size or loaded (default: loaded)")
    models.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    watching = commands.add_parser("status", help="what the server has loaded and uses now",
                                             description="What the server has loaded and uses now (VRAM/RAM, KV "
                                                         "cache, requests), as its API reports it; every server "
                                                         "without NAME.")
    watching.add_argument("name", nargs="?")
    watching.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    watching.add_argument("-w", "--watch", type=watch_seconds, metavar="SECONDS",
                          help=f"read again every SECONDS (at least {WATCH_MIN}) until Ctrl-C; with --json one line "
                               "per reading")
    limiting = commands.add_parser(
        "limits", help="how much of its limit the account or API key in use has left",
        description="The limits the accounts and API keys in use have left, as the connection proxy read them out of the "
                    "answers' headers (a plan's 5 h and weekly windows, a key's per-minute buckets), and what an "
                    "active poll you allowed found (OpenRouter's key, OpenCode Go, DeepSeek, Melious; a Claude or "
                    "ChatGPT plan only with its own switch in your default usage_limits). Every account without NAME.")
    limiting.add_argument("name", nargs="?", help="an LLM server's name or a provider (anthropic, openai ...)")
    limiting.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    limiting.add_argument("-p", "--poll", action="store_true",
                          help="ask the providers you allowed (usage_limits poll, subscription, admin) now, whether "
                               "or not a run is using them, then show")
    detecting = commands.add_parser("detect", help="look for servers on this host and at the addresses given",
                                              description="Look for servers on this host and at the addresses "
                                                          "given (read-only model listings, short timeouts).")
    detecting.add_argument("-A", "--address", action="append", default=[], metavar="IP",
                           help="a further address to look at (this host's loopback always; its LAN address "
                                "and other machines only when named); repeatable")
    detecting.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    loaded = commands.add_parser("loaded", help="the models the server has loaded now",
                                           description="The models the server has loaded now: instances, context, "
                                                       "memory, JIT or explicit, the running sandboxes using them.")
    loaded.add_argument("name")
    loaded.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    loading = commands.add_parser("load", help="load a model explicitly (it stays until unloaded)",
                                          description="Load a model explicitly (it stays until unloaded); a JIT "
                                                      "instance (LM Studio) is replaced, never held twice.")
    loading.add_argument("name")
    loading.add_argument("model")
    loading.add_argument("-c", "--context", type=int, metavar="TOKENS",
                         help="the context it is loaded with (default: num_ctx of its parameters, llm set; "
                              "LM Studio and Ollama)")
    loading.add_argument("-t", "--ttl", type=int, metavar="SECONDS",
                         help="Ollama: unloaded after SECONDS idle (default: stays until unloaded)")
    loading.add_argument("-f", "--force", action="store_true",
                         help="reload a model a running sandbox uses all the same")
    loading.add_argument("--pull", action="store_true",
                         help="Ollama: pull a model the server has not first (a download, on the server)")
    unloading = commands.add_parser("unload", help="unload a model or one instance of it",
                                              description="Unload a model (every instance of it) or one instance; "
                                                          "refused while a running sandbox uses it, unless "
                                                          "--force.")
    unloading.add_argument("name")
    unloading.add_argument("model", metavar="MODEL|INSTANCE")
    unloading.add_argument("-f", "--force", action="store_true",
                           help="unload it although a running sandbox uses it")
    checking = commands.add_parser("check", help="reachability, TLS, key, models and the agents' APIs")
    checking.add_argument("name")
    checking.add_argument("-a", "--agent", choices=list(AGENTS), metavar="AGENT", help="only for this agent: " + ", ".join(AGENTS))
    checking.add_argument("-m", "--model", help="check this model (default: the server's first)")
    traffic = load_traffic_module()
    commands.add_parser("traffic", help="what an agent and its model exchanged, request by request",
                        parents=[traffic.parser(add_help=False)], formatter_class=argparse.RawDescriptionHelpFormatter,
                        description=traffic.__doc__.split("\n\n")[0])
    args = parser.parse_args(argv)
    if args.command == "traffic":
        return traffic.main(argv[1:])
    try:
        if args.command == "receive":  # (on the host a server is shared with: never a sync of its own from here)
            return share_module().receive(args.origin, remove=args.remove, check=args.check, out=out, via=args.via,
                                          free_port=args.free_port)
        if args.command == "tunnels":
            return tunnel_module().tunnels(out, as_json=args.json, close_id=args.close, close_all=args.close_all)
        if args.command == "tunnel":
            return tunnel_module().command(args.name, args.host, check=args.check, yes=args.yes, run=args.run,
                                           as_json=args.json, out=out)
        if args.command not in ("share", "unshare", "sync"):
            # A host that did not answer at the last copy (or a change not copied yet): tried again now when it is due.
            share_module().pending(out, err=(lambda line: print(line, file=sys.stderr))
                                   if getattr(args, "json", False) else None)
        if args.command == "share":
            key_to = None if args.key_to is None else [h.strip() for h in args.key_to.split(",") if h.strip()]
            return share_module().share(args.name, key_to=key_to, no_key=args.no_key, out=out)
        if args.command == "unshare":
            endpoint(args.name)  # its refusal names the known ones
            return share_module().unshare(args.name, out=out)
        if args.command == "sync":
            if args.name is not None:
                endpoint(args.name)
            return share_module().sync_now(args.name, out=out)
        if args.command == "providers" or (args.command == "add" and args.provider == "list"):
            if getattr(args, "json", False):
                out(json.dumps(providers_module().views(), indent=2))
            else:
                for line in providers_module().table_lines(textout()):
                    out(line)
            return 0
        if args.command == "add":
            with settings_lock(store_path()):  # from reading the store to writing it back (and the CA)
                status = add(args, out, get)
            share_module().changed(args.name, out)  # shared: the change copied to the hosts now
            return status
        if args.command == "set":
            status = set_params(args, out)
            share_module().changed(args.name, out)
            return status
        if args.command == "params":
            server = endpoint(args.name) if args.name else None  # `llm params lms`: the kind of server lms
            if server is not None and args.kind and args.kind != server["kind"]:
                raise ValueError(f"{args.name} is {server['kind']}, not {args.kind}")
            found = params_catalogue(server["kind"] if server is not None else args.kind)
            if args.json:
                out(json.dumps(found, indent=2))
                return 0
            textout().table(["PARAMETER", "RANGE", "WHAT, AND WHERE IT IS SENT"], [
                [entry["name"], "true|false" if entry["type"] == "bool" else f"{entry['min']}..{entry['max']}",
                 f"{entry['help']}; sent: " + "; ".join(f"{KINDS[k]['label']}: {where_sent(k, entry['name'], apis)}"
                                                       for k, apis in entry["sent"].items())]
                for entry in found], out=out, indent=0)
            kind = server["kind"] if server is not None else args.kind
            only = server_only(kind) if kind else []
            if only:
                out("")
                textout().section("set on the server only", out=out)
                textout().table(["SETTING", "WHERE"], [[item["setting"], item["where"]] for item in only], out=out)
            if server is not None:
                out(f"\n{args.name}'s own values: sandbox-ai llm set {args.name} --param KEY=VALUE [--model MODEL]")
                out(f"shown by: sandbox-ai llm show {args.name}")
            return 0
        if args.command == "profiles":
            return show_profiles(args, out)
        if args.command == "recommend":
            return recommend(args, argv, out, get)
        if args.command == "list":
            store = load_store()
            endpoints = []
            for name in sorted(store["endpoints"]):
                try:
                    endpoints.append(check_record(name, store["endpoints"][name]))
                except ValueError as exc:  # with --json on stderr: stdout stays one JSON array
                    note = printable(f"{name}: unusable ({exc})")
                    if args.json:
                        print(note, file=sys.stderr)
                    else:
                        out(note)
            sharing = share_module()
            shares = sharing.shown_shares(lambda line: print(line, file=sys.stderr))
            if args.json:
                out(json.dumps([dict(public_view(e), shared=sharing.view(e, shares) if shares else None)
                                for e in endpoints], indent=2))
            if endpoints and not args.json:
                t, details = textout(), []
                every = len(AGENTS)
                rows = []
                for e in endpoints:
                    agents = [a for a in AGENTS if not agent_problem(e, a)]
                    rows.append([e["name"], e["kind"], e["url"] + (f" (vpn {e['vpn']})" if e["vpn"] else ""),
                                 e["api_key_secret"] or "-", e["model"] or "-",
                                 f"all {every}" if len(agents) == every else ", ".join(agents) or t.state("none")])
                    lines = []
                    if e.get("shared_from"):
                        lines.append(f"  shared from {e['shared_from']}")
                        with contextlib.suppress(OSError, ValueError):
                            missing = sharing.key_here_text(e, sharing.key_here(e))
                            if missing:
                                lines.append(missing)
                    if shares and e["name"] in shares["shares"]:
                        lines += sharing.host_lines(e["name"], e, shares["shares"][e["name"]])
                    if lines:
                        details.append((e["name"], lines))
                t.table(["NAME", "KIND", "URL", "KEY", "MODEL", "AGENTS"], [[printable(c) for c in row[:5]] + row[5:]
                                                                          for row in rows], out=out, indent=0)
                for name, lines in details:  # a shared server: whom its key goes to, one line per host
                    out("")
                    t.section(printable(name), out=out)
                    for line in lines:
                        out(printable(line))
            if not endpoints and not args.json:
                out("no LLM endpoints; add one with: sandbox-ai llm add NAME --kind KIND --url URL")
            return 0
        if args.command == "show":
            found = endpoint(args.name)
            sharing = share_module()
            shares = sharing.shown_shares(lambda line: print(line, file=sys.stderr))
            if args.json:
                out(json.dumps(dict(public_view(found), shared=sharing.view(found, shares) if shares else None),
                               indent=2))
                return 0
            for line in describe(found):
                out(line)
            if shares and args.name in shares["shares"]:
                for line in sharing.host_lines(args.name, found, shares["shares"][args.name]):
                    out(line)
                sharing.keys_offered(args.name, found, shares["shares"][args.name], out)  # (asked: r9 s5a)
            return 0
        if args.command == "clone":
            with settings_lock(store_path()):
                return clone(args.source, args.name, out, api_key_secret=args.api_key_secret, model=args.model)
        if args.command == "remove":
            with settings_lock(store_path()):
                store = load_store()
                removed = store["endpoints"].pop(args.name, None)
                if removed is None:
                    out(f"{printable(args.name)} was not there")
                    return 1
                save_store(store)
                (ca_dir() / f"{args.name}.pem").unlink(missing_ok=True)
            out(f"{args.name} removed")
            if isinstance(removed, dict) and isinstance(removed.get("shared_from"), str):
                out(printable(f"note: it was managed from {removed['shared_from']} (shared from there): its next "
                              "change or sync there copies it here again; for good: sandbox-ai llm unshare "
                              f"{args.name} there"))
            if args.name in share_module().shared_names():
                return share_module().unshare(args.name, out=out, removed=True)  # the copies on the hosts too
            return 0
        if args.command == "detect":
            addresses = detect_addresses(args.address)
            found = detect(addresses)
            if args.json:
                out(json.dumps(found, indent=2))
                return 0
            if found:  # ("SERVER": the kind, said as the start's words are - no NAME or KIND placeholder here)
                textout().grid(["SERVER", "URL", "MODELS", "LOADED"],
                               [[printable(entry["kind"]), printable(entry["url"]), len(entry["models"]),
                                 sum(1 for m in entry["models"] if m["loaded"]) or "-"] for entry in found],
                               right=(2, 3), out=out, indent=0)
            if not found:
                out("no LLM server found (looked at " + ", ".join(addresses) + " on ports "
                    + ", ".join(str(port) for _, port in DETECT_PORTS) + ")")
            else:
                detect_offered(found, out)
            return 0
        if args.command == "models":
            chosen = endpoint(args.name)
            with through_vpn(chosen) as tunnel:
                client = VPNClient(chosen, tunnel, get) if tunnel else Client(chosen, get)
                found = sort_models(endpoint_models(chosen, get, client=client), args.sort)
                served_windows(chosen, found, client)  # Ollama: the window it serves each one with
            model_support(found)  # the traffic light: how far the research supports each model, per harness
            for line in [json.dumps(found, indent=2)] if args.json else model_table(found):
                out(line)
            return 0
        if args.command == "limits":
            return show_limits(args, out, get)
        if args.command == "status":
            try:
                return show_status(args, out, get)
            except KeyboardInterrupt:
                return 0
        if args.command in ("loaded", "load", "unload"):
            return manage(args, out, get)
        found = endpoint(args.name)
        if args.model and not MODEL_NAME.fullmatch(args.model):
            raise ValueError(f"--model: not a model name: {printable(args.model)!r}")
        if found.get("vpn"):
            out(f"{found['name']}: bringing up the VPN profile {found['vpn']} for the check ...")
        with through_vpn(found) as tunnel:
            return 0 if check(found, args.agent, args.model, get, out, tunnel=tunnel) else 1
    except (OSError, ValueError) as exc:
        print(f"sandbox-ai llm: {printable(exc)}", file=sys.stderr)
        if again and not any(word in ("-j", "--json") for word in argv) and key_kept_now(exc):
            return main(argv, out, get, again=False)  # (the secret is kept now: the same command once more)
        return 1
