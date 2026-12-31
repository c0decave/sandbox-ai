# Part 3 of 4 of sandbox/llm.py: not a module. llm.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of llm.py.
def anthropic_api(endpoint):
    """Whether the endpoint offers the Anthropic Messages API: the kinds that have it, an endpoint marked with
    --anthropic, and a cloud provider that has it (OpenRouter, Melious) whether or not it was marked."""
    if endpoint.get("anthropic", False) or "messages" in (endpoint.get("native") or ()):
        return True  # (your --anthropic is your word; what a check found, the fact)
    if "messages" in (endpoint.get("native_not") or ()):
        return False  # a check found none: a server older than the kind's ANTHROPIC_SINCE
    if endpoint["kind"] in ANTHROPIC_SINCE:
        return True
    provider = provider_of(endpoint)
    return bool(provider and providers_module().PROVIDERS[provider]["anthropic"])


# What the relay does when an agent's API is not the server's: Claude Code speaks Anthropic's Messages API, Codex
# OpenAI's Responses API; a server with Chat Completions only gets their requests translated by the connection
# proxy (runtime.llm_xlate_request) and its answers translated back (runtime.llm_xlate_answer). auto: translate where the
# server has no such API of its own, the native API where it has; always: translate even where the server has the
# API (a server whose own Messages or Responses API works badly); never: the agent speaks to the server's own API
# only (Claude Code and Codex then meet the server's own refusal where it lacks their API: the start says so and goes on).
TRANSLATE = ("auto", "always", "never")
# Servers with the Responses API (POST /v1/responses), which Codex needs: Ollama, LM Studio, llama.cpp and vLLM have
# it (stateless), OpenRouter offers it as a beta, OpenAI itself. Any other OpenAI-compatible server is taken to have
# Chat Completions only.
RESPONSES_HOSTS = ("api.openai.com",)


def openai_host(endpoint):
    """Whether ENDPOINT is OpenAI's own API (https://api.openai.com): the Responses API is there, and its Chat Completions
    takes max_completion_tokens (its o-series and gpt-5 refuse max_tokens)."""
    parsed = endpoint.get("parsed") or {}
    return endpoint.get("kind") == "openai-compatible" and parsed.get("scheme") == "https" and \
        parsed.get("host") in RESPONSES_HOSTS


def native_responses(endpoint):
    """Whether the endpoint offers the OpenAI Responses API itself: the four kinds of local servers, a cloud provider
    that has it (OpenRouter), OpenAI."""
    if "responses" in (endpoint.get("native") or ()):
        return True
    if "responses" in (endpoint.get("native_not") or ()):
        return False  # a check found none: a server older than the one that introduced it
    if endpoint["kind"] != "openai-compatible":
        return True
    provider = provider_of(endpoint)
    if provider:
        return bool(providers_module().PROVIDERS[provider].get("responses"))
    return endpoint["parsed"]["host"] in RESPONSES_HOSTS


def remember_native(name, found):
    """What `llm check` found at NAME: FOUND {"messages": bool, "responses": bool} (the APIs it probed: the server answered
    them, or said it has none) kept in the record's "native" (has it) and "native_not" (has none: a server older than
    the version that introduced the API, a gateway without it), so that "auto" uses the server's own API where it has it
    and translates where it has not - for every kind of server. Under the store's lock, and only while NAME is
    still there."""
    with settings_lock(store_path()):
        store = load_store()
        record = store["endpoints"].get(name)
        if isinstance(record, dict):
            kept = {api for api in record.get("native") or [] if api in ("messages", "responses")}
            absent = {api for api in record.get("native_not") or [] if api in ("messages", "responses")}
            for api, has in found.items():
                (kept.add if has else kept.discard)(api)
                (absent.discard if has else absent.add)(api)
            for key, apis in (("native", kept), ("native_not", absent)):
                if apis:
                    record[key] = [api for api in ("messages", "responses") if api in apis]
                else:
                    record.pop(key, None)
            save_store(store)


def translate_policy(endpoint, override=None):
    """The translation policy of a start: OVERRIDE (--llm-translate) over the endpoint's own (llm add --translate)."""
    return override if override in TRANSLATE else endpoint.get("translate") or "auto"


def translation(endpoint, override=None):
    """{"messages": bool, "responses": bool}: for which of the agents' APIs requests to ENDPOINT are translated to
    Chat Completions (proxy.json's "translate"; see TRANSLATE)."""
    policy = translate_policy(endpoint, override)
    native = {"messages": anthropic_api(endpoint), "responses": native_responses(endpoint)}
    return {api: policy == "always" or (policy == "auto" and not has) for api, has in native.items()}


def translation_text(endpoint, agent, override=None):
    """What a start or llm check says of the API translation for AGENT at ENDPOINT, or None (an agent that speaks
    Chat Completions; an API the server has itself)."""
    api = {"claude": "messages", "codex": "responses"}.get(agent)
    if api is None or not translation(endpoint, override)[api]:
        return None
    own = anthropic_api(endpoint) if api == "messages" else native_responses(endpoint)
    wanted = "Anthropic Messages API" if api == "messages" else "OpenAI Responses API"
    check = api in (endpoint.get("native_not") or ()) and \
        (anthropic_api if api == "messages" else native_responses)(dict(endpoint, native_not=[]))  # (its kind has it)
    why = f"{endpoint['name']} has no {wanted} of its own" + (" (a check found none)" if check else "") if not own else \
        f"translation is on for {endpoint['name']} (translate {translate_policy(endpoint, override)})"
    return (f"{why}: the connection proxy translates between it and Chat Completions (/v1/chat/completions), both "
            "ways, streaming and tool calls included")


def article(label):
    """LABEL with "a" or "an" before it."""
    return ("an " if label[:1].lower() in "aeiou" else "a ") + label


def api_gap(endpoint, agent, override=None):
    """Why AGENT's own API is not at ENDPOINT and nothing translates it, or None: Claude Code speaks only the Anthropic
    Messages API, Codex only the OpenAI Responses API; a server without the API is no problem as long as the relay
    translates (the default: TRANSLATE), with translation off (--translate never, --llm-translate never) it is one.
    The text says what works instead. A start says it in a line and runs (validate); OVERRIDE: --llm-translate."""
    if agent not in ("claude", "codex") or translate_policy(endpoint, override) != "never":
        return None
    label = KINDS[endpoint["kind"]]["label"]
    if agent == "claude":
        if anthropic_api(endpoint):
            return None
        return (f"Claude Code speaks only the Anthropic Messages API (/v1/messages); the LLM endpoint "
                f"{endpoint['name']} is {article(label)} without it, and its API translation is "
                f"off (--translate never). Let the connection proxy translate to Chat Completions (--llm-translate "
                f"auto, or llm set {endpoint['name']} --translate auto), use OpenCode or another agent that speaks "
                f"Chat Completions with it, run Ollama "
                f"(0.14.0 or later), LM Studio (0.4.1), llama.cpp (b7187) or vLLM (0.11.1), or add a server that "
                f"offers /v1/messages (a LiteLLM gateway, for one) with --anthropic")
    if native_responses(endpoint):
        return None
    return (f"Codex speaks only the OpenAI Responses API (/v1/responses); the LLM endpoint {endpoint['name']} is "
            f"{article(label)} without it, and its API translation is off (--translate never). Let the connection "
            f"proxy translate to Chat Completions (--llm-translate auto, or llm set {endpoint['name']} --translate "
            f"auto), use OpenCode or another agent that speaks Chat Completions with it, or run Ollama (0.13.3 or "
            f"later), LM Studio (0.3.29), llama.cpp (b7793) or vLLM (0.10.0)")


def agent_problem(endpoint, agent, override=None):
    """Why AGENT cannot use ENDPOINT, or None: what a front end (the wizard, the helpers of a run) leaves out of its
    offers. Claude Code needs the Anthropic Messages API: a server without it is no problem while the relay
    translates (the default), with translation off it is one. A start itself never refuses for it (api_gap says it)."""
    return api_gap(endpoint, agent, override) if agent == "claude" else None


# --- a start with --llm NAME[:MODEL] ------------------------------------------------------------------------
#
# The launcher calls these few functions (see agent_sandbox.py); everything about endpoints stays here.

# What the agent sees instead of the key: the proxy swaps it for the real one on the wire (runtime.llm_head).
PLACEHOLDER = "sandbox-ai-llm-key-placeholder"
KEY_VARIABLE = "SANDBOX_AI_LLM_KEY"
OPENCODE_CONFIG = ".config/opencode/sandbox-ai-llm.json"
# The loop guard's instructions layer: a file of OpenCode's "instructions" (OpenCode concatenates the instructions of
# all its configuration files, so the user's own AGENTS.md and instructions stay as they are).
LOOP_INSTRUCTIONS = ".config/opencode/sandbox-ai-loop-guard.md"
LOOP_TEXT = """# Working without loops (sandbox-ai, local model)

## Before and after each step
- Before a non-trivial task, state how you will know it is done (a test passing, an output, a diff).
- Prefer one small verified change over broad repeated exploration.
- After each tool call, compare what it showed with that goal.

## Tool calls
- Do not repeat a tool call with the same arguments after the same result unless something changed in between.
- If the same command fails twice with the same error, stop retrying it: find the cause first.
- Every search or read answers a specific question that is not answered yet; do not re-scan the repository.
- Waiting for something (CI, a server) is fine: say so, wait with a sleep, and stop after a few tries.

## When you are stuck
- After 3 calls in a row that brought nothing new, stop using tools.
- Then summarise the confirmed facts, what you tried, the current blocker and one different next step.
- "All required tests pass" ends the task: do not go on searching.
- A note marked [sandbox-ai loop guard] in a tool result or an answer comes from the sandbox: follow it.

## Quality
- Check exit status, the relevant tests and the diff; claim nothing you have not seen work.
- Never repeat commands with side effects (git commit, push, install, delete, migrate, deploy).
- Do not widen the task silently.
"""
# The loop guard's progress_notes layer (LOOP_DEFAULTS): the local-model research's round 5 had Ornith-1.5-35B in
# Claude Code finish its forced-compaction task only with this line (runs/c11_compact-notes__claude__orn35__m1).
PROGRESS_TEXT = """
## Long tasks
- Keep PROGRESS.md in the working folder: after every finished step write what is done and what is next.
- After an interruption or a compaction of the conversation, read PROGRESS.md first and go on from there."""


def loop_text(loop):
    """The loop guard's instructions for LOOP (loop_config): LOOP_TEXT, with the progress_notes line when it is on."""
    return LOOP_TEXT + PROGRESS_TEXT if (loop or {}).get("progress_notes") else LOOP_TEXT


def parse_models(value):
    """(name, [models]) of --llm NAME[:MODEL[,MODEL...]]; a model may contain ':' itself (qwen2.5-coder:7b), never
    ','. The first model is the agent's; OpenCode offers exactly the ones named (its model allow-list)."""
    name, sep, models = (value or "").partition(":")
    listed = models.split(",") if sep else []
    if not NAME.fullmatch(name) or (sep and not all(MODEL_NAME.fullmatch(model) for model in listed)) \
            or len(listed) > 50:
        raise ValueError(f"--llm expects NAME[:MODEL[,MODEL...]], an endpoint of sandbox-ai llm list and model "
                         f"names: {printable(value)!r}")
    return name, list(dict.fromkeys(listed))


def parse_choice(value):
    """(name, model or None) of --llm NAME[:MODEL[,MODEL...]]: the first model, the one the agent starts with."""
    name, models = parse_models(value)
    return name, models[0] if models else None


def selected_models(a):
    """The models --llm names ([] when it names none: the endpoint's model then, and the ones it listed)."""
    return parse_models(a.llm)[1]


def provider_id(endpoint):
    """The provider's id in the agents' configurations: never one of their built-in providers (OpenCode 2 has
    ollama, lmstudio and vllm, Codex has ollama and lmstudio)."""
    return "llm-" + endpoint["name"]


