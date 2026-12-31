# Part 2 of 4 of sandbox/llm.py: not a module. llm.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of llm.py.
# Sent on each API (chat: /v1/chat/completions, completions: /v1/completions, responses: /v1/responses, messages:
# Anthropic's /v1/messages) to a server of each kind; the rest of a kind's own keys only where named.
_RESPONSES = ("temperature", "top_p", "max_tokens")   # max_tokens as max_output_tokens
_MESSAGES = ("temperature", "top_p", "top_k", "max_tokens")
_LLAMACPP = STANDARD_FIELDS + ("top_k", "min_p", "repeat_penalty", "repeat_last_n", "dry_multiplier", "cache_prompt")
SENT = {
    "ollama": {"chat": STANDARD_FIELDS + ("keep_alive",), "completions": STANDARD_FIELDS, "responses": _RESPONSES,
               "messages": _MESSAGES},
    "lmstudio": {"chat": STANDARD_FIELDS + ("top_k", "repeat_penalty", "ttl"),
                 "completions": STANDARD_FIELDS + ("top_k", "repeat_penalty", "ttl"), "responses": _RESPONSES,
                 "messages": _MESSAGES},
    # llama.cpp takes its own sampling fields on every API: on /v1/messages and /v1/responses those the API has no
    # field for inside "extra_params" (its server README: "llama.cpp parameters that the Anthropic API has no field
    # for, such as seed, min_p or repeat_penalty"; NESTED below).
    "llamacpp": {"chat": _LLAMACPP, "completions": _LLAMACPP, "responses": _LLAMACPP, "messages": _LLAMACPP},
    "vllm": {"chat": STANDARD_FIELDS + ("top_k", "min_p", "repetition_penalty"),
             "completions": STANDARD_FIELDS + ("top_k", "min_p", "repetition_penalty"), "responses": _RESPONSES,
             "messages": _MESSAGES},
    "openai-compatible": {"chat": STANDARD_FIELDS, "completions": STANDARD_FIELDS, "responses": _RESPONSES,
                          "messages": _MESSAGES},
}
# Sent inside the request's "extra_params" object on these APIs (llama.cpp's own fields beside a foreign API's).
NESTED = {"llamacpp": {"messages": tuple(k for k in _LLAMACPP if k not in _MESSAGES),
                       "responses": tuple(k for k in _LLAMACPP if k not in _RESPONSES)}}
# Kept for a kind but never sent: Ollama takes these only from a Modelfile (PARAMETER ...) or its native API.
MODELFILE_ONLY = {"ollama": ("top_k", "min_p", "repeat_penalty", "repeat_last_n")}
# The loop guard's layers, each switched on or off (and tuned) on its own: sandbox-ai's defaults here, your own in
# defaults.json ("loop_guard": {...}), an endpoint's (llm set --loop-guard), a start's (--llm-param loop_guard...)
# over them. Only for --llm starts: nothing of it touches another server's traffic or a start without --llm.
#   steps        OpenCode: the most agentic steps of a turn of its build agent (plan and explore about half, general
#                two thirds); at the last one OpenCode asks for a text answer (agent.<name>.steps; 0: OpenCode's own).
#                150: a debugging task took a local model 21 to 102 requests where it was solved (the local-model
#                research; with 40 OpenCode stopped after 41, nothing fixed). The stop for loops is the proxy's guard
#                below, not a low limit.
#   compaction   OpenCode: automatic compaction with pruning of old tool output and room for it, tool output cut at
#                1000 lines / 50,000 bytes (compaction, tool_output)
#   instructions OpenCode: rules against loops as an instruction file of its own (instructions; your AGENTS.md stays)
#   sampling     the model family's recommended sampling as the lowest default (Qwen3, QwQ, Qwen3-Coder,
#                DeepSeek-R1, gpt-oss), never greedy for those that warn against it
#   context      warn when the agents are told a larger context window than the server loaded
#   warn, block  the proxy, on each request: the same tool call with the same result WARN times since the human's last
#                message: a note in that result tells the model so (and stays there in every later request: the
#                server's prompt cache holds); BLOCK times: the note says to stop calling tools, and an answer that
#                calls one again is replaced by sandbox-ai's own, which ends the turn (the model summarises; the human
#                goes on). Polling (sleep, --watch, wait) counts against three times both. A call is compared without
#                the free text harnesses have the model add (Claude Code's Bash description, Codex's justification).
#   failures     the proxy, on each request: the same tool failed this many times in a row (other arguments each
#                time: guessing - Laguna-S in Codex called read_mcp_resource 110 times with guessed URIs): a note in
#                that result tells the model to stop guessing and change its approach, again every as many failures
#                (a note only: the model goes on)
#   text        the proxy, on a streamed answer: one block repeated TEXT times in a row (4 KiB at least): the answer
#                ends cleanly with a note, and the next request gets stronger anti-repetition sampling
#   rejected     the proxy, on each request: the very same request (its path and body as they go to the server)
#                that the server rejected this many times (HTTP 4xx but 408 and 429) is not sent again for ten minutes:
#                the agent gets sandbox-ai's error at once, the server's reason goes into the connection log. OpenCode
#                answered Strata's "requests are never truncated" (HTTP 400) with 551 identical requests in 150 s (the
#                Strata test, 2026-11-17). A different request always goes; one that succeeds is forgotten
#   watchdog_requests, watchdog_minutes   for unattended runs: tool use paused after this many model requests or
#                minutes in one turn (0: off, the default)
#   progress_notes   one more line beside the instructions (Claude Code: its system prompt): keep PROGRESS.md with
#                what is done and what is next, and read it first after an interruption or a compaction (off by
#                default; a model profile's pair switches it on where the research measured it helping: round 5)
LOOP_DEFAULTS = {"enabled": True, "steps": 150, "compaction": True, "instructions": True, "sampling": True,
                 "context": True, "warn": 3, "block": 6, "failures": 6, "text": 10, "rejected": 3,
                 "watchdog_requests": 0, "watchdog_minutes": 0, "progress_notes": False}
LOOP_RANGES = {"steps": (5, 1000), "warn": (2, 100), "block": (3, 200), "failures": (3, 200), "text": (3, 100),
               "rejected": (2, 100), "watchdog_requests": (5, 100000), "watchdog_minutes": (1, 10080)}  # 0 is off besides these
# Sampling a model family's makers recommend (model cards: Qwen3 thinking T 0.6 / top_p 0.95 / top_k 20 / min_p 0 and
# never greedy; Qwen3 Instruct-2507 (no thinking) T 0.7 / top_p 0.8; Qwen3-Coder T 0.7 / top_p 0.8 / top_k 20 /
# repetition penalty 1.05; DeepSeek-R1 T 0.6 / top_p 0.95; gpt-oss T 1.0 / top_p 1.0). The first match wins;
# min_temperature: a lower temperature the agent asks for is raised to the family's.
FAMILY_PRESETS = (
    (re.compile(r"qwen-?3[^/]*coder", re.I), {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "repeat_penalty": 1.05,
                                             "repetition_penalty": 1.05, "min_temperature": 0.3}),
    (re.compile(r"qwen-?3[^/]*instruct", re.I), {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0,
                                                "min_temperature": 0.3}),
    (re.compile(r"qwen-?3|qwq", re.I), {"temperature": 0.6, "top_p": 0.95, "top_k": 20, "min_p": 0.0,
                                       "min_temperature": 0.3}),
    (re.compile(r"deepseek-?r1", re.I), {"temperature": 0.6, "top_p": 0.95, "min_temperature": 0.3}),
    (re.compile(r"gpt-oss", re.I), {"temperature": 1.0, "top_p": 1.0}),
)


def kind_params(kind):
    """The parameter names a server of KIND takes (num_ctx and stream_idle_timeout always: they go to the agents'
    configurations; LOAD_ONLY's at the model's load)."""
    names = {*AGENT_ONLY, *MODELFILE_ONLY.get(kind, ()), *LOAD_ONLY.get(kind, ())}
    for keys in SENT.get(kind, {}).values():
        names.update(keys)
    return [name for name in PARAMS if name in names]


def param_value(kind, key, value, where="--param"):
    """VALUE (text from the command line, or a stored JSON value) of the parameter KEY for a server of KIND, checked
    (known name, the kind takes it, type, range); ValueError says why."""
    if key not in PARAMS:
        raise ValueError(f"{where}: unknown parameter {printable(key)!r}; known: {', '.join(PARAMS)}")
    if key not in kind_params(kind):
        raise ValueError(f"{where} {key}: {KINDS[kind]['label']} does not take it; it takes "
                         f"{', '.join(kind_params(kind))}")
    kind_of, low, high, _ = PARAMS[key]
    if kind_of is bool:
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ("true", "on", "yes", "1"):
            return True
        if text in ("false", "off", "no", "0"):
            return False
        raise ValueError(f"{where} {key}: true or false, not {printable(value)!r}")
    if isinstance(value, bool):
        raise ValueError(f"{where} {key}: a number, not {value}")
    try:
        if kind_of is int:
            number = value if isinstance(value, int) else int(str(value).strip(), 10)
        else:
            number = float(value) if isinstance(value, (int, float)) else float(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f"{where} {key}: {'a whole number' if kind_of is int else 'a number'}, not "
                         f"{printable(value)!r}") from None
    if number != number or number in (float("inf"), float("-inf")) or \
            not (low <= number <= high or (number == 0 and key in NO_CEILING)):
        raise ValueError(f"{where} {key}: from {low} to {high}{' (0: none)' if key in NO_CEILING else ''}, not "
                         f"{printable(value)}")
    return number


def parse_param(kind, text, where="--param"):
    """(key, value) of KEY=VALUE."""
    key, sep, value = str(text).partition("=")
    if not sep or not value.strip():
        raise ValueError(f"{where} expects KEY=VALUE (e.g. temperature=0.7): {printable(text)!r}")
    key = key.strip()
    return key, param_value(kind, key, value, where)


def loop_setting(key, value, where="--loop-guard"):
    """VALUE of the loop guard's layer KEY, checked: on/off (true/false) for a switch, a number (0: off) for a count."""
    if key not in LOOP_DEFAULTS:
        raise ValueError(f"{where}: unknown layer {printable(key)!r}; the layers: {', '.join(LOOP_DEFAULTS)}")
    text = str(value).strip().lower() if not isinstance(value, (bool, int)) else value
    if isinstance(LOOP_DEFAULTS[key], bool):
        if isinstance(value, bool):
            return value
        if text in ("on", "true", "yes", "1"):
            return True
        if text in ("off", "false", "no", "0"):
            return False
        raise ValueError(f"{where} {key}: on or off, not {printable(value)!r}")
    if isinstance(value, bool):
        raise ValueError(f"{where} {key}: a number (0: off), not {value}")
    if text == "off":
        return 0
    if isinstance(value, int) or (isinstance(text, str) and re.fullmatch(r"[0-9]{1,6}", text)):
        number = int(value if isinstance(value, int) else text)
        low, high = LOOP_RANGES[key]
        if number == 0 or low <= number <= high:
            return number
    low, high = LOOP_RANGES[key]
    raise ValueError(f"{where} {key}: 0 (off) or {low}-{high}, not {printable(value)!r}")


def parse_loop(texts, where="--loop-guard", into=None):
    """The layers of on | off | KEY=VALUE | KEY=default texts, over INTO (a copy): on/off the whole guard,
    KEY=default drops KEY (it falls back to the defaults)."""
    found = dict(into or {})
    for text in texts or []:
        text = str(text).strip()
        key, sep, value = text.partition("=")
        if not sep:
            found["enabled"] = loop_setting("enabled", key, where)
        elif value.strip().lower() == "default":
            loop_setting(key.strip(), LOOP_DEFAULTS.get(key.strip(), 0), where)
            found.pop(key.strip(), None)
        else:
            found[key.strip()] = loop_setting(key.strip(), value, where)
    return found


def check_loop(document, where):
    """A stored set of the loop guard's layers ({} or some of LOOP_DEFAULTS), checked."""
    if not isinstance(document, dict):
        raise ValueError(f"{where}: loop_guard is an object of layers ({', '.join(LOOP_DEFAULTS)})")
    for key, value in document.items():
        if loop_setting(key, value, f"{where}: loop_guard") != value or \
                isinstance(value, bool) != isinstance(LOOP_DEFAULTS.get(key), bool):
            raise ValueError(f"{where}: loop_guard {key} is not a stored value")
    return document