def via_endpoint(found, port):
    """The endpoint FOUND as --llm-via PORT has it: its server is at 127.0.0.1:PORT of this host, the end of a tunnel
    the machine that started this one made (llm tunnel) - so it is a server on this host's loopback, reached with
    --allow-host-port like any, the firewall and the proxy seeing it. Plain http only (a certificate names the
    server's address, not 127.0.0.1), and none that needs its VPN profile."""
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError(f"--llm-via expects a TCP port 1-65535: {printable(port)!r}")
    if found["parsed"]["scheme"] != "http":
        raise ValueError(f"--llm-via: {found['name']} is reached with https; a tunnel ends at 127.0.0.1, which its "
                         "certificate does not name")
    if found.get("vpn"):
        raise ValueError(f"--llm-via: {found['name']} needs the VPN profile {found['vpn']}, which a tunnel does not "
                         "bring up")
    url = f"http://127.0.0.1:{port}{found['parsed']['prefix']}"
    LOG.log("INFO", "llm", f"--llm {found['name']}: its server is reached through a tunnel at 127.0.0.1:{port} of this "
                           f"host (--llm-via; its own address {found['url']} is not used)")
    return dict(found, url=url, parsed=parse_url(url), via=port)


def selection(a, path=None):
    """(endpoint, model) of --llm, read once per parsed argument set; ValueError says why there is none."""
    cached = getattr(a, "_llm", None)
    if cached is not None and cached[0] == a.llm:
        return cached[1]
    name, model = parse_choice(a.llm)
    found = endpoint(name, path)
    if getattr(a, "llm_via", None) is not None:
        found = via_endpoint(found, a.llm_via)
    case = getattr(a, "use_case", None)
    report = None
    if case:  # --use-case: picks the model when --llm names none (yours wins), its settings go over the profile
        model, report = use_case_start(a, found, model)
    model = model or found["model"] or (found["models"][0] if len(found["models"]) == 1 else None)
    if report is not None and not report["picked"] and not report["named"] and model:
        # The server's default is not a choice for the use case: one it marks unsafe is never started on its own.
        marked = usecases_module().unsafe_for(usecases_module().use_case(usecase_table(), report["id"]), model)
        if marked is not None:
            raise ValueError(f"--llm {name}: the use case {report['id']} marks {model} unsafe ({marked['why']}; "
                             f"{marked['evidence']}): choose another model, or name it yourself to use it anyway: "
                             f"--llm {name}:{model}")
        report["note"] = "; ".join(filter(None, [report["note"], f"the server's default model {model} is used"]))
    if not model:
        listed = f"; listed: {', '.join(found['models'][:10])}" if found["models"] else \
            f"; see: sandbox-ai llm models {name}"
        raise missing_error(
            f"--llm {name}: name a model as --llm {name}:MODEL (or add the endpoint with --model)" + listed,
            "llm", name, f"the LLM server {name} has no model chosen" + (" (it lists several)" if found["models"] else
                                                                       " (it lists none)"),
            "see what it offers, then name one",
            [["sandbox-ai", "llm", "models", name]], ident=f"llm:{name}:model",
            manual=f"which model it works with is yours to choose: start with --llm {name}:MODEL (a preset: "
                   f"--preset-value llm={name}:MODEL), or keep one: sandbox-ai llm add {name} --kind "
                   f"{found.get('kind', 'KIND')} --url {found.get('url', 'URL')} --model MODEL --replace")
    if getattr(a, "agent", None) and not getattr(a, "no_llm_profile", False):
        # The model profile of this agent and model applies to this start (model_profile): the mark, on a copy; with
        # --use-case the use case's settings for the pair too.
        found = {**found, "llm_profile": {"agent": a.agent, "model": model, **({"use_case": report["id"]}
                                                                               if report else {})}}
    if report is not None:
        report["model"] = model
        a._llm_use_case = report
    a._llm = (a.llm, (found, model))
    return found, model


# --- model and harness per use case (model_usecases.py, model_usecases.json) ---------------------------------------
#
# Per use case the local-model research's ranked choices: model pattern, harness, settings over the model's profile,
# why, known failures, evidence (model_usecases.json; round 5 fills it in). `llm recommend` picks from the models the
# servers have now - what is loaded, what fits their memory (llm set --memory; a server on this host's loopback: this
# host's) - the best measured choice per use case, else the nearest. A start with --use-case NAME lets it pick the model
# of --llm's server for the start's agent (a model --llm names wins) and puts the use case's settings for that model
# in that agent over the model's profile (pair_profile): the profile < the use case < the endpoint's values (llm set)
# < --llm-param < explicit options; --no-llm-profile drops both, the choice stays.
_usecases_module = None


def usecases_module():
    """model_usecases.py, loaded once."""
    global _usecases_module
    with LOADING:
        if _usecases_module is None:
            spec = importlib.util.spec_from_file_location("sandbox_model_usecases_llm", HERE / "model_usecases.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            _usecases_module = module
    return _usecases_module


def usecase_table():
    """The use cases (model_usecases.json), checked with this module's rules; ValueError when they cannot be used."""
    try:
        return usecases_module().load(None, profile_param, loop_setting)
    except OSError as exc:
        raise ValueError(f"the model use cases (model_usecases.json beside sandbox-ai) cannot be read: "
                         f"{printable(exc)}") from None


def host_memory():
    """This host's memory in bytes (what a server on its loopback has), or None."""
    try:
        pages, size = os.sysconf("SC_PHYS_PAGES"), os.sysconf("SC_PAGE_SIZE")
        if pages > 0 and size > 0:
            return pages * size
    except (ValueError, OSError, AttributeError):
        pass
    if sys.platform == "darwin":
        import subprocess
        try:
            return int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True,
                                      timeout=5).stdout.strip())
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return None


def memory_of(endpoint):
    """(bytes, where from) of ENDPOINT's memory: yours (llm set --memory GB: "llm set"), else this host's for a server
    on its loopback ("this host"), else (None, None): not known (the fit check says how to tell it)."""
    value = memory_value(endpoint.get("memory_gb")) if endpoint.get("memory_gb") is not None else None
    if value:
        return int(value * 1e9), "llm set"
    if (endpoint.get("parsed") or {}).get("loopback"):
        found = host_memory()
        if found:
            return found, "this host"
    return None, None


def usecase_server(endpoint, models, answered=True, error=None):
    """ENDPOINT with MODELS (`llm models`' entries, or names) as model_usecases.recommend takes a server."""
    return {"name": endpoint["name"], "memory_bytes": memory_of(endpoint)[0], "answered": answered, "error": error,
            "models": [m for m in models if not isinstance(m, dict) or chat_model(m)]}


def server_listing(endpoint, get=None, timeout=STATUS_TIMEOUT):
    """(models, answered, error) of ENDPOINT now - asked through its VPN as `llm models` asks, and remembered -, or
    its remembered names when it does not answer (answered False, why)."""
    try:
        with through_vpn(endpoint) as tunnel:
            client = VPNClient(endpoint, tunnel, get, timeout=timeout) if tunnel else \
                Client(endpoint, get, timeout=timeout)
            return endpoint_models(endpoint, get, client=client), True, None
    except Exception as exc:  # noqa: BLE001 - not answered, whatever the reason: the remembered names
        LOG.info("llm", f"the models of {endpoint.get('name')} were not listed: the remembered ones count", exc)
        return list(endpoint.get("models") or []), False, printable(str(exc) or type(exc).__name__)[:300]


def use_case_models(a, found):
    """The models of --llm's server for --use-case: what it lists now (sizes, what is loaded, what reads images; kept
    for the start as server_models keeps them), else the remembered names (a dry run asks nothing, nor a start whose
    server is behind a VPN or with SANDBOX_AI_LLM_NO_CONTEXT_FETCH=1)."""
    if found.get("vpn") or getattr(a, "vpn", None) or getattr(a, "dry_run", False) or \
            os.environ.get("SANDBOX_AI_LLM_NO_CONTEXT_FETCH") == "1":
        return list(found.get("models") or []), "remembered"
    try:
        models = endpoint_models(found, client=Client(found, timeout=CONTEXT_TIMEOUT))
    except Exception as exc:  # noqa: BLE001 - the remembered names then
        LOG.info("llm", f"the models of {found.get('name')} were not listed for --use-case: the remembered ones", exc)
        return list(found.get("models") or []), "remembered"
    contexts = {**{name: value for name, value in (found.get("contexts") or {}).items() if context_value(value)},
                **{m["name"]: m["context"] for m in models if context_value(m.get("context"))}}
    try:  # what server_models would ask again: the same listing
        a._llm_server_outputs = (found["name"], listed_output_limits(models))
        a._llm_server_models = (found["name"], (offer_names(found, models)[:OFFER_LIMIT], contexts,
                                                "server"))
    except AttributeError:
        pass
    return models, "server"


def use_case_start(a, found, named):
    """(model, report) of --use-case at a start with --llm's server FOUND: NAMED (the model --llm names) stays,
    with the use case's settings where it has them for that model in the start's agent; else the use case picks
    (model_usecases.recommend for the agent: its own harness first, what fits). REPORT {id, label, status, picked,
    named, choice, settings, note, listing, unknown}; ValueError for a use case the table does not have."""
    module = usecases_module()
    table = usecase_table()
    entry = module.use_case(table, a.use_case)
    agent = getattr(a, "agent", None)
    report = {"id": entry["id"], "label": entry["label"], "status": module.status(entry), "picked": False,
              "named": bool(named), "choice": None, "settings": {}, "note": "", "listing": None,
              "unknown": list(entry.get("unknown") or []), "unsafe": None, "unsafe_pairs": []}
    if named:
        marked = module.unsafe_for(entry, named)
        if marked is not None:  # yours: it starts (you decide), said with why
            report["unsafe"] = marked["why"]
        found_rec = module.settings_for(table, entry["id"], named, agent) if agent else None
        if found_rec is not None:
            report["settings"] = module._settings(found_rec)
            report["note"] = f"{named} as you named it; the use case's settings for it in " \
                             f"{module.harness_name(agent)} apply (rank {found_rec['rank']})"
        else:
            report["note"] = f"{named} as you named it; the use case's settings were not measured for this model in " \
                             f"{module.harness_name(agent)}: the model's profile applies"
        return named, report
    models, report["listing"] = use_case_models(a, found)
    result = module.recommend(table, [usecase_server(found, models)], entry["id"], agent, profile_table())
    choice = result["choice"]
    report["unsafe_pairs"] = [{"model": pair["model"], "why": pair["unsafe"]} for pair in result.get("pairs") or []
                              if pair.get("unsafe")]
    if choice is None:
        report["note"] = f"nothing of the use case's table is on {found['name']}, and no model there to go by"
        if report["unsafe_pairs"]:
            report["note"] += " but those it marks unsafe (" + ", ".join(
                pair["model"] for pair in report["unsafe_pairs"]) + ")"
        return None, report
    report.update(picked=True, choice=choice)
    if choice["source"] == "table" and choice["measured_in"] == agent:
        report["settings"] = dict(choice["settings"])
    report["note"] = choice["note"]
    if report["listing"] == "remembered":
        report["note"] = "; ".join(filter(None, [report["note"], "chosen from the remembered models (the server was "
                                                 "not asked: what is loaded and what fits not known)"]))
    return choice["model"], report


def pinned_argv(a, argv):
    """ARGV of a start whose --use-case picked the model of --llm NAME, with that model named (--llm NAME:MODEL): a
    session keeps the options it was started with, and its later runs (the supervisor's, a restart, a resume) then
    work with the same model, whatever the server has loaded or lists by then. ARGV as it is otherwise."""
    report = getattr(a, "_llm_use_case", None)
    if not report or not report.get("picked") or not report.get("model"):
        return list(argv)
    name, model = parse_choice(a.llm)
    if model:
        return list(argv)
    pinned, found, index = [], False, 0
    words = list(argv)
    while index < len(words):
        word = words[index]
        if word == "--":
            pinned += words[index:]
            break
        if word in ("--llm", "-lm") and index + 1 < len(words) and words[index + 1] == name:
            pinned += [word, f"{name}:{report['model']}"]
            index += 2
            found = True
            continue
        if word in (f"--llm={name}", f"-lm={name}"):
            pinned.append(f"{word}:{report['model']}")
            found = True
        else:
            pinned.append(word)
        index += 1
    return pinned if found else list(argv)