def user_loop():
    """The loop guard of your defaults file (defaults.json "loop_guard"), {} without one; the launcher checks the
    file at a start (an unusable one stops it there), here it only counts when it is usable."""
    path = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "defaults.json"
    try:
        document = json.loads(read_private(path, 1 << 16, "The defaults file").decode())
        return dict(check_loop(document.get("loop_guard", {}), str(path)))
    except (OSError, ValueError, AttributeError, RecursionError):
        return {}


def loop_config(endpoint, start=None, user=None):
    """The loop guard as it applies: sandbox-ai's defaults, the model profile's (an endpoint selection() marked:
    profile_loop), yours (USER, else defaults.json), the endpoint's, the start's (START) over each other; every layer
    off when "enabled" is off."""
    found = {**LOOP_DEFAULTS, **profile_loop(endpoint), **(user_loop() if user is None else user),
             **(endpoint.get("loop_guard") or {}), **(start or {})}
    if not found["enabled"]:
        found.update({key: False if isinstance(value, bool) else 0 for key, value in LOOP_DEFAULTS.items()})
    return found


def family_preset(model):
    """The sampling MODEL's family recommends ({} for others)."""
    for pattern, values in FAMILY_PRESETS:
        if pattern.search(model or ""):
            return dict(values)
    return {}


# --- model x harness profiles (model_profiles.py, model_profiles.json) -------------------------------------------
#
# The settings the local-model research found for a model family in each harness, applied at a start UNDER yours:
# the profile < the endpoint's values (llm set) < the start's --llm-param < explicit options (--env). selection()
# marks the endpoint of a start with its agent and model ("llm_profile"; --no-llm-profile: no mark), and only a
# marked endpoint has a profile: `llm show`, `llm set` and the stored records never do.
_profiles_module = None


def profiles_module():
    """model_profiles.py, loaded once."""
    global _profiles_module
    with LOADING:
        if _profiles_module is None:
            spec = importlib.util.spec_from_file_location("sandbox_model_profiles_llm", HERE / "model_profiles.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            _profiles_module = module
    return _profiles_module


def profile_param(key, value):
    """VALUE of the parameter KEY as some kind of server takes it (a profile serves every kind; a start keeps what
    its kind takes: profile_params)."""
    problem = None
    for kind in KINDS:
        try:
            return param_value(kind, key, value, "--param")
        except ValueError as exc:
            problem = problem or exc
    raise problem


def profile_table():
    """The profiles (model_profiles.json), checked with this module's own rules; None when the file cannot be used
    (logged: the start goes on without profiles)."""
    try:
        return profiles_module().load(None, profile_param, loop_setting)
    except (OSError, ValueError) as exc:
        LOG.info("llm", "the model profiles cannot be used: starts go on without them", exc)
        return None


def model_profile(endpoint, model):
    """The profile in force for MODEL at ENDPOINT (marked by selection() with the start's agent and use case), with
    the use case's settings for that pair over it (pair_profile), or None."""
    marked = endpoint.get("llm_profile") if isinstance(endpoint, dict) else None
    if not isinstance(marked, dict) or not model or model == "*":
        return None
    return pair_profile(model, marked["agent"], marked.get("use_case"), profile_table())


def pair_profile(model, agent, case=None, table=None):
    """The profile of MODEL in AGENT (TABLE: the profiles, None: none), with the use case CASE's settings for that
    model in that agent over it (model_usecases.overlay: a model of no family gets the use case's alone); None when
    neither knows it."""
    profile = profiles_module().match(model, agent, table) if table is not None else None
    if not case:
        return profile
    try:
        cases = usecase_table()
        module = usecases_module()
        entry = module.use_case(cases, case)
        found = module.settings_for(cases, entry["id"], model, agent)
    except ValueError as exc:  # (selection() refused an unknown use case already; a damaged table: the profile)
        LOG.info("llm", "the use case's settings cannot be used: the model's profile alone", exc)
        return profile
    return module.overlay(profile, found, entry["id"], entry["label"], agent) if found is not None else profile


def profile_params(endpoint, model):
    """The profile's parameters for MODEL that ENDPOINT's kind takes (never Ollama's Modelfile-only ones: its APIs
    have no field for them), {} without a profile."""
    profile = model_profile(endpoint, model)
    if profile is None:
        return {}
    taken = set(kind_params(endpoint["kind"])) - set(MODELFILE_ONLY.get(endpoint["kind"], ()))
    if provider_of(endpoint):
        # (a cloud provider's model: the profile's sampling holds, its answer ceiling does not - the research's
        # 8192/16384 keep a slow local server from generating for minutes, and would only cut a long file in two here)
        taken -= set(NO_CEILING)
    return {key: value for key, value in profile["params"].items() if key in taken}


def profile_request(endpoint, model):
    """The profile's parameters for MODEL the proxy sets in its requests (the lowest default): without the agents'
    and the load's own (num_ctx, stream_idle_timeout, LM Studio's load settings)."""
    return {key: value for key, value in profile_params(endpoint, model).items()
            if key not in AGENT_ONLY and key not in LOAD_ONLY.get(endpoint["kind"], ())}


def profile_loop(endpoint):
    """The loop guard's layers of the profile of the start's model (selection()'s mark), {} without one."""
    marked = endpoint.get("llm_profile") if isinstance(endpoint, dict) else None
    profile = model_profile(endpoint, marked.get("model")) if isinstance(marked, dict) else None
    return dict(profile["loop_guard"]) if profile is not None else {}


def profile_families(endpoint, sampling):
    """proxy.json's "families" of the profiles ([[pattern, values]], before FAMILY_PRESETS'): a model of the server
    the start did not list gets its family's profile (over the family preset with SAMPLING)."""
    marked = endpoint.get("llm_profile") if isinstance(endpoint, dict) else None
    table = profile_table() if isinstance(marked, dict) else None
    found = []
    for family in (table or {}).get("families", []):
        example = family["examples"][0]
        own = profile_request(endpoint, example)
        if own:
            found.append([family["pattern"], {**(family_preset(example) if sampling else {}), **own}])
    return found


def told_context(endpoint, model, override=None, reported=None, loaded=None):
    """(the context window the agents are told for MODEL, whether you chose it): your num_ctx (the start's, the
    endpoint's), else the profile's at most what the server has the model LOADED with or REPORTS (never more than it
    keeps; nothing when neither is known: the agent's own guess then), else the loaded or reported one."""
    own = effective_params(endpoint, model, override, profile=False)[0].get("num_ctx")
    if own:
        return own, True
    keeps = loaded or reported
    soft = context_value(profile_params(endpoint, model).get("num_ctx"))
    return (min(soft, keeps) if soft and keeps else keeps), False


def profile_report(a, endpoint, model):
    """What the profile of MODEL in the start's agent does (the dry run's llm.profile, the start's note), or None
    for a model of no family: its id, status and evidence, "values" (what it sets that this kind takes: parameters,
    loop_guard.LAYER, env.NAME), "applied" (those it sets: none when --no-llm-profile switched it off),
    "overridden" (those you set yourself: yours win), "not_taken" (parameters this kind has no field for) and its
    warnings (a pair known not to work, more MCP servers than the model copes with)."""
    table = profile_table()
    case = getattr(a, "use_case", None)
    if table is None and not case:
        return None
    module = profiles_module()
    profile = pair_profile(model, a.agent, case, table)
    if profile is None:
        return None
    enabled = bool(endpoint.get("llm_profile"))
    taken = set(kind_params(endpoint["kind"])) - set(MODELFILE_ONLY.get(endpoint["kind"], ()))
    values = module.settings(profile)
    not_taken = sorted(key for key in profile["params"] if key not in taken)
    for key in not_taken:
        values.pop(key)
    try:
        override, start = start_params(a, endpoint)
    except ValueError:
        override, start = {}, {}  # validate() reports it
    own = effective_params(endpoint, model, override, profile=False)[0]
    layers = {**user_loop(), **(endpoint.get("loop_guard") or {}), **start}
    given = passed_names(a)

    def yours(key):
        if key == "tools":
            return getattr(a, "llm_tools", None) is not None
        if key.startswith("loop_guard."):
            return key[len("loop_guard."):] in layers or layers.get("enabled") is False
        if key.startswith("env."):
            return key[len("env."):] in given
        return key in own
    warnings = list(profile["warnings"])
    servers = len(getattr(a, "mcp", None) or [])
    if profile["mcp_max"] is not None and servers > profile["mcp_max"]:
        warnings.append(f"{servers} MCP servers are attached; it copes with {profile['mcp_max'] or 'no'} MCP "
                        f"server{'' if profile['mcp_max'] == 1 else 's'} at most")
    return {"id": profile["id"], "name": profile["name"], "family": profile["family"], "label": profile["label"],
            "agent": profile["agent"], "pattern": profile["pattern"], "status": profile["status"],
            "status_text": profile["status_text"], "pair": profile["pair"], "evidence": profile["evidence"],
            "reasoning": profile["reasoning"], "enabled": enabled, "values": values,
            "applied": [key for key in values if not yours(key)] if enabled else [],
            "overridden": [key for key in values if yours(key)], "not_taken": not_taken, "warnings": warnings,
            "notes": profile["notes"], "builtin": profile["builtin"],
            # the use case whose settings for this model in this agent go over the profile (None: none)
            "use_case": profile.get("use_case")}


def profile_lines(report, name):
    """The start's lines of REPORT (profile_report) for the endpoint NAME: what the profile sets, yours that win,
    how to switch it off, and its warnings (never a refusal)."""
    module = profiles_module()
    head = module.headline(report)
    case = report.get("use_case")
    if case and report.get("family") is None:
        head = f"use case {case['id']}'s settings for {report['label']} × {report['agent']} (no model profile)"
    elif case:
        head += f" with use case {case['id']}"
    lines = []
    if not report["enabled"]:
        lines.append(f"agent-sandbox: note: --llm {name}: {head} is off (--no-llm-profile)")
    else:
        text = module.values_text({key: report["values"][key] for key in report["applied"]}) or "nothing left to set"
        if report["overridden"]:
            text += "; yours win over its " + module.values_text({key: report["values"][key]
                                                                  for key in report["overridden"]})
        bad = report["status"] in module.WARNING_STATUSES
        lines.append(f"agent-sandbox: {'WARNING: ' if bad else ''}--llm {name}: {head}: {text} (--no-llm-profile "
                     "switches it off)")
    lines += [f"agent-sandbox: WARNING: --llm {name}: {report['label']}: {warning}" for warning in report["warnings"]]
    return [printable(line) for line in lines]


def loop_lines(config):
    """The loop guard's layers in one line."""
    if not config["enabled"]:
        return "off"
    shown = []
    for key, value in config.items():
        if key == "enabled":
            continue
        shown.append(f"{key}={'on' if value is True else 'off' if value in (False, 0) else value}")
    return ", ".join(shown)


def check_params(where, kind, params, forced, guard):
    """The stored "params", "forced" and "loop_guard" ({layer: value}) of an endpoint, checked (ValueError names the
    field)."""
    if not isinstance(params, dict) or len(params) > 501:
        raise ValueError(f"{where}: params maps \"*\" or a model name to its parameters")
    for scope, values in params.items():
        if not isinstance(scope, str) or not (scope == "*" or MODEL_NAME.fullmatch(scope)) or \
                not isinstance(values, dict):
            raise ValueError(f"{where}: params maps \"*\" or a model name to its parameters")
        for key, value in values.items():
            if param_value(kind, key, value, f"{where}: params of {scope}") != value or \
                    isinstance(value, bool) != (PARAMS[key][0] is bool):
                raise ValueError(f"{where}: params of {scope}: {key} is not a stored value")
    if not isinstance(forced, dict) or not all(
            isinstance(scope, str) and isinstance(keys, list) and keys and
            all(isinstance(k, str) and k in (params.get(scope) or {}) for k in keys)
            for scope, keys in forced.items()):
        raise ValueError(f"{where}: forced maps a scope of params to the names of its forced parameters")
    if guard is not None:
        check_loop(guard, where)


def start_params(a, endpoint):
    """({key: value}, {layer: value}) of the start's --llm-param options: KEY=VALUE a sampling parameter,
    loop_guard=on|off the whole loop guard, loop_guard.LAYER=VALUE one of its layers."""
    values, loop = {}, {}
    for text in getattr(a, "llm_param", None) or []:
        key, sep, value = str(text).partition("=")
        key = key.strip()
        if key == "loop_guard" and sep:
            loop = parse_loop([value], "--llm-param loop_guard", loop)
        elif key.startswith("loop_guard.") and sep:
            loop = parse_loop([f"{key[len('loop_guard.'):]}={value}"], "--llm-param loop_guard", loop)
        else:
            key, value = parse_param(endpoint["kind"], text, "--llm-param")
            values[key] = value
    return values, loop


def effective_params(endpoint, model, override=None, profile=True):
    """({key: value}, {forced keys}) for MODEL: the model profile's (PROFILE, an endpoint selection() marked:
    profile_params), the endpoint's every-model values, its model's over them, the start's OVERRIDE (--llm-param:
    forced) over all."""
    params, forced = endpoint.get("params") or {}, endpoint.get("forced") or {}
    values, strong = (profile_params(endpoint, model) if profile else {}), set()
    for scope in ("*", model):
        for key, value in (params.get(scope) or {}).items():
            values[key] = value
            strong.discard(key)
        strong.update(forced.get(scope) or [])
    for key, value in (override or {}).items():
        values[key] = value
        strong.add(key)
    return values, strong


def modelfile_hint(endpoint, model, values):
    """Ollama: the Modelfile that loads MODEL with the values its OpenAI/Anthropic APIs do not take, or None."""
    keys = [key for key in (*MODELFILE_ONLY.get(endpoint["kind"], ()), "num_ctx") if key in values]
    if endpoint["kind"] != "ollama" or not keys or model in (None, "*"):
        return None
    lines = [f"FROM {model}", *[f"PARAMETER {key} {values[key]}" for key in keys]]
    return ("Ollama takes " + ", ".join(keys) + " only from a Modelfile (its OpenAI- and Anthropic-compatible APIs "
            "have no field for them): save\n    " + "\n    ".join(lines) + "\n  as Modelfile, run: ollama create "
            f"{model.replace(':', '-').replace('/', '-')}-sandbox -f Modelfile, and start with --llm "
            f"{endpoint['name']}:{model.replace(':', '-').replace('/', '-')}-sandbox"
            + (" (or set OLLAMA_CONTEXT_LENGTH on the server for the context window of every model)"
               if "num_ctx" in keys else ""))


def params_lines(endpoint):
    """Lines of `llm show` for the parameters and the loop guard."""
    lines = []
    for scope, values in sorted((endpoint.get("params") or {}).items(), key=lambda item: item[0] != "*"):
        forced = set((endpoint.get("forced") or {}).get(scope) or [])
        shown = ", ".join(f"{key}={str(value).lower() if isinstance(value, bool) else value}"
                          + (" (forced)" if key in forced else "") for key, value in values.items())
        lines.append(f"  parameters of {'every model' if scope == '*' else scope}: {shown}")
        never = [key for key in values if key in MODELFILE_ONLY.get(endpoint["kind"], ())]
        if never:
            lines.append(f"    not sent to {KINDS[endpoint['kind']]['label']} (Modelfile only): {', '.join(never)}")
    own = endpoint.get("loop_guard") or {}
    lines.append(f"  loop guard: {loop_lines(loop_config(endpoint))}"
                 + (f" (this server's own: {', '.join(f'{k}={v}' for k, v in own.items())})" if own else ""))
    if local_model_server(endpoint):
        lines.append("  other models: " + ("the server may unload them (evict allow)" if endpoint.get("evict") == "allow"
                                           else "kept loaded where the server lets it (evict never)"))
    return lines


def local_model_server(endpoint):
    """True if ENDPOINT is a model server of your own that loads and unloads models (Ollama, LM Studio, llama.cpp,
    vLLM, or an OpenAI-compatible server on the host's loopback or a local address); False for an OpenAI-compatible
    service at a public host (OpenRouter and the like), where nothing is loaded for you."""
    if endpoint["kind"] != "openai-compatible":
        return True
    parsed = endpoint["parsed"]
    return bool(parsed["loopback"] or (parsed["address"] and address_kind(parsed["address"]) == "local"))


def proxy_params(a, endpoint, model):
    """proxy.json's parameters of the --llm endpoint: what runtime.llm_request applies (the kind, every model's and
    each model's values, the forced ones, the start's override) and the loop guard."""
    override, start = start_params(a, endpoint)
    loop = loop_config(endpoint, start)
    names, limited = offered_models(a)
    # The family preset (the loop guard's sampling layer) and the model profile's parameters over it: the relay's
    # lowest default (runtime.llm_values), under the endpoint's values and the start's.
    presets = {name: {**(family_preset(name) if loop["sampling"] else {}), **profile_request(endpoint, name)}
               for name in names}
    # A cloud provider's listing says the most one answer of a model may have (OpenRouter: top_provider.
    # max_completion_tokens): a ceiling no request goes over, whatever the agent asks for (OpenCode 32768, Claude Code
    # 32000 of a model it does not know); yours (llm set, --llm-param) is over it.
    for name, limit in listed_outputs(a, endpoint).items():
        if name in presets:
            presets[name]["max_tokens"] = min(limit, presets[name].get("max_tokens") or limit)
    # "models": the only models the relay takes requests for (--llm-models, --llm NAME:MODEL,...), None for any model
    # of the server; "families": the family presets for a model of the server that was not listed at the start;
    # "mcp": the start's MCP servers by name (runtime.llm_resource_hint finds one of their tools as its example);
    # "keepalive": the seconds of silence after which the relay keeps a streamed answer alive (KEEPALIVE: a model
    # server of your own, which sends nothing while it reads a long prompt).
    servers = [name for name in dict.fromkeys(getattr(a, "mcp", None) or []) if isinstance(name, str)]
    # "tools": Claude Code's own tools the relay keeps in its requests (--llm-tools; none: every tool).
    keep = kept_tools(start_tools(a)[0]) if runs_claude(a) else None
    provider = provider_of(endpoint) or ("openai" if openai_host(endpoint) else None)
    # (a provider's own field names: runtime.llm_provider_fields; OpenAI's host is no preset, it has the Responses API
    # and max_completion_tokens)
    # "translate": the agents' APIs the relay translates to Chat Completions (translation); "lacks" and "reasons": what
    # the server's listing says of its models (translation_facts); both only where there is something to say.
    translate = translation(endpoint, getattr(a, "llm_translate", None))
    facts = translation_facts(a, endpoint) if any(translate.values()) else {}
    return {"kind": endpoint["kind"], "params": endpoint.get("params") or {}, "forced": endpoint.get("forced") or {},
            **({"provider": provider} if provider else {}), **({"translate": translate} if any(translate.values()) else {}),
            **facts, **({"mcp": servers} if servers else {}), **({"tools": {"keep": keep}} if keep is not None else {}),
            **({"keepalive": KEEPALIVE} if local_model_server(endpoint) else {}),
            "override": override, "sent": {api: list(keys) for api, keys in SENT[endpoint["kind"]].items()},
            "nested": {api: list(keys) for api, keys in NESTED.get(endpoint["kind"], {}).items()},
            "presets": {name: values for name, values in presets.items() if values}, "loop": loop,
            "models": names if limited else None,
            "families": profile_families(endpoint, loop["sampling"]) +
                        ([[pattern.pattern, values] for pattern, values in FAMILY_PRESETS] if loop["sampling"] else [])}


def missing_features(endpoint, model, models):
    """[text] of what the server's listing says MODEL (a name of MODELS, llm models' entries) cannot do that a coding
    agent works with - only what the listing says: "no tool calls" where the listing reports tools for other models,
    "no images" where it reports vision, "no reasoning" where it reports that - and the server's own words for what
    no listing says."""
    found = {m["name"]: m for m in models}.get(model)
    if found is None:
        return []
    capabilities = found.get("capabilities") or []
    reports = {word: any(word in (m.get("capabilities") or []) for m in models) for word in ("tools", "vision",
                                                                                           "reasoning")}
    names = {"tools": "tool calls (the agent would only chat)", "vision": "images", "reasoning": "reasoning"}
    return [f"no {names[word]}" for word in ("tools", "vision", "reasoning") if reports[word] and word not in capabilities]


def feature_lines(a, found, model):
    """The line a start prints when the server's listing says MODEL cannot do what a coding agent works with (no tool
    calls, no images, no reasoning: missing_features): for every agent, translated or not - the start goes on, and a
    request that needs it gets the server's own error (translated: an error in the agent's own API's shape). [] when
    the listing says nothing or MODEL has it all."""
    try:
        models = [{"name": name, "capabilities": ["vision"] if name in vision_models(a, found) else []}
                  for name in server_models(a, found)[0]]
        caps = getattr(a, "_llm_server_caps", None)
        if caps and caps[0] == found["name"]:
            models = [{"name": name, "capabilities": caps[1].get(name) or []} for name in caps[1]]
        missing = missing_features(found, model, models)
    except Exception:  # noqa: BLE001 - a listing that cannot be read says nothing
        missing = []
    if not missing:
        return []
    return [f"agent-sandbox: note: --llm {found['name']}: {model} at this server has {'; '.join(missing)} "
            "(its listing says so); the agent still runs, and a request that needs it gets an error "
            + ("in the agent's own API's shape" if translation_text(found, a.agent, getattr(a, "llm_translate", None))
               else "of the server's")]


def translation_lines(a, found, model, told=False):
    """The lines a start prints about the API translation for this start's agent: that it is on, and what the model of
    the server cannot do (feature_lines: the start goes on, the agent gets a clear error in its own API's shape for
    a request that needs it), or []."""
    text = translation_text(found, a.agent, getattr(a, "llm_translate", None))
    if not text:
        return []
    return ([] if told else [f"agent-sandbox: note: --llm {found['name']}: {text}"]) + feature_lines(a, found, model)  # (a provider's own note said it)


def translation_facts(a, endpoint):
    """{"lacks": {model: [feature]}, "reasons": [model]} of the server's models as its listing at this start (or the
    one remembered) says: "images" for a model that reads none where the listing names models that do, the models that
    reason (a thinking wish of the agent goes to those only) - what the relay's translation needs to refuse an image
    a model cannot read in the agent's own error shape, and to pass a thinking budget on."""
    try:
        found, _ = selection(a)
        names, _, _ = server_models(a, found)
        sees = vision_models(a, found)
        caps = getattr(a, "_llm_server_caps", None)
        reasoning = [m for m, c in (caps[1].items() if caps and caps[0] == found["name"] else ()) if "reasoning" in c]
    except Exception:  # noqa: BLE001 - what the start cannot find out it leaves out
        return {}
    return {**({"lacks": {m: ["images"] for m in names if m not in sees}} if sees else {}),
            **({"reasons": reasoning} if reasoning else {})}


def agent_context(endpoint, model, a=None, reported=None, loaded=None, served=None):
    """The context window the agents are told for MODEL: num_ctx of its parameters (the start's first), else the
    window the server has the model LOADED with, else what it reports (REPORTED). With the loop guard's context layer:
    a warning when the agent would be told more than the server keeps (it cuts the conversation then) - not when
    the window Ollama SERVES the model with is known: start_context tells the agent that, and says so."""
    start = start_params(a, endpoint) if a is not None else ({}, {})
    told, chosen = told_context(endpoint, model, start[0], reported, loaded)
    keeps = loaded or (reported if chosen else None)
    if told and keeps and told > keeps and not served and loop_config(endpoint, start[1])["context"]:
        print(f"agent-sandbox: WARNING: --llm {endpoint['name']}: the agent is told a context window of {told} "
              f"tokens{' (num_ctx)' if chosen else ''}, but the server {'has' if loaded else 'reports'} {keeps} for "
              f"{model}{' loaded' if loaded else ''}: it would cut the conversation, which makes models repeat "
              "themselves; load the model with a larger context or lower num_ctx", file=sys.stderr)
    return told


def loaded_context(endpoint, model, get=None, client=None, behind_vpn=False):
    """The context window the server has MODEL loaded with now (LM Studio: its loaded instance; Ollama: /api/ps),
    or None (not loaded, another kind, behind a VPN). Never raises."""
    if endpoint["kind"] not in ("lmstudio", "ollama") or endpoint.get("vpn") or behind_vpn or \
            os.environ.get("SANDBOX_AI_LLM_NO_CONTEXT_FETCH") == "1":
        return None
    try:
        client = client or Client(endpoint, get, timeout=CONTEXT_TIMEOUT)
        if endpoint["kind"] == "ollama":
            for m in (optional(client.json, "/api/ps", {}) or {}).get("models") or []:
                if isinstance(m, dict) and m.get("name") == model:
                    return context_value(m.get("context_length"))
            return None
        for instance in (lmstudio_native(client.json).get(model) or {}).get("loaded_instances") or []:
            config = instance.get("config") if isinstance(instance, dict) else None
            if isinstance(config, dict) and context_value(config.get("context_length")):
                return config["context_length"]
    except Exception:  # noqa: BLE001 - only a warning depends on it
        return None
    return None


def ollama_served_context(endpoint, model, client=None, get=None, behind_vpn=False, load=True):
    """(the context window Ollama serves MODEL's agent requests with, how it was learnt: "loaded", "modelfile" or
    "loaded now"), or (None, None). Its OpenAI-compatible API takes no num_ctx: a request runs with the window the
    model is loaded with (/api/ps context_length), else the one Ollama loads it with at that request - the
    Modelfile's num_ctx (/api/show parameters), else the server's OLLAMA_CONTEXT_LENGTH (or its default), which its
    API does not report: then the model is loaded as the agent's first request would load it (POST /api/generate
    without a prompt or options; it waits for that request anyway) and /api/ps read - LOAD=False: (None, None) then.
    Not for another kind, nor from this host for a server behind a VPN. Never raises."""
    if endpoint.get("kind") != "ollama" or endpoint.get("vpn") or behind_vpn or \
            os.environ.get("SANDBOX_AI_LLM_NO_CONTEXT_FETCH") == "1":
        return None, None

    names = {model} if ":" in model.rsplit("/", 1)[-1] else {model, model + ":latest"}  # /api/ps: llama3:latest

    def running(answer):
        models = answer.get("models") if isinstance(answer, dict) else None
        for m in models if isinstance(models, list) else []:
            if isinstance(m, dict) and m.get("name") in names:
                return context_value(m.get("context_length"))
        return None
    try:
        client = client or Client(endpoint, get, timeout=LOAD_TIMEOUT)
        found = running(optional(client.json, "/api/ps", {}))
        if found:
            return found, "loaded"
        try:
            shown = client.json("/api/show", body={"model": model})
        except ValueError:
            shown = None
        parameters = shown.get("parameters") if isinstance(shown, dict) else None
        own = re.search(r"^num_ctx\s+(\d{1,9})\s*$", parameters, re.MULTILINE) if isinstance(parameters, str) \
            else None
        if own and context_value(int(own.group(1))):
            return int(own.group(1)), "modelfile"
        if not load:
            return None, None
        client.json("/api/generate", body={"model": model, "stream": False})
        found = running(optional(client.json, "/api/ps", {}))
        return (found, "loaded now") if found else (None, None)
    except Exception as exc:  # noqa: BLE001 - what cannot be learnt leaves the told window
        LOG.info("llm", f"the window Ollama serves {model} with is not known", exc)
        return None, None


OLLAMA_HOW = {"loaded": "as it is loaded", "modelfile": "its Modelfile's num_ctx", "loaded now": "as it loads it",
              "default": "as it loads a model that is not loaded"}


def served_windows(endpoint, models, client, budget=STATUS_BUDGET):
    """MODELS (a listing's entries) of an Ollama ENDPOINT with the window Ollama serves each one's OpenAI-compatible
    requests with, as ollama_served_context learns it but loading nothing: "served_context" (tokens) and
    "served_how" - "loaded" (/api/ps), "modelfile" (its Modelfile's num_ctx, /api/show), or "default" without a
    number: the server's OLLAMA_CONTEXT_LENGTH (or its own default), which its API does not report (the start learns
    it by loading the model). Asked within BUDGET seconds (a model not reached by then is left as it is); never
    remembered as the model's window (it changes with every load). Another kind's MODELS stay as they are, and so
    does what cannot be read. Returns MODELS."""
    if endpoint.get("kind") != "ollama" or not models:
        return models
    try:
        answer = client.json("/api/ps")
    except Exception as exc:  # noqa: BLE001 - an old or refusing server: the listing as it is
        LOG.info("llm", f"{endpoint.get('name')}: /api/ps not read for the served windows", exc)
        return models
    running = {}
    for m in (answer.get("models") if isinstance(answer, dict) else None) or []:
        if isinstance(m, dict) and isinstance(m.get("name"), str) and context_value(m.get("context_length")):
            running[m["name"]] = m["context_length"]
    end = time.monotonic() + budget
    for model in models:
        if model["name"] in running:
            model.update(served_context=running[model["name"]], served_how="loaded")
            continue
        if time.monotonic() > end:
            break
        try:
            shown = client.json("/api/show", body={"model": model["name"]})
        except Exception as exc:  # noqa: BLE001 - not known for this one
            LOG.info("llm", f"{endpoint.get('name')}: /api/show of {model['name']} not read", exc)
            continue
        parameters = shown.get("parameters") if isinstance(shown, dict) else None
        own = re.search(r"^num_ctx\s+(\d{1,9})\s*$", parameters, re.MULTILINE) if isinstance(parameters, str) \
            else None
        if own and context_value(int(own.group(1))):
            model.update(served_context=int(own.group(1)), served_how="modelfile")
        elif isinstance(shown, dict):
            model["served_how"] = "default"
    return models


def served_context(a, found, model, load=True):
    """(the window Ollama serves MODEL with for this start, how it was learnt), or (None, None): ollama_served_context,
    learnt once per start (kept on A); never by a dry run (no request: the app's previews run one for every change),
    nor from this host for a server behind a VPN. LOAD=False (the server's other models the agent offers): a model
    neither loaded nor with a Modelfile num_ctx is not loaded - it gets the window Ollama loaded the start's model
    with by default ("default"), the one it loads that model with too (a model whose own maximum is smaller is cut
    to that by Ollama: then less is told than served, never more)."""
    if found.get("kind") != "ollama" or getattr(a, "dry_run", False):
        return None, None
    kept = getattr(a, "_ollama_served", None)
    if not isinstance(kept, dict) or kept.get("endpoint") != found.get("name"):
        kept = {"endpoint": found.get("name"), "models": {}, "told": {}}
        try:
            a._ollama_served = kept
        except AttributeError:
            pass
    known = kept["models"].get(model)
    if known and (known[0] or not load or known[2]):
        return known[:2]
    served, how = ollama_served_context(found, model, behind_vpn=bool(getattr(a, "vpn", None)), load=load)
    if how == "loaded now":
        print(printable(f"agent-sandbox: --llm {found['name']}: Ollama loaded {model} (as the agent's first request "
                        f"would) to learn the window it serves it with: {served} tokens"), file=sys.stderr)
    if not served and not load:
        default = [v[0] for v in kept["models"].values() if v[1] == "loaded now"]
        served, how = (default[0], "default") if default else (None, None)
    kept["models"][model] = (served, how, load)
    return served, how


# Melious' routing flavors (its docs, "Routing"): a model id with :speed, :price or :eco is the same model routed
# another way, and the listing (GET /v1/models) holds the plain id only - so its context window, its answer limit and its
# place in the list are the plain id's (the Melious CLI's Pi page warns of the numbers a flavored id borrows otherwise).
ROUTING_FLAVORS = {"melious": ("speed", "price", "eco")}


def listed_name(found, model):
    """MODEL as the listing of the server FOUND names it: without a routing flavor of its provider (Melious: :speed,
    :price, :eco), else as it is. Any other colon (an Ollama tag, OpenRouter's :free) stays part of the id."""
    base, sep, flavor = str(model or "").rpartition(":")
    if sep and base and flavor in ROUTING_FLAVORS.get(provider_of(found), ()):
        return base
    return model


def start_context(a, found, model):
    """The context window the agent is told for the start's MODEL: agent_context's (your num_ctx, else the profile's
    at most what the server has loaded or reports, else that), at most the window Ollama serves it with
    (served_context: its OpenAI-compatible API takes no num_ctx and sandbox-ai's start sends none, so a request runs
    with the window Ollama loads the model with, and it cuts a longer prompt without a word) - a note says so when
    that lowers it. None when nothing is known (the agent's own default then). Learnt once per start (kept on A)."""
    kept = getattr(a, "_ollama_served", None)
    if found.get("kind") == "ollama" and isinstance(kept, dict) and kept.get("endpoint") == found.get("name") and \
            model in kept["told"]:
        return kept["told"][model]
    behind = bool(getattr(a, "vpn", None))
    # What the server reports and has loaded before served_context may load the model: what the agent would be told.
    reported, loaded = context_window(found, model, behind_vpn=behind), loaded_context(found, model, behind_vpn=behind)
    if not reported:
        # (what the listing read at this start says - a cloud provider's, which has no per-model call: the first start
        # of a freshly added endpoint, whose record remembers no window yet, was told none for its own model)
        reported = context_value(server_models(a, found)[1].get(listed_name(found, model)))
    served, how = served_context(a, found, model)
    told = context_value(agent_context(found, model, a, reported, loaded, served))
    kept = getattr(a, "_ollama_served", None)
    if isinstance(kept, dict) and served:
        kept["told"][model] = served if not told or told > served else told
    if not served or (told and told <= served):
        return told
    if told and getattr(a, "agent", None) != "hermes":  # Hermes says its own (it refuses less than 64k)
        print(printable(f"agent-sandbox: note: --llm {found['name']}: Ollama serves {model} with {served} tokens "
                        f"({OLLAMA_HOW.get(how, how)}), not the {told} the agent would be told, and cuts a longer "
                        f"prompt without a word: the agent is told {served}. Ollama's OpenAI-compatible API takes no "
                        "num_ctx; for a larger window set OLLAMA_CONTEXT_LENGTH on the server (and restart it), give "
                        "the model PARAMETER num_ctx in a Modelfile (ollama create), or load it before the start with "
                        f"sandbox-ai llm load {found['name']} {model} --context TOKENS (kept while it stays loaded)"),
              file=sys.stderr)
    return served


def served_limits(a, found, model, contexts):
    """CONTEXTS ({model: window} of model_limits) with each of the server's other models lowered to the window
    Ollama serves it with (served_context, without loading it), the start's MODEL learnt first."""
    if found.get("kind") != "ollama":
        return contexts
    start_context(a, found, model)
    for name in contexts:
        if name != model:
            served = served_context(a, found, name, load=False)[0]
            if served and (not contexts[name] or served < contexts[name]):
                contexts[name] = served
    return contexts


# What each agent assumes for a model whose context window it is not told (read in the sources of the versions
# sandbox-ai builds, 2026-11-16): Codex' model_info_from_slug (its fallback for a model it does not know), OpenCode's
# limit.context 0 (OpenCode 1.19.5 never compacts a model of window 0 on its own; OpenCode 2.2.5 takes 0 too), Qwen
# Code 0.26.4's tokenLimit (DEFAULT_TOKEN_LIMIT 2e5 for a name its table does not match), Goose 1.57.0's
# DEFAULT_CONTEXT_LIMIT, nanobot 0.4.0's context_window_tokens, Pi 1.4.0's default (docs/PI_REVIEW.md), Hermes
# 0.22.5's CONTEXT_PROBE_TIERS (it asks the server, else 256,000 and lower after a refusal), OpenHands' LiteLLM
# catalog, Letta Code 0.34.36's LOCAL_ENDPOINT_DEFAULT_CONTEXT_WINDOW (also its most: it reads llama.cpp's own
# /props, nothing of sandbox-ai's). Claude Code's is claude_window_environment's note. {agent: (name, assumption)}
AGENT_WINDOWS = {
    "codex": ("Codex", "assumes 272,000 tokens (its fallback for a model it does not know)"),
    "opencode": ("OpenCode", "takes a window of 0 (none) for it and never compacts the conversation on its own"),
    "opencode2": ("OpenCode 2", "takes a window of 0 (none) for it"),
    "qwen": ("Qwen Code", "assumes 200,000 tokens for a model name it does not know"),
    "goose": ("Goose", "assumes 128,000 tokens for a model name it does not know"),
    "dsh": ("DSH", "uses its own default (and grew past a window it was told in sandbox-ai's tests)"),
    "pi": ("Pi", "assumes 128,000 tokens"),
    "omp": ("oh-my-pi", "assumes 128,000 tokens"),
    "vibe": ("Mistral Vibe", "uses a default window of its own, with a warning"),
    "zcode": ("ZCode", "assumes 1,000,000 tokens for a model its catalog does not know (its catch-all rule)"),
    "openhands": ("OpenHands", "takes the window from LiteLLM's catalog, which has none for a local model"),
    "nanobot": ("nanobot", "assumes 200,000 tokens (its contextWindowTokens default)"),
    "hermes": ("Hermes", "asks the server itself, else assumes 256,000 tokens and lowers it after a refusal"),
    "letta": ("Letta Code", "assumes 128,000 tokens"),
}
LETTA_WINDOW = 128000  # Letta Code's LOCAL_ENDPOINT_DEFAULT_CONTEXT_WINDOW (also the most it takes)


def unknown_window_note(a, found, model, context, agent):
    """At a start with a model server of your own (FOUND) whose window for MODEL is not known (CONTEXT None): a note
    with what AGENT assumes instead (AGENT_WINDOWS) - it may compact too late (the server refuses or cuts the
    conversation) or too early - and how to set the window; once per agent and start (kept on A). Nothing is
    written for the window then: a guess of sandbox-ai's would be as wrong. Letta Code takes no window from
    sandbox-ai (it reads llama.cpp's /props itself: no note there): for it also a known window under the
    LETTA_WINDOW it assumes.
    Claude Code's note is claude_window_environment's; a public service's models the agents' catalogs know."""
    letta = agent == "letta"
    if agent not in AGENT_WINDOWS or (context and not (letta and context < LETTA_WINDOW)) or \
            (letta and found.get("kind") == "llamacpp") or not local_model_server(found):
        return
    noted = getattr(a, "_window_noted", None)
    if not isinstance(noted, set):
        noted = set()
        try:
            a._window_noted = noted
        except AttributeError:
            pass
    if agent in noted:
        return
    noted.add(agent)
    label, assumes = AGENT_WINDOWS[agent]
    if letta and context:
        text = (f"{model} has a context window of {context} tokens, but {label} {assumes} for a server that is not "
                "llama.cpp and has no setting sandbox-ai can give it: it compacts too late, and the server refuses "
                f"or cuts the conversation. Load the model with {LETTA_WINDOW} tokens or more")
    elif letta:
        text = (f"the context window of {model} is not known; {label} {assumes} for a server that is not llama.cpp "
                "and has no setting sandbox-ai can give it: if the server keeps less, it compacts too late. Load "
                f"the model with {LETTA_WINDOW} tokens or more")
    else:
        text = (f"the context window of {model} is not known (the server does not say it, or is not asked from "
                f"this host); {label} {assumes}, so it may compact too late (the server refuses or cuts the "
                f"conversation) or too early. Set the window: sandbox-ai llm set {found['name']} --model {model} "
                "--param num_ctx=TOKENS (or --llm-param num_ctx=TOKENS for this start)")
    print(printable(f"agent-sandbox: note: --llm {found['name']}: {text}"), file=sys.stderr)


def loop_notes(name, endpoint, given):
    """What `llm set NAME --loop-guard GIVEN` says besides: a layer set while the guard is off acts only once it is
    on; a block count at or below the warn count pauses tool use before the model was ever warned."""
    if not given:
        return []
    own = endpoint.get("loop_guard") or {}
    layers = [text for text in given if "=" in str(text)]
    config = loop_config(endpoint)
    notes = []
    if layers and not config["enabled"]:
        notes.append(f"note: the loop guard of {name} is off (" + ("this server's own setting" if own.get("enabled") is
                     False else "your defaults") + f"): the layers apply once it is on (sandbox-ai llm set {name} "
                     "--loop-guard on)")
    elif config["warn"] and config["block"] and config["block"] <= config["warn"]:
        notes.append(f"note: block ({config['block']}) comes before warn ({config['warn']}): tool use is paused "
                     "before the model was ever warned; a block count above the warn count warns first")
    return notes


def set_params(args, out=print):
    """sandbox-ai llm set NAME [--model MODEL] [--param K=V]... [--force-param K=V]... [--unset K]... [--reset]
    [--loop-guard on|off|N]: the parameters of one model (every model without --model), under the store's lock."""
    if not (args.param or args.force_param or args.unset or args.reset or args.loop_guard or args.evict or
            args.translate or args.memory is not None):
        raise ValueError("llm set: nothing to change (--param, --force-param, --unset, --reset, --loop-guard, "
                         "--evict, --translate or --memory)")
    if args.memory is not None and args.memory != 0 and memory_value(args.memory) is None:
        raise ValueError(f"--memory: the server's memory in GB, 1 to {MEMORY_MAX_GB} (0 forgets it)")
    scope = args.model or "*"
    if scope != "*" and not MODEL_NAME.fullmatch(scope):
        raise ValueError(f"--model: not a model name: {printable(scope)!r}")
    with settings_lock(store_path()):
        store = load_store()
        if args.name not in store["endpoints"]:
            endpoint(args.name)  # its refusal names the known ones
        found = check_record(args.name, store["endpoints"][args.name])
        record = store["endpoints"][args.name]
        params = {key: dict(value) for key, value in (record.get("params") or {}).items()}
        forced = {key: list(value) for key, value in (record.get("forced") or {}).items()}
        values = {} if args.reset else params.get(scope, {})
        strong = set() if args.reset else set(forced.get(scope, []))
        for key in args.unset:
            if key not in PARAMS:
                raise ValueError(f"--unset: unknown parameter {printable(key)!r}")
            values.pop(key, None)
            strong.discard(key)
        for text, force in [(t, False) for t in args.param] + [(t, True) for t in args.force_param]:
            key, value = parse_param(found["kind"], text, "--force-param" if force else "--param")
            values[key] = value
            (strong.add if force else strong.discard)(key)
        params[scope] = values
        forced[scope] = [key for key in values if key in strong]
        record["params"] = {key: value for key, value in params.items() if value}
        record["forced"] = {key: value for key, value in forced.items() if value and key in record["params"]}
        for field in ("params", "forced"):
            if not record[field]:
                record.pop(field)
        if args.loop_guard:
            record["loop_guard"] = parse_loop(args.loop_guard, into=record.get("loop_guard") or {})
            if not record["loop_guard"]:
                record.pop("loop_guard")
        if args.evict == "allow":
            record["evict"] = "allow"
        elif args.evict == "never":
            record.pop("evict", None)
        if args.translate in ("always", "never"):
            record["translate"] = args.translate
        elif args.translate == "auto":
            record.pop("translate", None)
        if args.memory is not None:
            if args.memory:
                record["memory_gb"] = memory_value(args.memory)
            else:
                record.pop("memory_gb", None)
        found = check_record(args.name, record)
        save_store(store)
    for line in describe(found):
        out(line)
    for note in loop_notes(args.name, found, args.loop_guard):
        out(note)
    hint = modelfile_hint(found, args.model, effective_params(found, args.model)[0]) if args.model else None
    if hint:
        out(printable("note: " + hint))
    reported = context_value((found.get("contexts") or {}).get(args.model)) if args.model else None
    chosen = ((found.get("params") or {}).get(scope) or {}).get("num_ctx")
    if chosen and reported and chosen > reported:
        out(f"note: num_ctx {chosen} is larger than the {reported} tokens the server reported for {args.model}: "
            "the agent would be told more than the server keeps")
    return 0


# --- keeping the other models loaded --------------------------------------------------------------------------------
#
# Two sandboxes on different models of one server must not unload each other's model ("evict": "never", the
# default; "allow" leaves it to the server). sandbox-ai's own reads (llm status, models, check, the context window)
# only list (GET) or POST an empty body that names no model: none of them loads one. What unloads models is the server:
#   LM Studio  JIT loading (on by default) loads a model at its first request, and Auto-Evict (on by default,
#              Developer > Server Settings) unloads the models loaded that way before it loads another; models loaded
#              explicitly (lms load, POST /api/v1/models/load) are not affected (LM Studio's docs, "Idle TTL and
#              Auto-Evict"). So with evict never a start loads its model explicitly when no instance of it is loaded
#              (with num_ctx as its context_length), and leaves a loaded one as it is.
#   Ollama     keeps up to OLLAMA_MAX_LOADED_MODELS (default 3 per GPU) and unloads one idle for OLLAMA_KEEP_ALIVE (5
#              minutes) or when memory runs short; its API does not report either setting, and its OpenAI-compatible
#              API has no keep_alive field: llm check says how to set them on the server.
#   llama.cpp  one model per server, in router mode up to --models-max at once (least recently used unloaded).
#   vLLM       one model per server: nothing is unloaded.
EVICT = ("never", "allow")
LOAD_TIMEOUT = 300   # seconds LM Studio may take to load a model at a start (never fatal)


def evict_notes(endpoint):
    """What the server itself does about unloading models, and how to change it there (llm check, the app)."""
    kind, allowed = endpoint["kind"], endpoint.get("evict") == "allow"
    if kind == "lmstudio":
        return ["LM Studio unloads a JIT-loaded model when it JIT-loads another (Auto-Evict, on by default: Developer "
                "> Server Settings); " + ("evict allow: starts leave loading to JIT" if allowed else
                                          "a start loads its model explicitly (not affected by Auto-Evict)")]
    if kind == "ollama":
        return ["Ollama unloads a model idle for OLLAMA_KEEP_ALIVE (default 5m) and when more than "
                "OLLAMA_MAX_LOADED_MODELS (default 3 per GPU) or more than its memory are asked for; its API does not "
                "report them: set OLLAMA_MAX_LOADED_MODELS=2 or more and OLLAMA_KEEP_ALIVE=-1 (or 1h) on the server "
                "so that two sandboxes keep their models"]
    if kind == "llamacpp":
        return ["llama.cpp serves one model; in router mode up to --models-max at once (the least recently used is "
                "unloaded): start it with a --models-max that fits the models you use together"]
    return []


def keep_loaded(endpoint, model, a=None, get=None, client=None, behind_vpn=False, runs=None):
    """evict never (the default): LM Studio loads MODEL explicitly, unless an instance of it is loaded, so that its
    Auto-Evict never unloads it for another sandbox's model. An instance LM Studio has loaded JIT (it carries an idle
    TTL: instance_kept "jit") is said, and when no other running sandbox uses MODEL (RUNS: net.running(), read when
    needed) it is replaced by an explicit one: the JIT instance unloaded first, then MODEL loaded with num_ctx (else
    the JIT instance's context) - never twice in memory (a second load is a second instance, MODEL:2). Returns a note
    (a warning starts with WARNING:), or None; never raises (a model that does not load is loaded by the agent's first
    request, as before). Not from this host for a server behind a VPN."""
    if endpoint["kind"] != "lmstudio" or endpoint.get("evict") == "allow" or endpoint.get("vpn") or behind_vpn or \
            os.environ.get("SANDBOX_AI_LLM_NO_CONTEXT_FETCH") == "1":
        return None
    try:
        # One start at a time per server, from its look at the loaded instances to its load: two starts at once (two
        # windows, a double click) both found the model not loaded and both loaded it - in memory twice (MODEL:2).
        with settings_lock(load_lock_path(endpoint), timeout=2 * LOAD_TIMEOUT + UNLOAD_TIMEOUT):
            return load_ahead(endpoint, model, a, get, client, runs)
    except Exception as exc:  # noqa: BLE001 - never fatal
        return f"LM Studio: {model} not loaded ahead ({printable(exc)[:200]}): left to JIT loading"


def load_lock_path(endpoint):
    """The file whose lock (filelock: FILE.lock) one start holds while it loads a model on ENDPOINT's server (its URL:
    two endpoints of one server share it)."""
    import hashlib
    digest = hashlib.sha256(str(endpoint.get("url") or endpoint.get("name")).encode("utf-8", "replace")).hexdigest()
    return ca_dir() / "loading" / digest[:24]


def load_ahead(endpoint, model, a, get, client, runs):
    """keep_loaded's work, under its lock."""
    client = client or Client(endpoint, get, timeout=LOAD_TIMEOUT)
    native = lmstudio_native(client.json)
    if not native:
        return f"LM Studio's /api/v1/models (0.4 or later) does not answer: {model} is left to JIT loading"
    found = native.get(model)
    if found is None:
        return None  # an instance id or a model LM Studio does not list: its own JIT loading
    instances = [i for i in found.get("loaded_instances") or [] if isinstance(i, dict)]
    override = start_params(a, endpoint)[0] if a is not None else None
    values = effective_params(endpoint, model, override)[0]
    most = context_value(found.get("max_context_length"))
    if values.get("num_ctx") and most and "num_ctx" not in effective_params(endpoint, model, override, False)[0]:
        values["num_ctx"] = min(values["num_ctx"], most)  # the profile's window: at most what the model takes
    if not instances:
        status, _, refused = lmstudio_load(client, model, values.get("num_ctx"), values)
        if status >= 300:
            return f"LM Studio did not load {model} (HTTP {status}): left to JIT loading"
        return f"LM Studio loaded {model} for this start (not JIT: Auto-Evict leaves it loaded; unload it in LM " \
               "Studio or with lms unload)" + (f"; {refused}" if refused else "")
    if any(instance_kept("lmstudio", i) != "jit" for i in instances):
        return None  # loaded explicitly (or LM Studio does not say how): left as it is
    warning = f"WARNING: LM Studio has {model} loaded JIT (idle TTL): {JIT_WARNING}"
    users = model_users(endpoint, runs, exclude=getattr(a, "run_id", None)).get(model)
    if users:
        return f"{warning}. The running sandbox(es) {', '.join(users)} use it, so it is left as it is; " \
               f"sandbox-ai llm load {endpoint['name']} {model} --force loads it explicitly"
    context = values.get("num_ctx") or next((instance_context(i) for i in instances if instance_context(i)), None)
    for instance in instances:
        status, _ = client.call("/api/v1/models/unload", {"instance_id": instance.get("id") or model})
        if status >= 300:
            return f"{warning}. Its JIT instance did not unload (HTTP {status}): left as it is"
    status, _, refused = lmstudio_load(client, model, context, values)
    if status >= 300:
        return f"{warning}. Its JIT instance was unloaded, but LM Studio did not load {model} explicitly (HTTP " \
               f"{status}): the agent's first request loads it JIT again"
    told = f" (context {context})" if context else ""
    return f"LM Studio had {model} loaded JIT (Auto-Evict could unload it for another sandbox's model); no other " \
           f"running sandbox uses it: loaded explicitly for this start{told}, the JIT instance unloaded first, " \
           "so the model is never in memory twice" + (f"; {refused}" if refused else "")


# --- the models a server has loaded; loading and unloading them (llm loaded, load, unload) --------------------------
#
# What each server's API offers, checked against its documentation (November 2026):
#   LM Studio 0.4  GET /api/v1/models: per model its loaded_instances [{id, config: {context_length, ...}}]
#                  POST /api/v1/models/load {model, context_length?, ...} -> {type, instance_id, load_time_seconds,
#                  status "loaded"}; POST /api/v1/models/unload {instance_id} -> {instance_id}.
#                  Not in its documentation, seen by others' live tests (0.4.26): an instance with an idle TTL (loaded
#                  JIT, or with lms load --ttl) carries remaining_ttl_seconds, one loaded without a TTL (REST, lms load)
#                  has none; the load endpoint refuses keys it does not know (a "ttl" too: HTTP 400
#                  "unrecognized_keys"); a second load of a model is a second instance (MODEL:2), in memory twice.
#   Ollama         GET /api/ps: models [{name, model, size, size_vram, expires_at, context_length (newer versions)}];
#                  POST /api/generate {model} without a prompt loads it (done_reason "load"), with keep_alive 0
#                  unloads it ("unload"); keep_alive in seconds, negative: until it is unloaded (its FAQ), options
#                  num_ctx the context it is loaded with. Each request sets the time again (its keep_alive, else
#                  OLLAMA_KEEP_ALIVE): the agents' OpenAI-compatible requests carry none.
#   llama.cpp      router mode (llama-server --models-dir or --models-preset): /v1/models with status.value per model
#                  (loaded, loading, unloaded, sleeping, ...), POST /models/load {model} and POST /models/unload {model}
#                  -> {success: true}; no context or TTL at the load (the router's arguments decide). One model else.
#   vLLM           serves the model it was started with: nothing to load or unload.
JIT_WARNING = "LM Studio may unload it when another sandbox's model is loaded: Auto-Evict; see Help > Keeping models " \
              "loaded"
# How a loaded instance stays loaded (llm loaded --json "kept"):
KEPT = {"explicit": "loaded explicitly: stays until it is unloaded",
        "jit": "JIT (idle TTL): LM Studio unloads it when idle, and Auto-Evict when it JIT-loads another model",
        "timed": "until idle for its keep_alive (expires_at), or memory runs short",
        "router": "the router unloads the least recently used beyond --models-max or its memory",
        "server": "served for as long as the server runs"}
FOREVER_YEARS = 50  # Ollama's keep_alive -1: an expires_at hundreds of years ahead
UNLOAD_TIMEOUT = 60


def load_net_module():
    spec = importlib.util.spec_from_file_location("sandbox_net_llm", HERE / "net.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def running_runs():
    """{run: record} of the sandboxes running now (sandbox-ai net's registry); {} where it cannot be read."""
    try:
        return load_net_module().running()
    except Exception:  # noqa: BLE001 - who uses a model is said where it is known
        return {}


def model_users(endpoint, runs=None, exclude=None):
    """{model: [the running sandboxes that use it]} on ENDPOINT: those started with --llm NAME[:MODEL,...] of it (the
    models named; none named: the endpoint's model). RUNS: {run: record} (net.running() when None); EXCLUDE: a run id
    left out (the start asking)."""
    found = {}
    for run, record in (running_runs() if runs is None else runs).items():
        if not isinstance(record, dict) or (exclude and exclude in (run, record.get("run"))):
            continue
        try:
            name, models = parse_models(record.get("llm")) if isinstance(record.get("llm"), str) else (None, [])
        except ValueError:
            continue
        if name != endpoint["name"]:
            continue
        label = printable(str(record.get("name") or record.get("session") or run))[:64]
        for model in models or ([endpoint["model"]] if endpoint.get("model") else []):
            found.setdefault(model, [])
            if label not in found[model]:
                found[model].append(label)
    return found


def instance_ttl(instance):
    """The seconds LM Studio says an instance stays loaded while idle (remaining_ttl_seconds), or None."""
    for where in (instance, instance.get("config") if isinstance(instance.get("config"), dict) else {}):
        value = where.get("remaining_ttl_seconds")
        if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 1 << 40:
            return int(value)
    return None


def instance_context(instance):
    config = instance.get("config") if isinstance(instance.get("config"), dict) else {}
    return context_value(config.get("context_length"))


def instance_kept(kind, instance):
    """How a loaded instance stays loaded (KEPT): for LM Studio "jit" with an idle TTL, else "explicit"."""
    if kind == "lmstudio":
        return "jit" if instance_ttl(instance) is not None else "explicit"
    return None


def forever(expires):
    """Whether an Ollama expires_at is so far ahead that the model stays until it is unloaded (keep_alive -1)."""
    match = re.match(r"(\d{4})-", expires) if isinstance(expires, str) else None
    return bool(match) and int(match[1]) >= time.gmtime().tm_year + FOREVER_YEARS


def lmstudio_load_body(model, context=None, values=None):
    """POST /api/v1/models/load's body: only keys LM Studio knows (it refuses others): the context window, parallel
    1 and, of VALUES (the effective parameters), flash_attention and offload_kv_cache_to_gpu. parallel: LM Studio's
    default 4 keeps no prompt cache for several models (gpt-oss, Nemotron MLX: every agent step read the whole
    conversation again, 22-32 s at 12k tokens instead of 0.3-0.5 s, research 2026-11-15); an agent sends one request
    at a time, so 1 costs it nothing (a second agent on the same model waits its turn)."""
    return {"model": model, **({"context_length": context} if context else {}), "parallel": 1,
            **{key: values[key] for key in ("flash_attention", "offload_kv_cache_to_gpu")
               if isinstance((values or {}).get(key), bool)}}


PARALLEL_REFUSED = 'this LM Studio does not know "parallel" (its load endpoint refused it: an older version): ' \
    "loaded without it, so with LM Studio's default of 4 parallel requests, which keeps no prompt cache for some " \
    "models (every agent step reads the whole conversation again); update LM Studio to 0.4 or later"


def lmstudio_load(client, model, context=None, values=None):
    """POST /api/v1/models/load (lmstudio_load_body) with CLIENT.call: (status, bytes, note). An LM Studio that does
    not know "parallel" (a 4xx whose answer names the key; not 401/403, a refused API key) is sent the load once more
    without it; NOTE then says so (PARALLEL_REFUSED), else None. Any other refusal is the answer as it is."""
    body = lmstudio_load_body(model, context, values)
    status, data = client.call("/api/v1/models/load", body)
    if 400 <= status < 500 and status not in (401, 403) and isinstance(data, bytes) and \
            b"parallel" in data[:65536].lower():
        body.pop("parallel", None)
        status, data = client.call("/api/v1/models/load", body)
        return status, data, PARALLEL_REFUSED
    return status, data, None


def lmstudio_load_json(client, model, context=None, values=None):
    """lmstudio_load for `llm load`: (the JSON answer, note); ValueError as Client.json says it (never a secret)."""
    where = f"{client.endpoint['url']}/api/v1/models/load"
    try:
        status, data, refused = lmstudio_load(client, model, context, values)
    except OSError as exc:
        raise ValueError(f"{where}: {printable(getattr(exc, 'reason', exc))}") from None
    if status in (401, 403):
        raise ValueError(f"{where}: the server refused the key (HTTP {status})")
    if status != 200:
        raise ValueError(f"{where}: HTTP {status}")
    try:
        return json.loads(data), refused
    except (ValueError, RecursionError):
        raise ValueError(f"{where}: not JSON") from None


def loaded_raw(kind, fetch):
    """What a server of KIND has loaded now: {"instances": [{model, instance, context?, size?, memory_bytes?,
    vram_bytes?, ram_bytes?, kept?, ttl_seconds?, expires_at?, state?}], "reported_by": [...], "load": bool,
    "unload": bool} (load/unload: whether its API can). Untrusted: see clean_loaded. ValueError: no answer."""
    instances = []
    if kind == "lmstudio":
        listed = fetch("/api/v1/models")["models"]
        for m in listed if isinstance(listed, list) else []:
            if not isinstance(m, dict) or not isinstance(m.get("key"), str):
                continue
            for instance in m.get("loaded_instances") or []:
                if not isinstance(instance, dict):
                    continue
                instances.append({"model": m["key"], "instance": instance.get("id") or m["key"],
                                  "context": instance_context(instance), "size": count(m.get("size_bytes")),
                                  "kept": instance_kept(kind, instance), "ttl_seconds": instance_ttl(instance),
                                  "type": m.get("type")})
        return {"instances": instances, "reported_by": ["LM Studio /api/v1/models"], "load": True, "unload": True}
    if kind == "ollama":
        tags = optional(fetch, "/api/tags", {})
        sizes = {m.get("name"): m.get("size") for m in (tags.get("models") if isinstance(tags, dict) else None) or []
                 if isinstance(m, dict)}
        for m in fetch("/api/ps")["models"] or []:
            if not isinstance(m, dict):
                continue
            memory, vram = count(m.get("size")), count(m.get("size_vram"))
            expires = m.get("expires_at")
            instances.append({"model": m.get("name"), "instance": m.get("name"),
                              "size": count(sizes.get(m.get("name"))),
                              "memory_bytes": memory, "vram_bytes": vram,
                              "ram_bytes": memory - vram if memory is not None and vram is not None and memory >= vram
                              else None, "context": context_value(m.get("context_length")),
                              "kept": "explicit" if forever(expires) else "timed",
                              "expires_at": None if forever(expires) else expires})
        return {"instances": instances, "reported_by": ["Ollama /api/ps"], "load": True, "unload": True}
    if kind == "llamacpp":
        answer = fetch("/v1/models")
        data = [m for m in answer["data"] if isinstance(m, dict)]
        router = any(isinstance(m.get("status"), dict) for m in data)
        props = None if router else optional(fetch, "/props")
        for m in data:
            status = m.get("status") if isinstance(m.get("status"), dict) else {}
            state = status.get("value") if isinstance(status.get("value"), str) else None
            if router and state not in ("loaded", "loading", "sleeping"):
                continue
            memory = m.get("memory") if isinstance(m.get("memory"), dict) else {}
            effective = memory.get("effective") if isinstance(memory.get("effective"), dict) else {}
            meta = m.get("meta") if isinstance(m.get("meta"), dict) else {}
            entry = {"model": m.get("id"), "instance": m.get("id"), "size": count(meta.get("size")),
                     "context": context_value(effective.get("n_ctx")) or argument_context(status.get("args")),
                     "kept": "router" if router else "server", "state": state if router else None}
            vram = ram = 0
            for device in effective.get("devices") or []:
                if isinstance(device, dict):
                    used = sum(count(device.get(k)) or 0 for k in ("model", "context", "compute"))
                    if device.get("kind") == "host":
                        ram += used
                    else:
                        vram += used
            if effective.get("devices"):
                entry.update(vram_bytes=vram, ram_bytes=ram, memory_bytes=vram + ram)
            if not router and isinstance(props, dict) and not entry["context"]:
                settings = props.get("default_generation_settings")
                entry["context"] = context_value(settings.get("n_ctx")) if isinstance(settings, dict) else None
            instances.append(entry)
        return {"instances": instances, "reported_by": ["llama.cpp /v1/models"], "load": router, "unload": router}
    if kind == "vllm":
        for m in fetch("/v1/models")["data"]:
            if isinstance(m, dict):
                instances.append({"model": m.get("id"), "instance": m.get("id"),
                                  "context": context_value(m.get("max_model_len")), "kept": "server"})
        return {"instances": instances, "reported_by": ["vLLM /v1/models"], "load": False, "unload": False}
    return {"instances": None, "reported_by": [], "load": False, "unload": False}


def argument_context(args):
    """The context a llama.cpp router started a model with (its status args: -c N, --ctx-size N, -ctx N)."""
    if not isinstance(args, list):
        return None
    for index, arg in enumerate(args[:-1]):
        if arg in ("-c", "--ctx-size", "-ctx") and isinstance(args[index + 1], str) and args[index + 1].isdigit():
            return context_value(int(args[index + 1]))
    return None


def clean_loaded(answer):
    """A loaded_raw answer checked: names as models are named, numbers where numbers belong, texts terminal-safe."""
    instances = None
    if isinstance(answer.get("instances"), list):
        instances = []
        for raw in answer["instances"][:200]:
            model, instance = raw.get("model"), raw.get("instance")
            if not isinstance(model, str) or not MODEL_NAME.fullmatch(model):
                continue
            item = {"model": model, "instance": instance if isinstance(instance, str) and
                    MODEL_NAME.fullmatch(instance) else model}
            for key in ("size", "memory_bytes", "vram_bytes", "ram_bytes", "ttl_seconds"):
                if count(raw.get(key)) is not None:
                    item[key] = raw[key]
            if context_value(raw.get("context")):
                item["context"] = raw["context"]
            if raw.get("kept") in KEPT:
                item["kept"] = raw["kept"]
            if isinstance(raw.get("expires_at"), str) and raw["expires_at"].strip():
                item["expires_at"] = printable(raw["expires_at"].strip())[:40]
            for key in ("state", "type"):
                if isinstance(raw.get(key), str) and re.fullmatch(r"[a-z_-]{1,20}", raw[key]):
                    item[key] = raw[key]
            instances.append(item)
    return {"instances": instances, "reported_by": [v for v in answer.get("reported_by") or [] if isinstance(v, str)],
            "load": bool(answer.get("load")), "unload": bool(answer.get("unload"))}


def endpoint_loaded(endpoint, client, runs=None):
    """`llm loaded NAME --json`: {name, kind, url, read_at, instances (None: not reported), reported_by, load, unload,
    used_by: {model: [running sandboxes]}, kept: KEPT}; ValueError when the server does not answer."""
    try:
        found = clean_loaded(loaded_raw(endpoint["kind"], client.json))
    except (OSError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"unexpected answer from the {KINDS[endpoint['kind']]['label']}: {printable(exc)}") from None
    users = model_users(endpoint, runs)
    return {"name": endpoint["name"], "kind": endpoint["kind"], "url": endpoint["url"], "read_at": now_text(),
            **found, "used_by": {model: names for model, names in users.items()}, "kept": KEPT,
            "jit_warning": JIT_WARNING}


def loaded_lines(entry):
    """`llm loaded NAME` as text."""
    lines = [f"{entry['name']}: {KINDS[entry['kind']]['label']} at {entry['url']} (read {entry['read_at']})"]
    if entry["instances"] is None:
        return lines + ["  what is loaded is not reported by its API"]
    if not entry["instances"]:
        lines.append("  no model loaded")
    for item in entry["instances"]:
        parts = []
        if item["instance"] != item["model"]:
            parts.append(f"instance {item['instance']}")
        if item.get("context"):
            parts.append(f"context {item['context']}")
        if item.get("memory_bytes") is not None:
            split = [f"{format_size(item[k])} {label}" for k, label in (("vram_bytes", "VRAM"), ("ram_bytes", "RAM"))
                     if item.get(k) is not None]
            parts.append(f"{format_size(item['memory_bytes'])} in memory" + (f" ({', '.join(split)})" if split else ""))
        elif item.get("size") is not None:
            parts.append(f"size {format_size(item['size'])}")
        if item.get("state") and item["state"] != "loaded":
            parts.append(item["state"])
        kept = item.get("kept")
        if kept == "jit":
            parts.append(f"JIT, unloaded after {item['ttl_seconds']} s idle" if item.get("ttl_seconds") is not None
                         else "JIT")
        elif kept == "explicit":
            parts.append("explicit (stays until unloaded)")
        elif kept == "timed" and item.get("expires_at"):
            parts.append(f"unloaded at {textout().zoned_local_time(item['expires_at'])} unless used")
        users = entry["used_by"].get(item["model"])
        if users:
            parts.append(f"used by {', '.join(users)}")
        lines.append(f"  {item['model']}" + (f"  {', '.join(parts)}" if parts else ""))
        if kept == "jit":
            lines.append(f"    {JIT_WARNING}")
    if not entry["load"]:
        lines.append(f"  the {KINDS[entry['kind']]['label']}'s API loads and unloads no model"
                     + (" (llama.cpp: only in router mode)" if entry["kind"] == "llamacpp" else ""))
    return [printable(line) for line in lines]


def in_use_refusal(endpoint, model, users, what):
    return f"{model} on {endpoint['name']} is used by the running sandbox(es) {', '.join(users)}: {what} would " \
           f"take it from them (their next request loads it again, or fails); --force does it all the same"


def taken_anyway(endpoint, model, users, what, read=None, terminal=None):
    """WHAT (unloading MODEL, loading it again) while the running sandboxes USERS use it: on a terminal asked once - No
    first, it takes the model from them - and then done as --force does it. True when it is to be done; else the
    refusal (in_use_refusal) is raised. Before, the refusal named --force to type and the command again (dead-end
    round R19)."""
    if fixes_module().choice_asked(f"{model} on {endpoint['name']} is used by the running sandbox(es) "
                                   f"{', '.join(users)}: {what} all the same (their next request loads it again, "
                                   "or fails)", read, terminal):
        return True
    raise ValueError(in_use_refusal(endpoint, model, users, what))


PULL_TIMEOUT = 6 * 3600  # seconds a model's download on its server may take (llm load --pull)


def ollama_pulled(client, model, pull=None, out=print, read=None, terminal=None):
    """A MODEL Ollama has not, pulled on its server through the endpoint's own API (POST /api/pull: it runs where
    the model server is): with PULL (llm load --pull), else asked once on a terminal - No first, a download of
    gigabytes. True: it has it now. False without a terminal or declined (dead-end audit r2, C25)."""
    if not pull:
        fixes = fixes_module()
        if not (fixes.on_terminal() if terminal is None else terminal) or fixes.answer(
                f"Ollama has no model {printable(model)}: pull it on the server now (a download)? [y/N]",
                read) not in fixes.YES[1:5]:
            return False
    out(printable(f"pulling {model} on the server (a download: it can take long)…"))
    before, client.timeout = client.timeout, PULL_TIMEOUT
    try:
        answer = client.json("/api/pull", body={"model": model, "stream": False})
    finally:
        client.timeout = before
    if isinstance(answer, dict) and answer.get("error"):
        raise ValueError(f"Ollama did not pull {printable(model)}: {printable(str(answer['error'])[:300])}")
    return True


def load_model(endpoint, model, client, context=None, ttl=None, force=False, runs=None, out=print, pull=None):
    """`llm load NAME MODEL [--context N] [--ttl S] [--force]`: MODEL loaded explicitly (it stays until unloaded;
    Ollama with --ttl: S seconds idle). A JIT instance (LM Studio) is replaced: unloaded first, so the model is never in
    memory twice - refused while a running sandbox uses it, unless FORCE. Without --context the num_ctx of the model's
    parameters (llm set) applies, as at a start. Returns the exit status."""
    kind, label = endpoint["kind"], KINDS[endpoint["kind"]]["label"]
    if kind not in ("lmstudio", "ollama", "llamacpp"):
        why = "it serves the model it was started with" if kind == "vllm" else "its API has no way to"
        raise ValueError(f"the {label} loads no model on request ({why})")
    if ttl is not None and kind != "ollama":
        raise ValueError(f"--ttl: the {label}'s API takes no time to keep a model at loading"
                         + (" (its load endpoint refuses it: lms load --ttl S on the server's machine sets one)"
                            if kind == "lmstudio" else ""))
    if context is not None and kind == "llamacpp":
        raise ValueError("--context: llama.cpp's router loads a model with the arguments of its --models-preset "
                         "(ctx-size); its load endpoint takes none")
    values = effective_params(endpoint, model)[0]
    if context is None:
        context = values.get("num_ctx")
    if ttl is None and kind == "ollama" and isinstance(values.get("keep_alive"), int):
        ttl = values["keep_alive"]  # the server's keep_alive (llm set --param keep_alive=S), else until unloaded
    current = clean_loaded(loaded_raw(kind, client.json))
    mine = [item for item in current["instances"] or [] if item["model"] == model]
    users = model_users(endpoint, runs).get(model) or []
    if kind == "lmstudio":
        native = lmstudio_native(client.json)
        if model not in native:
            raise ValueError(f"LM Studio lists no model {model} (sandbox-ai llm models {endpoint['name']})")
        explicit = [item for item in mine if item.get("kept") == "explicit"]
        have = explicit[0].get("context") if explicit else None
        if explicit and context and have and context != have:
            instance = explicit[0]["instance"]
            if users and not force:
                force = taken_anyway(endpoint, model, users, f"loading it again with context {context}")
            # (unloaded and loaded with CONTEXT when asked - No first - dead-end r9 s5a: the unload was a line to
            # type, then the load again)
            if not fixes_module().choice_asked(f"{model} is loaded explicitly with context {have} ({instance}): "
                                               f"unload it and load it with {context}"):
                raise ValueError(f"{model} is loaded explicitly with context {have} (instance {instance}): unload it "
                                 f"first (sandbox-ai llm unload {endpoint['name']} {instance}) to load it with "
                                 f"{context}; a second load would hold it in memory twice")
            client.json("/api/v1/models/unload", body={"instance_id": instance})
            out(printable(f"unloaded {instance} (context {have})"))
            mine = [item for item in mine if item.get("instance") != instance]
        elif explicit:
            out(f"{model} is loaded explicitly already (instance {explicit[0]['instance']}"
                + (f", context {have}" if have else "") + "): it stays until it is unloaded")
            return 0
        if mine and users and not force:
            force = taken_anyway(endpoint, model, users, "reloading it")
        context = context or next((item["context"] for item in mine if item.get("context")), None)
        for item in mine:  # JIT: unloaded first, never two copies in memory
            client.json("/api/v1/models/unload", body={"instance_id": item["instance"]})
            out(f"unloaded the JIT instance {item['instance']} (LM Studio may unload it: Auto-Evict)")
        answer, refused = lmstudio_load_json(client, model, context, values)
        instance = answer.get("instance_id") if isinstance(answer, dict) else None
        out(printable(f"loaded {model} explicitly" + (f" as {instance}" if isinstance(instance, str) else "")
                      + (f", context {context}" if context else "") + ": it stays until it is unloaded (Auto-Evict "
                      "leaves it)"))
        if refused:
            out(printable(f"note: {refused}"))
        return 0
    if kind == "ollama":
        tags = [m.get("name") for m in client.json("/api/tags").get("models") or [] if isinstance(m, dict)]
        if model not in tags and not ollama_pulled(client, model, pull, out):
            raise ValueError(f"Ollama has no model {model} (ollama pull {model} on the server first, or: sandbox-ai "
                             f"llm load {endpoint['name']} {model} --pull)")
        have = next((item.get("context") for item in mine if item.get("context")), None)
        if mine and users and not force and context and have and context != have:
            force = taken_anyway(endpoint, model, users, f"loading it again with context {context}")
        body = {"model": model, "keep_alive": ttl if ttl is not None else -1, "stream": False}
        if context:
            body["options"] = {"num_ctx": context}
        answer = client.json("/api/generate", body=body)
        if not isinstance(answer, dict) or not answer.get("done"):
            raise ValueError(f"Ollama did not say it loaded {model}")
        out(printable(f"loaded {model}" + (f", context {context}" if context else "")
                      + (f": unloaded after {ttl} s idle" if ttl is not None else ": it stays until it is unloaded")))
        out("note: each request sets Ollama's time again, and the agents' requests carry no keep_alive: with "
            "OLLAMA_KEEP_ALIVE=-1 on the server it stays after their requests too")
        return 0
    if not current["load"]:
        raise ValueError("this llama.cpp server is not in router mode (--models-dir or --models-preset): it serves "
                         "the one model it was started with")
    if mine and mine[0].get("state") in ("loaded", "loading"):
        out(f"{model} is {mine[0]['state']} already")
        return 0
    answer = client.json("/models/load", body={"model": model})
    if not isinstance(answer, dict) or answer.get("success") is not True:
        raise ValueError(f"llama.cpp's router did not load {model}")
    out(f"llama.cpp's router loads {model} (the least recently used model goes beyond --models-max)")
    return 0


def unload_model(endpoint, target, client, force=False, runs=None, out=print):
    """`llm unload NAME MODEL|INSTANCE [--force]`: refused while a running sandbox uses the model, unless FORCE.
    Returns the exit status."""
    kind, label = endpoint["kind"], KINDS[endpoint["kind"]]["label"]
    if kind not in ("lmstudio", "ollama", "llamacpp"):
        raise ValueError(f"the {label} unloads no model on request (its API has no way to)")
    current = clean_loaded(loaded_raw(kind, client.json))
    if not current["unload"]:
        raise ValueError("this llama.cpp server is not in router mode: it serves the one model it was started with")
    # A model's name: every instance of it (LM Studio names the first instance as the model); else one instance.
    chosen = [item for item in current["instances"] or [] if item["model"] == target] or \
        [item for item in current["instances"] or [] if item["instance"] == target]
    if not chosen:
        out(f"{target} is not loaded on {endpoint['name']}")
        return 1
    model = chosen[0]["model"]
    users = model_users(endpoint, runs).get(model) or []
    if users and not force:
        force = taken_anyway(endpoint, model, users, "unloading it")
    for item in chosen:
        if kind == "lmstudio":
            client.json("/api/v1/models/unload", body={"instance_id": item["instance"]})
        elif kind == "ollama":
            client.json("/api/generate", body={"model": item["model"], "keep_alive": 0, "stream": False})
        else:
            answer = client.json("/models/unload", body={"model": item["model"]})
            if not isinstance(answer, dict) or answer.get("success") is not True:
                raise ValueError(f"llama.cpp's router did not unload {item['model']}")
        out(printable(f"unloaded {item['instance']}" + (f" (used by {', '.join(users)})" if users else "")))
    return 0


def manage(args, out=print, get=None, runs=None):
    """sandbox-ai llm loaded|load|unload: from this host, or through the endpoint's VPN (llm add --vpn) as llm models
    reaches it; the same Client (the key only where llm add accepts it, no redirect followed)."""
    found = endpoint(args.name)
    model = getattr(args, "model", None)
    if model is not None and not MODEL_NAME.fullmatch(model):
        raise ValueError(f"not a model name: {printable(model)!r}")
    context, ttl = getattr(args, "context", None), getattr(args, "ttl", None)
    if context is not None and not context_value(context):
        raise ValueError(f"--context: {CONTEXT_RANGE[0]} to {CONTEXT_RANGE[1]} tokens")
    if ttl is not None and not 1 <= ttl <= 10 ** 8:
        raise ValueError("--ttl: 1 or more seconds (without it the model stays until it is unloaded)")
    timeout = LOAD_TIMEOUT if args.command == "load" else UNLOAD_TIMEOUT if args.command == "unload" else TIMEOUT
    runs = running_runs() if runs is None else runs
    with through_vpn(found) as tunnel:
        client = VPNClient(found, tunnel, get, timeout=timeout) if tunnel else Client(found, get, timeout=timeout)
        if args.command == "loaded":
            entry = endpoint_loaded(found, client, runs)
            for line in [json.dumps(entry, indent=2)] if args.json else loaded_lines(entry):
                out(line)
            return 0
        try:
            if args.command == "load":
                return load_model(found, model, client, context, ttl, args.force, runs, out,
                                  pull=getattr(args, "pull", False))
            return unload_model(found, model, client, args.force, runs, out)
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"unexpected answer from the {KINDS[found['kind']]['label']}: {printable(exc)}") from None


def where_sent(kind, key, apis):
    """Where KEY goes for a server of KIND, in words."""
    if apis:
        return ", ".join(apis)
    if key in MODELFILE_ONLY.get(kind, ()):
        return "Modelfile only"
    if key in LOAD_ONLY.get(kind, ()) and key != "num_ctx":
        return "at the model's load"
    return "the agents' configuration only" + (" and the model's load" if key in LOAD_ONLY.get(kind, ()) else "")


def server_only(kind):
    """[{"setting", "where"}] of what only the server's own start or settings decide for KIND (shown, never set)."""
    return [{"setting": setting, "where": where} for setting, where in SERVER_ONLY.get(kind, ())]


def params_catalogue(kind=None):
    """`llm params --json`: every parameter with its type, range, help and the kinds (and APIs) that take it."""
    found = []
    for key, (kind_of, low, high, text) in PARAMS.items():
        kinds = [k for k in KINDS if key in kind_params(k)]
        if kind and kind not in kinds:
            continue
        found.append({"name": key, "type": {float: "float", int: "int", bool: "bool"}[kind_of], "min": low,
                      "max": high, "help": text, "kinds": kinds,
                      "sent": {k: [api for api, keys in SENT[k].items() if key in keys] for k in kinds},
                      "ceiling": key == "max_tokens", "never_sent": key in AGENT_ONLY,
                      "at_load": [k for k in kinds if key in LOAD_ONLY.get(k, ())]})
    return found


# --- finding servers -------------------------------------------------------------------------------------------
#
# llm detect (and both wizards) look for servers at a few addresses only: this host's loopback and the addresses
# the human names (never a network range, never an address of its own choosing), on the usual ports of each kind.
# Each look is one read-only GET of the model listing, without a proxy, with a short timeout; nothing else is sent,
# and no network is scanned.

DETECT_PORTS = (("ollama", 11434), ("lmstudio", 1234), ("llamacpp", 8080), ("vllm", 8000))
DETECT_TIMEOUT = 1.5


def lan_address():
    """This host's outward-facing IPv4 address, or None; no packet is sent (a UDP socket only picks the route)."""
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
    except OSError:
        return None


def plain_fetch(url, timeout=DETECT_TIMEOUT):
    """The JSON of GET URL: no proxy (a local server is never reached through one), no redirects."""
    import urllib.request
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), handlers()[0]())
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "sandbox-ai"})
    with opener.open(request, timeout=timeout) as response:
        return json.loads(response.read(RESPONSE_LIMIT + 1)[:RESPONSE_LIMIT])