def use_case_lines(report, name):
    """The start's lines of --use-case's REPORT (use_case_start) for the endpoint NAME: what it chose and why, its
    note, and that there is no data yet for the use case where there is none."""
    if not report:
        return []
    head = f"agent-sandbox: --llm {name}: use case {report['id']} ({report['label']}, {report['status']})"
    choice = report["choice"]
    lines = []
    if choice is not None:
        lines.append(f"{head}: {usecases_module().choice_line(choice)}: {choice['why']}")
    else:
        lines.append(f"{head}: {report.get('model') or 'no model'}")
    if report.get("unsafe"):
        lines.append(f"agent-sandbox: warning: --llm {name}: use case {report['id']}: {report.get('model')} is "
                     f"marked unsafe for it ({report['unsafe']}): started because you named it")
    if report["note"]:
        lines.append(f"agent-sandbox: note: --llm {name}: use case {report['id']}: {report['note']}")
    if report["status"] == "not tested":
        lines.append(f"agent-sandbox: note: --llm {name}: no data yet for use case {report['id']}"
                     + (f" ({report['unknown'][0]})" if report["unknown"] else ""))
    return [printable(line) for line in lines]


def load_hosts_module():
    spec = importlib.util.spec_from_file_location("sandbox_hosts_llm", HERE / "hosts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Self:
    """This module as llm_share.py uses it, whatever name it was loaded under (main.py's __main__, a test's)."""

    def __getattr__(self, name):
        try:
            return globals()[name]
        except KeyError:
            return __getattr__(name)


_share = None


def share_module():
    """llm_share.py (llm share, unshare, sync, receive), loaded once, with this module handed over."""
    global _share
    if _share is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_llm_share", HERE / "llm_share.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded.bind(_Self())
        _share = loaded
    return _share


_tunnel = None


def tunnel_module():
    """llm_tunnel.py (llm tunnel, llm tunnels: a shared server a host cannot reach, reached through a tunnel from this
    machine), loaded once, with this module handed over."""
    global _tunnel
    if _tunnel is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_llm_tunnel", HERE / "llm_tunnel.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded.bind(_Self())
        _tunnel = loaded
    return _tunnel


def without_option(argv, option):
    """ARGV without OPTION and its value (OPTION VALUE or OPTION=VALUE)."""
    found, index = [], 0
    while index < len(argv):
        if argv[index] == option:
            index += 2
            continue
        if not argv[index].startswith(option + "="):
            found.append(argv[index])
        index += 1
    return found


def recommend(args, argv, out=print, get=None):
    """sandbox-ai llm recommend [--use-case NAME] [--server NAME] [--agent AGENT] [--host H] [--json]: from the models
    the servers have now (llm models: what is loaded, what fits their memory) the best measured choice per use case of
    the local-model research, else the nearest, with why; --host H: on that host of sandbox-ai hosts (over SSH)."""
    if args.host and args.host != "local":
        # What was asked, as the parser took it (not argv's own words: -H HOST, -HHOST, --hos HOST and --host=HOST
        # all name the host, and a spelling left in would make that host look for HOST in its own list of hosts).
        asked = [*([args.use_case_word] if getattr(args, "use_case_word", None) else []),
                 *(["--use-case", args.use_case] if args.use_case else []),
                 *(["--server", args.server] if args.server else []),
                 *(["--agent", args.agent] if args.agent else []), *(["--json"] if args.json else [])]
        # (a sandbox-ai there too old for it: its update offered, then asked again - hosts.run_updated; r9 s5a)
        status, stdout, stderr = load_hosts_module().run_updated(args.host, ["llm", "recommend", *asked],
                                                                 again="ask it again", timeout=120)[:3]
        if stdout:
            out(stdout.rstrip("\n"))
        if stderr:
            print(stderr.rstrip("\n"), file=sys.stderr)
        return status
    module = usecases_module()
    table = usecase_table()
    word = getattr(args, "use_case_word", None)
    if word:
        if args.use_case and module.use_case(table, args.use_case)["id"] != module.use_case(table, word)["id"]:
            raise ValueError(f"two use cases: {word} and --use-case {args.use_case} (name one)")
        args.use_case = args.use_case or word
    if args.use_case:
        module.use_case(table, args.use_case)  # an unknown one is refused before any server is asked
    store = load_store()
    names = [args.server] if args.server else sorted(store["endpoints"])
    found_ones = []
    for name in names:
        try:
            found_ones.append(endpoint(name))
        except ValueError as exc:
            if args.server:
                raise
            print(printable(f"sandbox-ai llm: {name}: unusable ({exc})"), file=sys.stderr)
    # Asked at once (a server that does not answer costs its time limit; one after the other they added up) - those
    # behind a VPN one after the other, each through its own tunnel as `llm models` asks.
    import concurrent.futures
    direct = [found for found in found_ones if not found.get("vpn")]
    listings = {}
    if direct:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(direct))) as pool:
            listings.update(zip((found["name"] for found in direct),
                                pool.map(lambda found: server_listing(found, get), direct)))
    servers = []
    for found in found_ones:
        models, answered, error = listings.get(found["name"]) or server_listing(found, get)
        servers.append(usecase_server(found, models, answered, error))
    profiles = profile_table()
    if args.use_case:
        found = module.recommend(table, servers, args.use_case, args.agent, profiles)
        for line in [json.dumps(found, indent=2)] if args.json else module.lines(found):
            out(printable(line) if not args.json else line)
    else:
        every = module.recommend_all(table, servers, args.agent, profiles)
        if args.json:
            out(json.dumps({"schema": table["schema"], "use_cases": every}, indent=2))
        else:
            for line in module.table_lines(every):
                out(printable(line))
            out("Why, the evidence and the settings: sandbox-ai llm recommend --use-case NAME")
    if not servers and not args.json:
        textout().prose("no LLM servers: the table's choices only (add one with: sandbox-ai llm add NAME --kind KIND "
                        "--url URL)", out=out)
    for server in [] if args.json or args.use_case else servers:
        if not server["answered"]:
            textout().prose(printable(f"{server['name']} did not answer ({server['error']}): its remembered models "
                                      "were used"), out=out)
    return 0


# --- the server's other models in the agent (--llm-models) ----------------------------------------------------------
#
# The model of --llm NAME:MODEL is the agent's default; the server's other models can be chosen in the agent where it
# switches models (checked in each agent's pinned source, November 2026):
#   OpenCode    its provider's "models" (each with limit.context/output): /models
#   Qwen Code   0.26.4: modelProviders.openai, one entry per model (id + baseUrl): /model, /model ID
#   Hermes      0.22.5: /model lists a custom endpoint's models itself (its GET /v1/models through the proxy)
#   Goose       1.57.0: /model ID switches the model of the session at the same provider (any ID)
#   DSH         0.2.1-rc.5: a route's "models" list is what its web UI's model selection offers (Settings > Models)
#   Claude Code 2.1.322: /model ID takes any ID after a one-token request to the server; its picker shows the
#               ANTHROPIC_DEFAULT_*_MODEL slots only (all on the start's model: its background work stays there)
#   Codex       0.169: /model offers only the models of its catalog, and a catalog of other models must carry Codex's
#               whole system prompt per model (model_catalog_json: base_instructions); so a profile per model instead,
#               chosen when Codex starts (codex --profile sandbox-ai-llm-SLUG; codex resume ... continues a session)
# The relay takes requests for any model of that server (never another server), applying each model's parameters;
# --llm-models MODEL,... limits the models offered, and the relay refuses the others.
OFFER_LIMIT = 2000         # models offered at most (as many as `llm models` remembers: MODELS_KEPT)
CODEX_PROFILES = 100       # per-model Codex profiles written at most


def parse_offer(value, where="--llm-models"):
    """None (all: every model the server lists) or [models] of --llm-models all|MODEL[,MODEL...]."""
    text = "all" if value is None else str(value).strip()
    if text == "all":
        return None
    listed = text.split(",")
    if not all(MODEL_NAME.fullmatch(model) for model in listed) or len(listed) > OFFER_LIMIT:
        raise ValueError(f"{where} expects all or MODEL[,MODEL...] (model names as sandbox-ai llm models NAME shows "
                         f"them): {printable(value)!r}")
    return list(dict.fromkeys(listed))


def chat_model(model):
    """Whether a listed model can chat (an embedding model cannot: never offered to an agent)."""
    name = model.get("name", "").lower()
    families = [str(family).lower() for family in model.get("families") or []]
    capabilities = model.get("capabilities") or []
    return not ("embed" in name or "embedding" in capabilities or model.get("chat") is False
                or ("image" in capabilities and "text" not in capabilities)  # (an image generator: no text out)
                or (families and all("bert" in family for family in families)))


def offer_names(found, models):
    """The names of the chat MODELS (llm models' entries) of the server FOUND, in the order they are offered: a cloud
    provider's listing says each model's abilities completely (OpenRouter's supported_parameters, Mistral's
    capabilities), so the models with tool calling - what the coding agents work through - come first and the others
    after them (the cut at CODEX_PROFILES and the agents' pickers then keep the ones that can work); any other server's
    order stays."""
    names = [m for m in models if chat_model(m)]
    if provider_of(found) in ("openrouter", "mistral"):
        names = [m for m in names if "tools" in (m.get("capabilities") or [])] + \
                [m for m in names if "tools" not in (m.get("capabilities") or [])]
    return [m["name"] for m in names]


def server_models(a, found):
    """([models], {model: context window}, source) of the server FOUND for this start, read once: what it lists now
    (asked at the start, CONTEXT_TIMEOUT; remembered for later starts as `llm models` does), else what was
    remembered ("remembered"). Not asked from this host for a server behind a VPN (or with
    SANDBOX_AI_LLM_NO_CONTEXT_FETCH=1), nor by a dry run (no DNS, no key read, no request: the app's previews run
    one for every change; what `llm add` and `llm models` remembered is offered then). Embedding models are left
    out. Never raises."""
    cached = getattr(a, "_llm_server_models", None)
    if cached is not None and cached[0] == found["name"]:
        return cached[1]
    names, source = list(found.get("models") or []), "remembered"
    contexts = {name: value for name, value in (found.get("contexts") or {}).items() if context_value(value)}
    if not (found.get("vpn") or getattr(a, "vpn", None) or getattr(a, "dry_run", False)
            or os.environ.get("SANDBOX_AI_LLM_NO_CONTEXT_FETCH") == "1"):
        try:
            models = endpoint_models(found, client=Client(found, timeout=CONTEXT_TIMEOUT))
            names = offer_names(found, models)
            contexts.update({m["name"]: m["context"] for m in models if context_value(m.get("context"))})
            source = "server"
            try:
                a._llm_server_vision = (found["name"], set(reads_images(models)))
                a._llm_server_caps = (found["name"], {m["name"]: list(m.get("capabilities") or []) for m in models})
                a._llm_server_outputs = (found["name"], listed_output_limits(models))
            except AttributeError:
                pass
        except Exception as exc:  # noqa: BLE001 - the remembered list then
            LOG.info("llm", f"the models of {found.get('name')} were not listed at the start: the remembered ones "
                            "are offered", exc)
            try:  # (what the start says, with what makes it answer: unreachable_fix)
                a._llm_unreachable = (found["name"], printable(str(exc))[:300] or type(exc).__name__)
            except AttributeError:
                pass
    result = (names[:OFFER_LIMIT], contexts, source)
    try:
        a._llm_server_models = (found["name"], result)
    except AttributeError:
        pass
    return result


def listed_output_limits(models):
    """{model: tokens} of the most one answer may have, for the MODELS (llm models' entries) whose listing says it
    (OpenRouter's top_provider.max_completion_tokens)."""
    return {m["name"]: m["max_output"] for m in models if isinstance(m.get("max_output"), int) and m["max_output"] > 0}


def listed_outputs(a, found):
    """{model: tokens} of the answer limits the server's listing said at this start (server_models asked it once);
    {} where it said none or was not asked (a dry run, a VPN, the remembered models)."""
    server_models(a, found)
    held = getattr(a, "_llm_server_outputs", None)
    return dict(held[1]) if held and held[0] == found["name"] else {}