def host_form(host):
    return f"[{host}]" if ":" in host else host


def identify(host, port, fetch=plain_fetch, kind=None, hint=None):
    """(kind, models) of the server at HOST:PORT: Ollama by /api/tags, any other by /v1/models (HINT, else the kind
    its port usually has, or what "owned_by" names); KIND: only that kind is tried. ValueError when nothing answers
    so."""
    base = f"http://{host_form(host)}:{port}"
    usual = hint or next((name for name, number in DETECT_PORTS if number == port), "openai-compatible")
    tried = [kind] if kind else [usual] + (["ollama"] if usual != "ollama" else ["openai-compatible"])
    problems = []
    for candidate in dict.fromkeys(tried):
        try:
            if candidate != "ollama" and not kind:
                answer = fetch(base + "/v1/models")
                owners = {str(m.get("owned_by", "")).lower() for m in answer.get("data", []) if isinstance(m, dict)}
                if "vllm" in owners:
                    candidate = "vllm"
                elif owners & {"llamacpp", "llama.cpp"}:
                    candidate = "llamacpp"
            return candidate, discover(candidate, lambda path: fetch(base + path))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            problems.append(f"{candidate}: {printable(getattr(exc, 'reason', exc))}")
    raise ValueError(f"no LLM server answers at {host}:{port} ({'; '.join(problems)})")