def unreachable_fix(a):
    """The fix (fixes.py) for the --llm server of the start A when it did not answer at this start (server_models
    asked it): not needed - the start goes on, the agent's requests fail until it answers - and yours to do: the
    server is yours to start (sandbox-ai starts none), then `sandbox-ai llm check NAME` says whether it answers and
    what it has loaded. None when it answered, was not asked (a dry run, behind a VPN), or there is no --llm."""
    if not getattr(a, "llm", None):
        return None
    try:
        found, _model = selection(a)
    except ValueError:
        return None
    server_models(a, found)
    said = getattr(a, "_llm_unreachable", None)
    if not said or said[0] != found["name"]:
        return None
    spec = importlib.util.spec_from_file_location("sandbox_ai_fixes_for_llm", HERE / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    return fixes.fix("llm", found["name"], f"the LLM server {found['name']} ({printable(found['url'])}) did not "
                                           f"answer ({said[1]})", "start it, then check it",
                     [["sandbox-ai", "llm", "check", found["name"]]], needed=False,
                     manual="the server is yours to start (LM Studio, Ollama, llama.cpp ...): sandbox-ai starts none; "
                            "the agent's requests fail until it answers")


def vision_models(a, found):
    """{model} of the server FOUND that read images: what its listing said at this start (server_models), else what
    was remembered with its models."""
    server_models(a, found)
    seen = getattr(a, "_llm_server_vision", None)
    if seen is not None and seen[0] == found["name"]:
        return set(seen[1])
    return set(found.get("vision") or [])


def offered_models(a):
    """([models], limited) the agent offers for --llm, the start's model first. --llm-models MODEL,...: those
    (limited: the relay refuses requests for any other); --llm NAME:MODEL,MODEL...: those, as before (limited too);
    else (--llm-models all, the default) every model the server lists (server_models)."""
    found, model = selection(a)
    offer = parse_offer(getattr(a, "llm_models", None))
    named = selected_models(a)
    if offer is not None:
        return list(dict.fromkeys([model, *offer]))[:OFFER_LIMIT], True
    if len(named) > 1:
        return named, True
    return list(dict.fromkeys([model, *server_models(a, found)[0]]))[:OFFER_LIMIT], False


# --- Claude Code's tools for a local model (--llm-tools) ---------------------------------------------------------
#
# Claude Code 2.1.325 sends 21 tools with every request, 58,660 characters of JSON (~10k tokens; the local-model
# research's round 2). In every Claude Code run of rounds 1-3 the local models called Bash (1,977 times), Read (558),
# Edit (195), Write (27), the MCP servers' tools and Claude Code's MCP resource tools - never Agent, Cron*,
# EnterWorktree/ExitWorktree, ListAgents, Monitor, NotebookEdit, ReportFindings, ScheduleWakeup, SendMessage, Skill,
# TaskStop, WebFetch, WebSearch or Workflow; and Workflow's schema (a property without a type) makes Seed-OSS-36B's
# chat template refuse every request (round 3). So the connection proxy leaves out of Claude Code's requests to the
# --llm server (runtime.llm_hide_tools) every tool but these and the MCP servers' (mcp__SERVER__TOOL): "core", the
# default. --llm-tools all keeps every tool; core,TOOL,... adds some; TOOL,TOOL,... names the built-in ones to keep
# exactly (the MCP tools stay always). A model profile may say the same ("tools"); the start's option wins. A call of
# a tool that was left out reaches Claude Code under a name it does not know, so that it answers with an error, which
# the proxy then gives sandbox-ai's own words (runtime.llm_hidden_results).
CLAUDE_CORE_TOOLS = ("Bash", "Read", "Edit", "Write", "Glob", "Grep", "TodoWrite", "ListMcpResourcesTool",
                     "ReadMcpResourceTool", "ReadMcpResourceDirTool")
TOOL_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")
TOOLS_MAX = 64


def parse_tools(value, where="--llm-tools"):
    """None (all: every tool as Claude Code sends it), "core" (the default: VALUE None) or [names] ("core" among them
    adds the core tools) of --llm-tools all|core|TOOL[,TOOL...] or a profile's "tools" (that text, or a list)."""
    if value is None:
        return "core"
    listed = [str(item).strip() for item in value] if isinstance(value, list) else str(value).split(",")
    listed = [item.strip() for item in listed]
    if listed == ["all"]:
        return None
    if listed == ["core"]:
        return "core"
    if not listed or len(listed) > TOOLS_MAX or "all" in listed or \
            not all(item == "core" or TOOL_NAME.fullmatch(item) for item in listed):
        raise ValueError(f"{where} expects all, core or TOOL[,TOOL...] (Claude Code's tool names, such as "
                         f"core,WebFetch or Bash,Read,Edit; at most {TOOLS_MAX}): {printable(value)!r}")
    return list(dict.fromkeys(listed))


def kept_tools(tools):
    """The names of Claude Code's own tools the proxy keeps for TOOLS (parse_tools'), None for all of them."""
    if tools is None:
        return None
    if tools == "core":
        return list(CLAUDE_CORE_TOOLS)
    found = []
    for name in tools:
        found += list(CLAUDE_CORE_TOOLS) if name == "core" else [name]
    return list(dict.fromkeys(found))


def start_tools(a):
    """(parse_tools' value, where it comes from) for this start: --llm-tools ("--llm-tools"), else the model
    profile's "tools" of the model in Claude Code ("profile"; not with --no-llm-profile), else core ("default")."""
    given = getattr(a, "llm_tools", None)
    if given is not None:
        return parse_tools(given), "--llm-tools"
    found, model = selection(a)
    marked = found.get("llm_profile")
    profile = pair_profile(model, "claude", marked.get("use_case"), profile_table()) if marked else None
    if profile is not None and profile.get("tools") is not None:
        return parse_tools(profile["tools"], f"the model profile {profile['id']}: tools"), "profile"
    return "core", "default"


def runs_claude(a):
    """Whether Claude Code runs in this start: its agent or one --with."""
    return "claude" in [getattr(a, "agent", None), *(getattr(a, "companions", None) or [])]


def tools_text(tools):
    """parse_tools' value in words: all, core, core,WebFetch."""
    return "all" if tools is None else tools if isinstance(tools, str) else ",".join(tools)


def model_limits(a, found, names):
    """({model: context window}, {model: max_tokens}) of the offered NAMES that are known: each model's num_ctx (the
    start's --llm-param first), else what the server lists for it (or was remembered); max_tokens the ceiling of
    one answer. The start's model is told what agent_context says (the window it is loaded with first)."""
    override = start_params(a, found)[0]
    reported = server_models(a, found)[1]
    listed = listed_outputs(a, found)  # (a cloud provider's listing: the most one answer of the model may have)
    contexts, outputs = {}, {}
    for name in names:
        values = effective_params(found, name, override)[0]
        plain = listed_name(found, name)
        contexts[name] = context_value(told_context(found, name, override, context_value(reported.get(plain)))[0])
        if values.get("max_tokens") or listed.get(plain):
            outputs[name] = min(value for value in (values.get("max_tokens"), listed.get(plain)) if value)
    return served_limits(a, found, selection(a)[1], contexts), outputs


def profile_slug(model, taken=()):
    """A Codex profile name's part for MODEL (Codex takes letters, digits, - and _ only), not among TAKEN."""
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", model).strip("-")[:60] or "model"
    found, n = slug, 2
    while found in taken:
        found, n = f"{slug}-{n}", n + 1
    return found


SWITCHING = {
    "opencode": "in OpenCode with /models ({model} stays the default)",
    "opencode2": "in OpenCode 2 with /models ({model} stays the default)",
    "qwen": "in Qwen Code with /model",
    "hermes": "in Hermes with /model (it lists the server's models itself)",
    "goose": "in Goose with /model MODEL-ID (its context limit stays the one of {model})",
    "dsh": "in DSH's web UI (Settings > Models)",
    "claude": "in Claude Code with /model MODEL-ID (its picker shows {model} only; Claude Code checks a typed ID with "
              "a one-token request; its context window and background work stay with {model})",
    "codex": "in Codex only when it starts: Codex's /model offers its own catalog only (a catalog of other models "
             "must carry Codex's whole system prompt per model), so each model has a profile: in the sandbox "
             "codex --profile {profile} (codex resume --profile {profile} --last goes on with the conversation)",
}


# The agents that are given only the start's model (their configuration names that one: pi_llm, omp_llm, letta_model,
# nanobot_config, openhands_llm), whatever --llm-models says: SWITCHING has no way for them yet.
ONE_MODEL = tuple(agent for agent in AGENTS if agent not in SWITCHING)


def switch_note(a):
    """The start's note on the server's other models: how many the agent offers and how it switches to them, that a
    model the server has not loaded waits for its loading, and what keeps which model loaded. None with one model.
    An agent whose switching is not mapped yet (ONE_MODEL: the agents of 0.1.97 but OpenCode 2) is given the start's
    model only: said when --llm-models names others."""
    if a.agent not in SWITCHING:
        offer = parse_offer(getattr(a, "llm_models", None))
        found, model = selection(a)
        if offer is not None and any(name != model for name in offer):
            title = {"pi": "Pi", "omp": "oh-my-pi", "vibe": "Mistral Vibe", "zcode": "ZCode", "letta": "Letta Code",
                     "nanobot": "nanobot", "openhands": "OpenHands"}.get(
                a.agent, a.agent)
            return (f"--llm-models: {title} is given only the start's model {model} (sandbox-ai sets no other model "
                    f"of {found['name']} in it yet); another one: --llm {found['name']}:MODEL")
        return None
    found, model = selection(a)
    names, limited = offered_models(a)
    if len(names) < 2:
        return None
    other = next(name for name in names if name != model)
    profile = f"{CODEX_PROFILE}-{profile_slug(other)}"
    how = SWITCHING.get(a.agent, "").format(model=model, profile=profile)
    which = "named with --llm-models" if limited and parse_offer(getattr(a, "llm_models", None)) is not None else \
        "named with --llm" if limited else \
        ("the server lists" if server_models(a, found)[2] == "server" else "remembered for it (sandbox-ai llm models "
                                                                          f"{found['name']})")
    text = f"--llm {found['name']}: {model} and {len(names) - 1} other model{'s' if len(names) > 2 else ''} " \
           f"({which}{'' if limited else '; --llm-models MODEL,... limits them'}) can be chosen {how}"
    if limited:
        text += "; the proxy refuses requests for any other model of the server"
    if found["kind"] in ("lmstudio", "ollama", "llamacpp"):
        text += ". A model the server has not loaded is loaded by the first request to it, which waits until it is " \
                "(LM Studio: JIT loading; Ollama: on request; llama.cpp: in router mode)"
        if found["kind"] == "lmstudio" and found.get("evict") != "allow":
            text += f"; evict never keeps {model} loaded for this start, the others are loaded JIT (LM Studio's " \
                    "Auto-Evict may unload another JIT-loaded model for them)"
        elif found["kind"] == "ollama":
            text += "; Ollama keeps them by OLLAMA_MAX_LOADED_MODELS and OLLAMA_KEEP_ALIVE"
    return text


def agent_url(endpoint, api="openai"):
    """The endpoint as the agent in the sandbox reaches it: the host's loopback at 127.0.0.1 (the address the
    proxy's redirect and pasta's forward cover), with /v1 for OpenAI's API (an endpoint added with --no-v1: the URL as
    it is, its base has no /v1), the root for Anthropic's."""
    parsed = endpoint["parsed"]
    host = "127.0.0.1" if parsed["loopback"] and parsed["scheme"] == "http" else parsed["hostform"]
    default = 443 if parsed["scheme"] == "https" else 80
    root = f"{parsed['scheme']}://{host}" + ("" if parsed["port"] == default else f":{parsed['port']}") \
        + parsed["prefix"]
    return root + "/v1" if api == "openai" and not endpoint.get("no_v1") else root


def network_options(a, loopback_reachable):
    """What --llm opens, as the launcher's own options: an address as --allow-tcp ADDRESS:PORT, the host's
    loopback as --allow-host-port PORT, a name on 443 as --allow-host NAME. A name on another port is pinned
    and opened on that port alone at the start (resolved_network). Errors are left to validate()."""
    try:
        found, _ = selection(a)
    except ValueError:
        return
    parsed = found["parsed"]
    if parsed["loopback"]:
        if loopback_reachable and str(parsed["port"]) not in a.allow_host_port:
            a.allow_host_port.append(str(parsed["port"]))
    elif parsed["address"]:
        target = f"{parsed['hostform']}:{parsed['port']}"
        if target not in a.allow_tcp:
            a.allow_tcp.append(target)
    elif parsed["port"] == 443 and parsed["host"] not in a.allow_host:
        a.allow_host.append(parsed["host"])
    rule = prefix_rule(a, found)
    if rule and rule not in a.allow_http:
        a.allow_http.append(rule)


def prefix_rule(a, endpoint):
    """The path prefix as a rule of the proxy (an --allow-http entry): only requests below it reach the endpoint's
    host. Rules name hosts, so an address gets none; they need the proxy."""
    parsed = endpoint["parsed"]
    if parsed["prefix"] and not parsed["address"] and "." in parsed["host"] and not a.no_proxy and not a.offline:
        return f"{parsed['host']} * {parsed['prefix']}/**"
    return None


def validate(a, proxy_enabled, loopback_reachable, within_ceiling):
    """Refuse what cannot work, before anything starts."""
    found, model = selection(a)
    parsed = found["parsed"]
    override = getattr(a, "llm_translate", None)
    gap = api_gap(found, a.agent, override)
    if gap:  # said, and the start goes on (the user's rule): the agent meets the server's own refusal
        print(printable(f"agent-sandbox: WARNING: --llm {found['name']}: {gap}; the start goes on, and the server "
                        f"will refuse the agent's requests until one of these is done"), file=sys.stderr)
    if a.offline:
        raise ValueError(f"--llm {found['name']} needs the network to its server; drop --offline")
    if parsed["loopback"] and not loopback_reachable:
        raise ValueError(f"--llm {found['name']}: {found['url']} is on this host's loopback, which only the Podman "
                         "backend with its default network reaches (--allow-host-port)")
    own = found["api_key_secret"] or found["headers"] or found["ca"]
    if own and not proxy_enabled:
        raise ValueError(f"--llm {found['name']}: its key, headers or CA are used by the connection proxy, so the "
                         "agent never sees them; drop --no-proxy")
    if any(host_matches(parsed["host"], pattern) for pattern in a.no_inspect) and own:
        raise ValueError(f"--llm {found['name']}: --no-inspect {parsed['host']} would keep the proxy from adding "
                         "the key")
    if a.agent == "opencode" and a.local_config:
        raise ValueError("--llm configures OpenCode itself; drop --local-config")
    options = a.agent_args[:a.agent_args.index("--")] if "--" in a.agent_args else a.agent_args
    if a.agent == "codex" and any(value in ("-p", "--profile") or value.startswith("--profile=") for value in options):
        raise ValueError(f"--llm selects Codex's profile {CODEX_PROFILE}; drop -p/--profile from the agent's arguments")
    taken = set(agent_environment(a, windows=False)) & (set(a.env) |
                                                         {value.partition("=")[0] for value in a.secret_env})
    if taken:
        raise ValueError(f"--llm sets {', '.join(sorted(taken))} for the agent; drop it from --env/--secret-env")
    secret_values(found)  # missing or malformed secrets stop the start here, before anything runs
    if parse_offer(getattr(a, "llm_models", None)) is not None and len(selected_models(a)) > 1:
        raise ValueError(f"--llm {printable(a.llm)} names its models, and so does --llm-models: name them in one "
                         "place (--llm NAME:MODEL --llm-models MODEL,MODEL...)")
    override, start = start_params(a, found)  # a parameter the kind does not take stops the start here
    tools, source = start_tools(a)  # an --llm-tools (or a profile's tools) that is no list of tools stops it here
    if runs_claude(a) and tools is not None:
        print(printable(f"agent-sandbox: note: --llm {found['name']}: Claude Code's tools that local models do not "
                        f"use are left out of its requests (--llm-tools {tools_text(tools)}"
                        f"{' from the model profile' if source == 'profile' else ''}: it keeps "
                        f"{', '.join(kept_tools(tools))} and every MCP tool; --llm-tools all keeps every tool)"),
              file=sys.stderr)
    elif getattr(a, "llm_tools", None) is not None and not runs_claude(a):
        print("agent-sandbox: note: --llm-tools chooses Claude Code's tools; this start runs no Claude Code",
              file=sys.stderr)
    values = effective_params(found, model, override)[0]
    loop = loop_config(found, start)
    guarded = loop["warn"] or loop["block"] or loop["failures"] or loop["text"]
    if (any(key != "num_ctx" for key in values) or guarded) and \
            (not proxy_enabled or any(host_matches(parsed["host"], pattern) for pattern in a.no_inspect)):
        print(f"agent-sandbox: note: --llm {found['name']}: the sampling parameters and the loop guard are applied by "
              "the connection proxy, which does not see this server's requests here (--no-proxy or --no-inspect): "
              "only num_ctx and max_tokens reach the agent's configuration", file=sys.stderr)
    hint = modelfile_hint(found, model, effective_params(found, model, override, profile=False)[0])
    if hint:
        print(printable(f"agent-sandbox: note: --llm {found['name']}: {hint}"), file=sys.stderr)
    if not parsed["address"] and not parsed["loopback"] and not within_ceiling(a, host=parsed["host"]):
        raise ValueError(f"--llm {found['name']}: {parsed['host']} is not among the hosts the administrator's "
                         "policy allows (allow_hosts)")
    if found["insecure_http"]:
        print(f"agent-sandbox: WARNING: --llm {found['name']} uses plain http to a server outside your local "
              "networks (--insecure-http): prompts, code and the key cross the network unencrypted",
              file=sys.stderr)
    cloud, text = provider_of(found), None
    if cloud:  # OpenRouter, Mistral, Melious: what this agent can and cannot do there (cloud_providers.agent_note)
        text = providers_module().agent_note(cloud, a.agent, model)
        if text:
            print(printable(f"agent-sandbox: note: --llm {found['name']}: {text}"), file=sys.stderr)
    for line in translation_lines(a, found, model, told=bool(cloud and "translat" in (text or ""))) or \
            feature_lines(a, found, model):  # (an agent that speaks the server's own API: the model's gaps alone)
        print(printable(line), file=sys.stderr)
    note = switch_note(a)
    if note:
        print(printable(f"agent-sandbox: note: {note}"), file=sys.stderr)
    for line in use_case_lines(getattr(a, "_llm_use_case", None), found["name"]):
        print(line, file=sys.stderr)
    report = profile_report(a, found, model)
    for line in profile_lines(report, found["name"]) if report else []:
        print(line, file=sys.stderr)
    return found, model


def host_matches(host, pattern):
    pattern = pattern.lower()
    return host == pattern or (pattern.startswith("*.") and host.endswith(pattern[1:]))


def resolved_network(a, hosts, resolve_names):
    """At the start, after the launcher resolved its hosts: the endpoint's name on a port other than 443 is
    resolved too, pinned ({name: addresses}, returned for /etc/hosts) and opened on exactly that port (added to
    --allow-tcp). Plain http to a name is refused unless all its addresses are local. Sets a.llm_addresses."""
    found, _ = selection(a)
    parsed = found["parsed"]
    pins = {}
    if parsed["loopback"]:
        addresses = ["127.0.0.1"]
    elif parsed["address"]:
        addresses = [parsed["address"]]
    else:
        addresses = hosts.get(parsed["host"])
        if addresses is None:
            addresses = resolve_names([parsed["host"]])[parsed["host"]]
            pins[parsed["host"]] = addresses
        if parsed["port"] != 443 or parsed["host"] in pins:
            for address in addresses:
                target = f"[{address}]:{parsed['port']}" if ":" in address else f"{address}:{parsed['port']}"
                if target not in a.allow_tcp:
                    a.allow_tcp.append(target)
    problem = plain_http_problem(parsed, addresses)
    if problem and not found["insecure_http"]:
        raise ValueError(f"--llm {found['name']}: {problem}")
    a.llm_addresses = addresses
    return pins


def title_of(name):
    """The session title the relay answers OpenCode's title request with: NAME (the start's, as sandbox-ai list shows
    it) printable on one line, at most TITLE_LIMIT characters (OpenCode cuts a title there), or None."""
    text = "".join(c for c in str(name or "") if c.isprintable()).strip()[:TITLE_LIMIT].strip()
    return text or None


def proxy_entry(a, get=None, title=None):
    """proxy.json's "llm": where the proxy swaps the placeholder for the key (and adds the header secrets), and the
    endpoint's own CA. The values live only there, in the proxy's directory the agent cannot read. TITLE: the name
    the start runs under, OpenCode's session title (runtime.llm_title_request; none: OpenCode asks the model)."""
    found, model = selection(a)
    parsed = found["parsed"]
    key, headers = secret_values(found, get)
    title = title_of(title)
    return [{"name": found["name"], "scheme": parsed["scheme"], "host": parsed["host"], "port": parsed["port"],
             **({"title": title} if title else {}),
             "addresses": list(getattr(a, "llm_addresses", []) or ([parsed["address"]] if parsed["address"] else [])),
             "prefix": parsed["prefix"], **({"no_v1": True} if found.get("no_v1") else {}),
             "placeholder": placeholder_for(a, found), "key": key,
             "headers": [[name, value] for name, value in headers], "ca": ca_text(found),
             **proxy_params(a, found, model)}]


# OpenCode asks the model for a session title beside the first real request (OpenCode 1.19.5 with max_tokens 32000;
# 2.2.5 with its own prompt), and at LM Studio's parallel 1 the real request waits for it: Seed-OSS-36B thought for
# 462-544 s over a title (the local-model research's round 3). Neither has a setting for a fixed title (1.19.5's
# agent "title": a prompt, a model, disable - disabled, the title stays "New session - DATE"; 2.2.5: only a plugin's
# hook), so the relay answers that request itself with the start's name (runtime.llm_title_request): the session is
# named as sandbox-ai list names the start, and the model is not asked. Your own agent.title (a prompt of yours, a
# model, disable) is left alone: its request is not OpenCode's own and goes to the model as it came.
TITLE_LIMIT = 100


# OpenCode's cut of a tool's output (the loop guard's compaction layer): what is longer reaches the model as a
# preview and the path of a file in OpenCode's home. 50,000 bytes: a whole part of the files MCP server's read_file
# fits (24,000 characters since sandbox-ai-mcp's servers/files answers in parts of that size; as JSON ~25 KB for
# ASCII text, ~31 KB with escapes and UTF-8), and one result cannot cost tens of thousands of tokens: with 128 KiB
# (0.1.96 and 0.1.97, when the server's parts were 60,000 characters and the model saw 860 bytes of one at 50,000)
# a single `read` took a request from 9k to 45k tokens, 47 s before the first token (the local-model research's
# evidence/tool_output_limits.txt and runs/t2_debug__opencode-hf__qcn). 1000 lines: a shell command's long output
# stays cut.
OPENCODE_TOOL_OUTPUT = {"max_lines": 1000, "max_bytes": 50000}


def opencode_config(endpoint, model, only=False, allowed=None, contexts=None, outputs=None, loop=None, wait=None, prune=True,
                    instructions="/root/" + LOOP_INSTRUCTIONS, vision=None):
    """OpenCode's configuration (the v1 shape, which OpenCode 2 reads too): an OpenAI-compatible provider
    (@ai-sdk/openai-compatible, Chat Completions) with the endpoint's models, or exactly ALLOWED (the models
    --llm NAME:MODEL,... names: no other one is offered). ONLY (--no-provider-defaults): no other provider is
    offered. CONTEXTS ({model: tokens}): limit.context and limit.output of the models whose window is known;
    OUTPUTS ({model: tokens}, their max_tokens): limit.output at most that. LOOP (loop_config): its OpenCode layers -
    steps (agent.<name>.steps), compaction (compaction, tool_output), instructions (the loop guard's file). WAIT
    (agent_wait, seconds): the provider's headerTimeout and chunkTimeout (OpenCode's own: 5 minutes each), and no
    timeout of the whole request. PRUNE: compaction.prune (OpenCode 1's; OpenCode 2 ignores it with a warning, so its
    file leaves it out). INSTRUCTIONS: where the loop guard's file lies in the sandbox (OpenCode 1's HOME; OpenCode
    2's read-only /etc/opencode2). VISION ({model}): the models that read images - OpenCode takes a custom provider's
    model for text-only and refuses to pass an image on ("this model does not support image input") unless its
    modalities say image (round 5)."""
    pid = provider_id(endpoint)
    names = list(dict.fromkeys([model, *(allowed if allowed else endpoint.get("models", []))]))

    def entry(name):
        context = context_value((contexts or {}).get(name))
        made = {"name": name}
        if context:
            output = output_limit(context)
            ceiling = (outputs or {}).get(name)
            made["limit"] = {"context": context, "output": min(output, ceiling) if ceiling else output}
        if name in (vision or ()):
            made.update({"attachment": True, "modalities": {"input": ["text", "image"], "output": ["text"]}})
        return made
    config = {"$schema": "https://opencode.ai/config.json",
              "provider": {pid: {"npm": "@ai-sdk/openai-compatible",
                                 "name": f"{endpoint['name']} ({KINDS[endpoint['kind']]['label']})",
                                 "options": {"baseURL": agent_url(endpoint), "apiKey": PLACEHOLDER},
                                 "models": {name: entry(name) for name in names}}},
              "model": f"{pid}/{model}", "small_model": f"{pid}/{model}", "share": "disabled"}
    if wait:
        # OpenCode 1.19.5 (OpenCode 2 alike) wraps the provider's fetch: headerTimeout (response headers) and
        # chunkTimeout (between two chunks), 300000 ms each by default, timeout (the whole request; false: none). A
        # silent prefill ended with "Provider response headers timed out after 300000ms" and the request sent again.
        config["provider"][pid]["options"].update({"timeout": False, "headerTimeout": wait * 1000,
                                                   "chunkTimeout": wait * 1000})
    if only:
        config["enabled_providers"] = [pid]
    loop = loop or {}
    if loop.get("steps"):
        steps = loop["steps"]
        config["agent"] = {"build": {"steps": steps}, "plan": {"steps": max(3, steps * 45 // 100)},
                           "explore": {"steps": max(3, steps * 45 // 100)},
                           "general": {"steps": max(4, steps * 2 // 3)}}
    if loop.get("compaction"):
        context = context_value((contexts or {}).get(model))
        config["compaction"] = {"auto": True, **({"prune": True} if prune else {}),
                                **({"reserved": max(2048, context // 5)} if context else {})}
        config["tool_output"] = dict(OPENCODE_TOOL_OUTPUT)
    if loop.get("instructions"):
        config["instructions"] = [instructions]
    return config


# Claude Code puts the MCP servers' tools behind its ToolSearch tool (deferred: the model sees their names only once
# it searched); the local-model research's scripted model was offered 12 tools, none of the MCP servers'
# (runs/mock_claude), and a local model rarely thinks of searching. ENABLE_TOOL_SEARCH=false (2.1.322: its "standard"
# mode) sends every tool with each request. Yours (--env) wins.
CLAUDE_TOOL_SEARCH = "ENABLE_TOOL_SEARCH"


def claude_environment(endpoint, model, given=()):
    """Claude Code against an Anthropic-compatible server: the placeholder as ANTHROPIC_AUTH_TOKEN (a Bearer token,
    which all four servers accept; vLLM accepts no other), every model slot on MODEL, no traffic to Anthropic
    beyond what the network options allow anyway, and the MCP servers' tools offered as they are (no tool search,
    unless GIVEN, the names of your --env and --secret-env, has its variable)."""
    return {"ANTHROPIC_BASE_URL": agent_url(endpoint, "anthropic"), "ANTHROPIC_AUTH_TOKEN": PLACEHOLDER,
            # Empty: a key here would make Claude ask whether to use it (and send x-api-key).
            "ANTHROPIC_API_KEY": "",
            "ANTHROPIC_MODEL": model, "ANTHROPIC_DEFAULT_OPUS_MODEL": model, "ANTHROPIC_DEFAULT_SONNET_MODEL": model,
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": model, "CLAUDE_CODE_SUBAGENT_MODEL": model,
            # The name older Claude Code releases read for background and agent-spawn calls (the Melious CLI pins it
            # too): unset, it routes to whatever the server maps to haiku - a 404 where it has no such model.
            "ANTHROPIC_SMALL_FAST_MODEL": model,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            # The attribution block changes per request and defeats the servers' prompt caching.
            "CLAUDE_CODE_ATTRIBUTION_HEADER": "0",
            **({} if CLAUDE_TOOL_SEARCH in given else {CLAUDE_TOOL_SEARCH: "false"}),
            # The model profile's variables (Nemotron: CLAUDE_CODE_DISABLE_THINKING), under yours.
            **{name: value for name, value in ((model_profile(endpoint, model) or {}).get("env") or {}).items()
               if name not in given}}


# Claude Code knows the context window of Anthropic's models only. For any other model ID it warns ('Model "M" isn't
# recognized · context assumed to be 1m tokens', 2.1.325; 200k tokens in 2.1.322) and compacts the conversation at
# that window - a local model's 4k-256k overflow long before: the server refuses the request or cuts the
# conversation. Its documented override (code.claude.com/docs/en/model-config, "Correct the window for a gateway or
# custom model ID"): CLAUDE_CODE_MAX_CONTEXT_TOKENS, taken on its own for an ID that does not start with claude- (one
# Claude Code knows keeps its own window, the variable is ignored there). CLAUDE_CODE_MAX_OUTPUT_TOKENS: the most
# tokens of one answer, reserved out of the window before compaction (an unknown ID's default is 32000).
# CLAUDE_CODE_AUTO_COMPACT_WINDOW: the window its auto-compaction works against (2.1.322 reads it, "such as 200k or
# 200000"); told no window, the local-model research's Claude Code 2.1.322 compacted at ~164k tokens of a model
# loaded with 131,072 (runs/growc_default), with either variable at ~88k (runs/growc_maxctx, growc_window). Both
# are set: the one window, whichever of them a Claude Code version reads.
CLAUDE_WINDOW = "CLAUDE_CODE_MAX_CONTEXT_TOKENS"
CLAUDE_COMPACT = "CLAUDE_CODE_AUTO_COMPACT_WINDOW"
CLAUDE_OUTPUT = "CLAUDE_CODE_MAX_OUTPUT_TOKENS"
CLAUDE_OWN = 25000   # tokens of the window Claude Code's own instructions and tool definitions take, about


CLAUDE_SMALL_WINDOW, CLAUDE_SMALL_OUTPUT = 65536, 8192


def claude_window_environment(a, found, model):
    """Claude Code's window variables for MODEL at FOUND: the context window it is told (the start's num_ctx, else
    what the server has the model loaded with or reports: agent_context) and the most tokens of one answer (the
    max_tokens ceiling, else a quarter of the window). Your own --env/--secret-env of either stays yours. With no
    window known a note says what Claude Code assumes and how to set it; a window that leaves Claude Code little
    room is warned about."""
    if model.lower().startswith("claude-") or "[1m]" in model.lower():
        return {}  # a model Claude Code knows: its own window (a gateway's vendor/name - OpenRouter's
        # anthropic/claude-sonnet-4.5, dots and all - is an ID of no family it knows: it gets the window)
    given = set(getattr(a, "env", None) or []) | {value.partition("=")[0]
                                                   for value in getattr(a, "secret_env", None) or []}
    if CLAUDE_WINDOW in given:
        return {}
    context = start_context(a, found, model)
    if not context:
        print(printable(
            f"agent-sandbox: note: --llm {found['name']}: Claude Code does not know the model {model} and assumes a "
            "context window of its own for it (it says: isn't recognized · context assumed to be ...); the server "
            "did not say its window, so Claude Code may compact too late and the server refuse or cut the "
            f"conversation. Set the window: sandbox-ai llm set {found['name']} --model {model} --param "
            "num_ctx=TOKENS (or --llm-param num_ctx=TOKENS for this start)"), file=sys.stderr)
        return {}
    if context < 2 * CLAUDE_OWN:
        print(printable(
            f"agent-sandbox: WARNING: --llm {found['name']}: {model} has a context window of {context} tokens; "
            f"Claude Code's own instructions and tools take about {CLAUDE_OWN} of it, which leaves little or nothing "
            "for the work: load the model with 64k tokens or more (LM Studio: Context Length; Ollama: "
            "OLLAMA_CONTEXT_LENGTH; llama.cpp: --ctx-size; vLLM: --max-model-len)"), file=sys.stderr)
    values = effective_params(found, model, start_params(a, found)[0])[0]
    # At most a quarter of the window, whatever max_tokens allows: Claude Code reserves the answer (up to 20k) out of
    # the window and compacts ~13k before the rest; half of a 32k-48k window left it 3-20k (round 5: "Autocompact is
    # thrashing" at 32k, compactions at ~17-20k of 48k).
    output = max(256, min(values["max_tokens"], context // 4)) if values.get("max_tokens") else output_limit(context)
    # Up to a 64k window at most 8192: Claude Code's own prompt (24-28k) refilled a 16384-limit 64k window within 3
    # turns of every compaction until its breaker ended the run (round 6, D13: 8192 + the PROGRESS.md line passed).
    if context <= CLAUDE_SMALL_WINDOW:
        output = min(output, CLAUDE_SMALL_OUTPUT)
    env = {CLAUDE_WINDOW: str(context)}
    if CLAUDE_COMPACT not in given:
        env[CLAUDE_COMPACT] = str(context)
    if CLAUDE_OUTPUT not in given:
        env[CLAUDE_OUTPUT] = str(output)
    return env


def claude_settings(document):
    """~/.claude/settings.json: WebFetch's domain check goes to api.anthropic.com; skipped, since the server here is
    another. Returns whether DOCUMENT changed."""
    if document.get("skipWebFetchPreflight") is True:
        return False
    document["skipWebFetchPreflight"] = True
    return True



def claude_state(document):
    """~/.claude.json: first-run setup done. Without a claude.ai login (none is copied for --llm) Claude would
    otherwise start with its setup screens, the login step included. Returns whether DOCUMENT changed."""
    changed = False
    if document.get("hasCompletedOnboarding") is not True:
        document["hasCompletedOnboarding"] = changed = True
    if not isinstance(document.get("theme"), str) or not document["theme"]:
        document["theme"], changed = "dark", True
    return changed


# Codex (0.134 or later) layers $CODEX_HOME/NAME.config.toml over config.toml when started with --profile NAME:
# a file of our own, so the user's config.toml (and the workspaces' trust in it) stays as it is.
CODEX_PROFILE = "sandbox-ai-llm"


def toml_string(value):
    # JSON's escapes are TOML's for the ASCII text written here (names, URLs, model ids).
    return json.dumps(value)


def codex_profiles(models):
    """{model: profile name} of the per-model Codex profiles (sandbox-ai-llm-SLUG) of MODELS."""
    found = {}
    for model in models:
        found[model] = f"{CODEX_PROFILE}-{profile_slug(model, {p[len(CODEX_PROFILE) + 1:] for p in found.values()})}"
    return found


def codex_profile(endpoint, model, context=None, wait=None, profile=CODEX_PROFILE):
    """~/.codex/PROFILE.config.toml: a provider with the Responses API (Codex has no other since 0.95.0),
    the key from an environment variable that holds only the placeholder, and none of Codex's own calls home
    (update check, analytics, metrics, plugin sync, the hosted web search a local server does not have). CONTEXT:
    the model's context window as the server reports it (model_context_window), when known. WAIT
    (stream_idle_timeout, seconds): the provider's stream_idle_timeout_ms."""
    pid = provider_id(endpoint)
    context = context_value(context)
    return "\n".join([
        f"# Written by sandbox-ai for --llm {endpoint['name']} at every start (codex --profile {profile}).",
        f"model_provider = {toml_string(pid)}",
        f"model = {toml_string(model)}",
        *([f"model_context_window = {context}"] if context else []),
        "check_for_update_on_startup = false",
        'web_search = "disabled"',
        "",
        f"[model_providers.{pid}]",
        f"name = {toml_string(endpoint['name'] + ' (' + KINDS[endpoint['kind']]['label'] + ')')}",
        f"base_url = {toml_string(agent_url(endpoint))}",
        f"env_key = {toml_string(KEY_VARIABLE)}",
        'wire_api = "responses"',
        *([f"stream_idle_timeout_ms = {int(wait) * 1000}"] if wait else []),
        "",
        "[analytics]",
        "enabled = false",
        "",
        "[otel]",
        'metrics_exporter = "none"',
        "",
        "[features]",
        "plugins = false",
        ""])


def placeholder_for(a, endpoint):
    """The placeholder the agent sends instead of ENDPOINT's key (the proxy swaps exactly it): for Hermes at
    OpenRouter one with OpenRouter's key prefix, which Hermes requires (hermes.OPENROUTER_PLACEHOLDER)."""
    if a.agent == "hermes" and endpoint["parsed"]["host"] == HERMES_OPENROUTER_HOST:
        return HERMES_OPENROUTER_PLACEHOLDER
    return PLACEHOLDER


# hermes.py's values (kept here as well: this module loads no sibling); a test keeps both the same.
HERMES_OPENROUTER_HOST = "openrouter.ai"
HERMES_OPENROUTER_PLACEHOLDER = "sk-or-v1-sandbox-ai-placeholder"
HERMES_CONFIG = "/etc/hermes/config.yaml"
# Hermes refuses a smaller context window (agent_init._enforce_minimum_context: "below the minimum 64,000 required by
# Hermes Agent"), and its user sees only "Something went wrong and I couldn't finish this reply".
HERMES_MIN_CONTEXT = 64000


def hermes_config(a):
    """Hermes' model section for --llm (laid into its managed configuration by hermes.llm_config's rules): the
    provider, the URL with /v1, the model, its context window when known, the loop guard's layers."""
    found, model = selection(a)
    behind = bool(getattr(a, "vpn", None))
    note = keep_loaded(found, model, a, behind_vpn=behind)
    if note:
        print(printable(f"agent-sandbox: {'WARNING: ' if note.startswith('WARNING: ') else ''}--llm {found['name']}: "
                        f"{note[9:] if note.startswith('WARNING: ') else note}"), file=sys.stderr)
    # Ollama serves the agent's requests with the window it loads the model with, whatever Hermes is told (its
    # OpenAI-compatible API takes no num_ctx): Hermes is told that (start_context), and refused below its minimum.
    context = start_context(a, found, model)
    unknown_window_note(a, found, model, context_value(context), "hermes")
    served, how = served_context(a, found, model)
    loop = loop_guard_of(a, found)
    openrouter = found["parsed"]["host"] == HERMES_OPENROUTER_HOST
    section = {"provider": "openrouter" if openrouter else "custom", "base_url": agent_url(found), "default": model}
    if not openrouter:
        section["api_key"] = PLACEHOLDER
    if context_value(context):
        section["context_length"] = context_value(context)
        if section["context_length"] < HERMES_MIN_CONTEXT and served and section["context_length"] == served:
            why = OLLAMA_HOW.get(how, "as it loads it")
            problem = (f"--llm {found['name']}: Hermes needs a context window of at least 64,000 tokens and refuses "
                       f"to work with less (it says only 'Something went wrong'); Ollama serves {model} with "
                       f"{served} tokens ({why}), and its OpenAI-compatible API takes no num_ctx. Set "
                       "OLLAMA_CONTEXT_LENGTH=65536 (or more) "
                       "on the server and restart it, or give the model PARAMETER num_ctx 65536 in a Modelfile "
                       f"(ollama create); a model loaded already keeps its window until it is unloaded (sandbox-ai "
                       f"llm unload {found['name']} {model})")
            if a.agent == "hermes":
                raise ValueError(problem)
            print(printable(f"agent-sandbox: WARNING: {problem}"), file=sys.stderr)  # Hermes as a helper
        elif section["context_length"] < HERMES_MIN_CONTEXT:
            problem = (f"--llm {found['name']}: Hermes needs a context window of at least 64,000 tokens and refuses "
                       f"to work with less (it says only 'Something went wrong'); {model} would be told "
                       f"{section['context_length']}. Load the model with 64k tokens or more: --llm-param "
                       "num_ctx=65536 (LM Studio loads it so; or its Context Length), Ollama: OLLAMA_CONTEXT_LENGTH, "
                       "llama.cpp: --ctx-size, vLLM: --max-model-len")
            if a.agent == "hermes":
                raise ValueError(problem)
            print(printable(f"agent-sandbox: WARNING: {problem}"), file=sys.stderr)  # Hermes as a helper
    config = {"model": section, "fallback_providers": []}
    if loop["enabled"]:
        config["tool_loop_guardrails"] = {"warnings_enabled": True, "hard_stop_enabled": True,
                                          "non_interactive_hard_stop_enabled": True}
    if loop.get("steps"):
        config["agent"] = {"max_turns": loop["steps"]}
    if loop.get("compaction"):
        config["compression"] = {"enabled": True}
    if loop.get("instructions"):
        config["skills"] = {"auto_load": ["sandbox-ai-loop-guard"]}
    return config


QWEN_SETTINGS = "/etc/qwen-code/settings.json"  # qwen.py's SETTINGS (this module loads no sibling)
# Qwen Code's waits for --llm, all from agent_wait (LOCAL_WAIT for a server of your own): a large local model may be
# silent for minutes before its first token. Qwen Code 0.26.4 takes a modelProviders model's timeout (per request,
# 120 s by default) and streamIdleTimeoutMs (240 s) from that entry's generationConfig - not from model.generationConfig
# nor, for timeout, QWEN_CODE_API_TIMEOUT_MS; the variables QWEN_WAITS say the same for any other model. A stream's
# whole-life cap (15 minutes upstream) has only QWEN_STREAM_MAX_LIFETIME_MS: never under LOCAL_WAIT. 2 retries.
QWEN_RETRIES = 2
QWEN_WAITS = ("QWEN_STREAM_IDLE_TIMEOUT_MS", "QWEN_CODE_API_TIMEOUT_MS")
QWEN_LIFETIME = "QWEN_STREAM_MAX_LIFETIME_MS"
# Qwen Code 0.26.4's managed auto-memory sends one more request with the whole conversation after every turn (memory
# extraction), auto-dream one to consolidate the memories: on a local model each is a long prefill of its own (the
# local-model research's mock: 6 requests for a two-turn task, 4 with both off). Off for --llm; ~/.qwen/QWEN.md, the
# memory you keep, is not touched.
QWEN_MEMORY = {"enableManagedAutoMemory": False, "enableManagedAutoDream": False}
QWEN_EXCLUDED_TOOLS = ("read_mcp_resource",)  # tools.exclude for --llm (qwen_settings)
GOOSE_CONFIG = "/etc/goose/config.yaml"  # goose.py's CONFIG
GOOSE_LOOP_FILE = "/etc/goose/sandbox-ai-loop-guard.md"  # goose.py's LOOP_FILE
OPENHANDS_SETTINGS = "/etc/openhands/settings.json"  # openhands.py's SETTINGS
# letta.py's LLM_PROVIDER, LLM_URL_VARIABLE, LLM_KEY_VARIABLE: Letta Code's OpenAI-compatible provider that reads its
# server and key from variables.
LETTA_PROVIDER = "llama-cpp"
LETTA_URL_VARIABLE = "LLAMA_CPP_BASE_URL"
LETTA_KEY_VARIABLE = "LLAMA_CPP_API_KEY"
PI_PROVIDER = "sandbox-ai"  # pi.py's LLM_PROVIDER: the provider sandbox-ai's extension registers for --llm
OMP_PROVIDER = "sandbox-ai"  # omp.py's LLM_PROVIDER: the provider of the models.yml sandbox-ai writes for --llm
OMP_MODELS = ".omp/agent/models.yml"  # omp.py's MODELS_FILE (in the sandbox HOME)
OMP_MARK = "# sandbox-ai: generated for --llm"  # omp.py's MODELS_MARK: the first line of a models.yml of ours
OMP_BACKUP = OMP_MODELS + ".before-sandbox-ai"  # the user's own models.yml, kept when ours replaces it
VIBE_PROVIDER = "sandbox-ai"  # vibe.py's LLM_PROVIDER: the provider (and the model's alias) vibe_llm sets
VIBE_KEY_VARIABLE = "SANDBOX_AI_LLM_KEY"  # vibe.py's LLM_KEY_VARIABLE: the variable that holds the placeholder
ZCODE_PROVIDER = "sandbox-ai"  # zcode.py's LLM_PROVIDER: the provider of the provider file sandbox-ai writes for --llm
ZCODE_ZAI_PROVIDER = "sandbox-ai-zai"  # zcode.py's ZAI_PROVIDER: the provider of --api-key api.z.ai=NAME
ZCODE_PROVIDER_FILE = ".zcode/v2/provider_config.json"  # zcode.py's PROVIDER_FILE (in the sandbox HOME)
ZCODE_BACKUP = ZCODE_PROVIDER_FILE + ".before-sandbox-ai"  # the user's own provider file, kept when ours replaces it
# The model roles oh-my-pi's default selection would fill from other providers (tiny, memory: background work such
# as titles; commit; task: subagents): all of them the start's model.
OMP_ROLES = ("default", "smol", "slow", "plan", "commit", "tiny", "memory", "task")
DSH_PATCH = "/etc/dsh/sandbox-ai.patch.yml"  # dsh.py's PATCH
DSH_ROUTE = "sandbox-ai"  # dsh.py's LLM_ROUTE


def llm_context(a, found, model):
    """The model's context window as the agent is told it (the start's num_ctx, else what the server reports)."""
    behind = bool(getattr(a, "vpn", None))
    note = keep_loaded(found, model, a, behind_vpn=behind)
    if note:
        print(printable(f"agent-sandbox: {'WARNING: ' if note.startswith('WARNING: ') else ''}--llm {found['name']}: "
                        f"{note[9:] if note.startswith('WARNING: ') else note}"), file=sys.stderr)
    return start_context(a, found, model)


def qwen_generation(wait):
    """A Qwen Code provider entry's generationConfig waits for WAIT seconds (None: Qwen Code's own) and retries."""
    return {**({"timeout": wait * 1000, "streamIdleTimeoutMs": wait * 1000} if wait else {}),
            "maxRetries": QWEN_RETRIES}


def qwen_wait_environment(a, found, model):
    """Qwen Code's wait variables for agent_wait (your own --env of them wins)."""
    wait = agent_wait(a, found, model)
    env = {**({name: str(wait * 1000) for name in QWEN_WAITS} if wait else {}),
           QWEN_LIFETIME: str(max(wait or 0, LOCAL_WAIT) * 1000)}
    given = passed_names(a)
    return {name: value for name, value in env.items() if name not in given}


def qwen_settings(a):
    """Qwen Code's system settings for --llm (laid over its defaults by qwen.managed_settings): OpenAI-compatible
    auth, the model, the server as the model's provider (its /v1 URL, the context window when known, the waits of
    agent_wait, the key from OPENAI_API_KEY: the placeholder), no managed auto-memory (QWEN_MEMORY), and the loop
    guard's turn limit and Qwen Code's own loop detection."""
    found, model = selection(a)
    names = offered_models(a)[0]
    contexts = model_limits(a, found, names)[0]
    contexts[model] = llm_context(a, found, model)
    unknown_window_note(a, found, model, contexts[model], "qwen")

    def entry(name):
        # Each model of the server its own entry (Qwen Code tells them apart by id and baseUrl): /model offers them.
        made = {"id": name, "name": f"{name} ({found['name']}, sandbox-ai)", "baseUrl": agent_url(found),
                "envKey": "OPENAI_API_KEY", "generationConfig": qwen_generation(agent_wait(a, found, name))}
        if contexts.get(name):
            made["generationConfig"]["contextWindowSize"] = contexts[name]
        return made
    settings = {"security": {"auth": {"selectedType": "openai"}}, "model": {"name": model},
                "modelProviders": {"openai": [entry(name) for name in names]}, "memory": dict(QWEN_MEMORY)}
    loop = loop_guard_of(a, found)
    # No loop setting for Qwen Code: 0.26.4's heuristic loop detection halted a local model's reasoning a minute into
    # a task ("Loop detection halted the run (repetitive_thoughts ...)": Laguna-S, Qwen3.6-35B, the local-model
    # research's round 1) and sandbox-ai turned it off (model.skipLoopDetection) and kept loopProtection "stop" with
    # the loop guard on. Qwen Code 0.29 removed both - "loop detection no longer exists" - and warns at every start
    # about a settings file that still names them (REMOVED_MODEL_SETTINGS). sandbox-ai's own guard holds on the wire
    # (the same call, repeated text), and model.maxSessionTurns below.
    # Qwen Code's tool for MCP resources left out: it lists read_mcp_resource ("Reads a resource from a configured MCP
    # server ...") among its deferred tools whatever a server advertises, and a local model asked for an MCP server's
    # tool found it with tool_search and guessed URIs until Qwen Code stopped the run (Laguna-S, round 1:
    # runs/smoke__qwen__laguna__r2); the proxy's sentence (runtime.llm_resource_hint) never reaches it, as it is not in
    # the request's tools. sandbox-ai's catalog servers publish no resources.
    settings["tools"] = {"exclude": list(QWEN_EXCLUDED_TOOLS)}
    if loop.get("steps") and "steps" in loop_given(a, found):
        # Only steps you set: Qwen Code's own limit is otherwise qwen.MAX_SESSION_TURNS (the guard's default is a
        # step limit of one turn, Qwen Code's counts a whole session).
        settings["model"]["maxSessionTurns"] = loop["steps"]
    return settings


def dsh_config(a):
    """DSH's model for --llm (patch rows by dsh.model_rows): an OpenAI chat-completions route at the server's /v1
    URL with the model and its context window, the key from SANDBOX_AI_LLM_KEY (the placeholder), and the loop
    guard's instructions for its system prompt."""
    found, model = selection(a)
    names = offered_models(a)[0]
    contexts = model_limits(a, found, names)[0]
    contexts[model] = llm_context(a, found, model)
    unknown_window_note(a, found, model, contexts[model], "dsh")
    # The route's models are what DSH's model selection offers (a model not listed fails with UNKNOWN_MODEL).
    route = {"displayName": f"{found['name']} (sandbox-ai)", "apiKeyEnv": KEY_VARIABLE, "api": "openai-completions",
             "baseURL": agent_url(found),
             "models": [{"id": name, **({"contextWindow": contexts[name]} if contexts.get(name) else {})}
                        for name in names]}
    loop = loop_guard_of(a, found)
    return {"route": route, "model": model, "instructions": loop_text(loop) if loop.get("instructions") else None}


# Goose 1.57.0's waits, in seconds: OPENAI_TIMEOUT (its openai provider's request, 600 by default: a silent prefill
# was given up after 600 s and sent again, three times) and GOOSE_STREAM_TIMEOUT (a stream's wait, which its error
# names beside OLLAMA_STREAM_TIMEOUT). --llm uses only the openai provider. With both at an hour it waited through
# 420 s of silence (the local-model research's runs/delayfix_silent_goose).
GOOSE_WAITS = ("OPENAI_TIMEOUT", "GOOSE_STREAM_TIMEOUT")


def goose_environment(a, found, model):
    """Goose's variables for --llm (they win over every configuration file of Goose's): its OpenAI provider at the
    server's /v1 URL with the model, the placeholder as key, its waits of agent_wait (your own --env of them wins), the
    context window when known, and the loop guard's turn limit (GOOSE_MAX_TURNS) and instructions (the Top Of Mind
    extension adds GOOSE_MOIM_MESSAGE_FILE's text to every turn; goose.files writes it)."""
    env = {"GOOSE_PROVIDER": "openai", "GOOSE_MODEL": model, "OPENAI_BASE_URL": agent_url(found),
           "OPENAI_API_KEY": placeholder_for(a, found)}
    wait, given = agent_wait(a, found, model), passed_names(a)
    if wait:
        env.update({name: str(wait) for name in GOOSE_WAITS if name not in given})
    context = llm_context(a, found, model)
    unknown_window_note(a, found, model, context, "goose")
    if context:
        env["GOOSE_CONTEXT_LIMIT"] = str(context)
    loop = loop_guard_of(a, found)
    if loop.get("steps"):
        env["GOOSE_MAX_TURNS"] = str(loop["steps"])
    if loop.get("instructions"):
        env["GOOSE_MOIM_MESSAGE_FILE"] = GOOSE_LOOP_FILE
    return env


NANOBOT_SETTINGS = "/etc/nanobot/sandbox-ai.json"  # nanobot.py's SETTINGS
PI_SETTINGS = "/etc/pi/sandbox-ai.json"  # pi.py's EXTENSION_CONFIG
OMP_SETTINGS = "/etc/omp/sandbox-ai.yml"  # omp.py's SETTINGS


def nanobot_config(a):
    """nanobot's settings for --llm (laid over its own file by nanobot.managed_config): its custom provider (any
    OpenAI-compatible server) at the server's /v1 URL with the placeholder as key, the model and its context window
    when known, and the loop guard's step limit (agents.defaults.maxToolIterations). nanobot has no place for the
    guard's instructions outside its own files; the proxy's sampling and the step limit hold."""
    found, model = selection(a)
    context = llm_context(a, found, model)
    unknown_window_note(a, found, model, context, "nanobot")
    defaults = {"provider": "custom", "model": model}
    if context:
        defaults["contextWindowTokens"] = context
    loop = loop_guard_of(a, found)
    if loop.get("steps"):
        defaults["maxToolIterations"] = loop["steps"]
    return {"providers": {"custom": {"apiBase": agent_url(found), "apiKey": placeholder_for(a, found)}},
            "agents": {"defaults": defaults}}


def goose_loop_text(a):
    """The loop guard's instructions for Goose's GOOSE_LOOP_FILE, or None when the guard gives none."""
    try:
        found, _ = selection(a)
    except ValueError:
        return None
    loop = loop_guard_of(a, found)
    return loop_text(loop) if loop.get("instructions") else None


def openhands_llm(a):
    """OpenHands' LLM for --llm (in the settings its start applies, openhands.managed_settings): LiteLLM's OpenAI
    provider at the server's /v1 URL with the model, the placeholder as key, the context window when known."""
    found, model = selection(a)
    settings = {"model": "openai/" + model, "base_url": agent_url(found), "api_key": placeholder_for(a, found)}
    context = llm_context(a, found, model)
    unknown_window_note(a, found, model, context, "openhands")
    if context:
        settings["max_input_tokens"] = context
    return settings


def openhands_loop(a):
    """The loop guard for OpenHands: its turn limit (the conversation's max_iterations) and instructions (the
    agent's system_message_suffix), each None when the guard gives none."""
    try:
        found, _ = selection(a)
    except ValueError:
        return None
    loop = loop_guard_of(a, found)
    return {"steps": loop.get("steps"), "instructions": loop_text(loop) if loop.get("instructions") else None}


def letta_model(a):
    """Letta Code's model handle for --llm: its OpenAI-compatible provider and the model (llama-cpp/MODEL)."""
    _, model = selection(a)
    return f"{LETTA_PROVIDER}/{model}"


def letta_environment(a, found):
    """Letta Code's variables for --llm: its OpenAI-compatible provider at the server's /v1 URL with the placeholder
    as key (Letta Code has no read-only place for the loop guard's instructions or a turn limit; the proxy's loop
    guard notes hold)."""
    return {LETTA_URL_VARIABLE: agent_url(found), LETTA_KEY_VARIABLE: placeholder_for(a, found)}


def pi_llm(a):
    """Pi's model for --llm (registered by sandbox-ai's extension, pi.extension_config): a provider PI_PROVIDER with
    the OpenAI Chat Completions API at the server's /v1 URL, the placeholder as key and the model with its context
    window when known (else Pi's default), and the loop guard's instructions (a section of Pi's system prompt) and
    turn limit (the extension stops a run there)."""
    found, model = selection(a)
    context = llm_context(a, found, model)
    unknown_window_note(a, found, model, context, "pi")
    entry = {"id": model, "name": f"{model} ({found['name']}, sandbox-ai)", "reasoning": False, "input": ["text"],
             "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}}
    if context:
        entry["contextWindow"] = context
    provider = {"name": f"{found['name']} (sandbox-ai)", "baseUrl": agent_url(found),
                "apiKey": placeholder_for(a, found), "api": "openai-completions", "models": [entry]}
    loop = loop_guard_of(a, found)
    return {"provider": {"id": PI_PROVIDER, "config": provider}, "model": model,
            "instructions": loop_text(loop) if loop.get("instructions") else None, "steps": loop.get("steps")}


def omp_llm(a):
    """oh-my-pi's model for --llm: its own models.yml in the sandbox HOME (a JSON document, which is YAML; first line
    OMP_MARK) with a provider OMP_PROVIDER - the OpenAI Chat Completions API at the server's /v1 URL, the placeholder
    as key (oh-my-pi takes a models.yml apiKey that names no variable as the key itself; the proxy swaps it), the
    model with its context window when known - and in sandbox-ai's read-only settings layer (OMP_SETTINGS, omp.py) the
    model for every role of OMP_ROLES, the waits of a server of your own (providers.streamFirstEventTimeoutSeconds,
    providers.streamIdleTimeoutSeconds: agent_wait) and, in the extension, the loop guard's instructions and turn
    limit. {"provider", "model", "models", "roles", "settings", "instructions", "steps"}."""
    found, model = selection(a)
    context = llm_context(a, found, model)
    unknown_window_note(a, found, model, context, "omp")
    entry = {"id": model, "name": f"{model} ({found['name']}, sandbox-ai)", "reasoning": False, "input": ["text"],
             "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}}
    if context:
        entry["contextWindow"] = context
    provider = {"name": f"{found['name']} (sandbox-ai)", "baseUrl": agent_url(found),
                "apiKey": placeholder_for(a, found), "api": "openai-completions", "models": [entry]}
    loop = loop_guard_of(a, found)
    wait = agent_wait(a, found, model)
    selector = f"{OMP_PROVIDER}/{model}"
    return {"provider": OMP_PROVIDER, "model": model, "models": {"providers": {OMP_PROVIDER: provider}},
            "roles": {role: selector for role in OMP_ROLES},
            "settings": {"providers.streamFirstEventTimeoutSeconds": wait, "providers.streamIdleTimeoutSeconds": wait}
            if wait else {},
            "instructions": loop_text(loop) if loop.get("instructions") else None, "steps": loop.get("steps")}


def vibe_llm(a):
    """Mistral Vibe's model for --llm: a provider VIBE_PROVIDER (the OpenAI Chat Completions API at the server's /v1 URL,
    the key from the variable VIBE_KEY_VARIABLE, which holds the placeholder: the proxy swaps it) and the model, with
    its context window when known, under the alias VIBE_PROVIDER - all as variables (vibe.environment: VIBE_PROVIDERS,
    VIBE_MODELS, VIBE_ACTIVE_MODEL; no file in the HOME) - and the waits of a server of your own (api_timeout and
    api_stream_idle_timeout, agent_wait). The loop guard's instructions go into the start's note (a skill; Vibe has no
    turn limit of its interactive runs). {"providers", "models", "alias", "waits", "key", "instructions", "steps"}."""
    found, model = selection(a)
    context = llm_context(a, found, model)
    unknown_window_note(a, found, model, context, "vibe")
    provider = {"name": VIBE_PROVIDER, "api_base": agent_url(found), "api_key_env_var": VIBE_KEY_VARIABLE,
                "api_style": "openai", "backend": "generic"}
    entry = {"name": model, "provider": VIBE_PROVIDER, "alias": VIBE_PROVIDER,
             **({"max_context_length": context} if context else {})}
    loop = loop_guard_of(a, found)
    wait = agent_wait(a, found, model)
    return {"providers": [provider], "models": [entry], "alias": VIBE_PROVIDER, "key": placeholder_for(a, found),
            "waits": {"VIBE_API_TIMEOUT": wait, "VIBE_API_STREAM_IDLE_TIMEOUT": wait} if wait else {},
            "instructions": loop_text(loop) if loop.get("instructions") else None, "steps": loop.get("steps")}