def detect_addresses(extra=()):
    """The addresses llm detect looks at: this host's loopback, then EXTRA, the ones the human names (each
    once). This host's LAN address only when named: a look there may reach the network's own policy."""
    found = ["127.0.0.1", *extra]
    return list(dict.fromkeys(address for address in found if address))


def detect(addresses=None, fetch=plain_fetch, ports=None):
    """[{kind, host, port, url, models}] of the servers that answer at ADDRESSES (default: detect_addresses()) on
    the usual PORTS ((kind, port) pairs), looked at in parallel. Addresses only: no name is resolved."""
    import concurrent.futures
    addresses = list(addresses or detect_addresses())
    for address in addresses:
        try:
            ipaddress.ip_address(address)
        except ValueError:
            raise ValueError(f"llm detect looks at IP addresses only: {printable(address)!r}") from None
    targets = [(host, kind, port) for host in addresses for kind, port in (ports or DETECT_PORTS)]

    def look(target):
        host, kind, port = target
        try:
            found, models = identify(host, port, fetch, hint=kind)
        except ValueError:
            return None
        return {"kind": found, "host": host, "port": port, "url": f"http://{host_form(host)}:{port}",
                "models": models}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(16, max(1, len(targets)))) as pool:
        return [entry for entry in pool.map(look, targets) if entry]


def suggested_name(kind, host, taken=()):
    """A name for a server found at HOST: its kind, with the host's last part when it is not this host."""
    base = kind if host in LOOPBACK_HOSTS else f"{kind}-{host.replace(':', '.').rsplit('.', 1)[-1] or 'lan'}"
    name, number = base[:32], 2
    while name in taken:
        name, number = f"{base[:29]}-{number}", number + 1
    return name


def register(name, kind, url, out=print, replace=False, models=None):
    """sandbox-ai llm add NAME --kind KIND --url URL (checked as the command checks it), then MODELS remembered;
    the checked endpoint."""
    args = argparse.Namespace(name=name, kind=kind, url=url, api_key_secret=None, header_secret=[], ca=None,
                              no_ca=False, vpn=None, model=None, anthropic=False, insecure_http=False, replace=replace)
    with settings_lock(store_path()):  # from reading the store to writing it back, as the command
        add(args, out)
    if models is not None:
        remember_models(name, [m["name"] for m in models],
                        {m["name"]: m["context"] for m in models if m.get("context")})
    return endpoint(name)


# --- which agent can use which server --------------------------------------------------------------------

# Servers with the Anthropic Messages API (POST /v1/messages), which Claude Code needs, and since when:
# Ollama 0.14.0 (2026-01-10), LM Studio 0.4.1 (2026-01-30), llama.cpp b7187 (2025-11-28, PR #17570),
# vLLM 0.11.1 (2025-11-18). Any other server only when added with --anthropic (e.g. a LiteLLM gateway).
ANTHROPIC_SINCE = {"ollama": "Ollama 0.14.0", "lmstudio": "LM Studio 0.4.1", "llamacpp": "llama.cpp b7187",
                   "vllm": "vLLM 0.11.1"}
