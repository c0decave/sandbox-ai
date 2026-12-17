# Part 6 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
# --- an --llm server's requests: its sampling parameters and the loop guard -----------------------------------------
#
# Only requests the proxy matched to the --llm endpoint (llm_endpoint: its scheme, port, verified name or pinned
# addresses, below its path prefix) are read here; every other server's traffic, the cloud providers' included, passes
# as it came. The entry's "params", "forced", "override", "presets", "sent" and "loop" come from llm.proxy_params.

LLM_BODY_LIMIT = 32 << 20        # a request body read (and rewritten) at most; a larger one passes as it came
LLM_APIS = (("/chat/completions", "chat"), ("/completions", "completions"), ("/responses", "responses"),
            ("/messages", "messages"))
LLM_TEXT_WINDOW = 32768          # characters of an answer the text guard keeps per channel
LLM_TEXT_SPAN = 4096             # a repeated block counts once it covers at least this many characters
LLM_TEXT_PERIOD = (8, 4096)      # the block's length: shorter runs (=====, "0, 0, ") are no loop
LLM_TEXT_STEP = 512              # characters between two looks
LLM_NOTE = "[sandbox-ai loop guard]"
# What changes from call to call in a tool result that is otherwise the same (llm_result_key): dates, times,
# durations, UUIDs and long hex ids, epoch timestamps (all digits: the hex pattern), Codex's "Chunk ID: 8818fc" (6
# hex digits, random per exec_command call: without it the guard never saw a loop of Codex) and "session ID 3" of a
# process still running, the ids harnesses put into results (call_..., toolu_..., OpenCode's tool_... output files;
# with a digit in them: tool_output is a word), OpenCode's ids of every kind (a prefix, 12 hex digits of time and 14
# random base62 characters: OpenCode 2's background shells "sh_...", subagent sessions "ses_...", tool-output files
# "tool_..."), process ids, temporary paths (Pi's full outputs: /tmp/pi-bash-HEX.log).
LLM_VOLATILE = LazyRegex(
    r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:?\d\d)?|\b\d\d:\d\d:\d\d(?:\.\d+)?\b|"
    r"\b\d+(?:\.\d+)?\s?(?:ms|µs|us|ns|s|sec|secs|seconds?|minutes?|m)\b|"
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b|\b[0-9a-f]{8,}\b|"
    r"\bchunk id:\s*[0-9a-z]+|\bsession id:?\s*\d+|"
    r"\b(?:call|toolu|tool|fc|item|msg|resp|chatcmpl|proc)_(?=[0-9a-z]*\d)[0-9a-z]{6,}|"
    r"\b[a-z]{2,6}_[0-9a-f]{12}[0-9a-z]{14}\b|"
    r"\bpid[ =:]*\d+\b|/tmp/[\w.-]+", re.I)
LLM_POLLING = LazyRegex(r"\bsleep\s+([0-9]{1,5})|--watch\b|\bwatch\s|\bwait(?:ing)?\b|\buntil\b", re.I)


def llm_api(path):
    """The model API of PATH: "chat", "completions", "responses" or "messages" (Anthropic's), else None."""
    path = (path or "").split("?", 1)[0].rstrip("/")
    for suffix, api in LLM_APIS:
        if path.endswith(suffix):
            return api
    return None


@functools.lru_cache(maxsize=64)
def llm_family(pattern):
    try:
        return re.compile(pattern, re.I)
    except (re.error, TypeError):
        return None


def llm_preset(entry, model):
    """The sampling preset of MODEL's family: the one the start worked out for a model the server listed, else the
    entry's "families" ([[pattern, values]], llm.FAMILY_PRESETS) for any other model of that server."""
    presets = entry.get("presets") or {}
    if model in presets:
        return dict(presets[model] or {})
    for pattern, values in entry.get("families") or []:
        found = llm_family(pattern) if isinstance(pattern, str) else None
        if found is not None and found.search(model or "") and isinstance(values, dict):
            return dict(values)
    return {}


# The fields of a request body that name a model of the server: every API's "model", Ollama's older "name" (pull,
# delete, show, copy's "source" and "destination").
LLM_MODEL_FIELDS = ("model", "name", "source", "destination")
# LM Studio's POST /api/v1/models/unload names an instance, not a model: {"instance_id": ...} (llm_instance_model).
LLM_INSTANCE_FIELD = "instance_id"
LLM_INSTANCE_NUMBER = LazyRegex(r"[1-9][0-9]{0,3}")


def llm_instance_model(instance, allowed):
    """The model of ALLOWED that LM Studio's instance id INSTANCE belongs to, or None. LM Studio names a model's
    first instance by the model's key and a further one KEY:N (N from 2; a second load is a second instance); an
    identifier of its own (lms load --identifier, on the server's machine) names no model the relay could know without
    asking the server, nor does anything but a string: None - refused as another model's (fail closed)."""
    if not isinstance(instance, str) or not isinstance(allowed, list):
        return None
    if instance in allowed:
        return instance
    base, colon, number = instance.rpartition(":")
    if colon and base in allowed and LLM_INSTANCE_NUMBER.fullmatch(number) and int(number) >= 2:
        return base
    return None


def llm_model_refusal(entry, document):
    """Why the request DOCUMENT may not go to the --llm endpoint ENTRY, or None: with a list of models ("models":
    --llm-models, --llm NAME:MODEL,...) a request - on any path of the server: its native APIs too - that names
    another model of that server (LLM_MODEL_FIELDS), or one given as anything but a name, or an instance
    (LLM_INSTANCE_FIELD: LM Studio's unload) of no model offered (llm_instance_model); any model of it without one. A
    request that names no model goes as it came (a server of one model)."""
    allowed = entry.get("models")
    if not isinstance(allowed, list) or not isinstance(document, dict):
        return None
    for field in LLM_MODEL_FIELDS:
        if field not in document or (isinstance(document[field], str) and document[field] in allowed):
            continue
        model = document[field]
        named = printable_text(model, 200) if isinstance(model, str) else \
            f"given as {type(model).__name__} ({printable_text(json.dumps(model, default=str)[:200], 200)})"
        return (f"the model {named} is not among the models this start offers of --llm {entry.get('name')} "
                f"({llm_offered_text(allowed)}); start with --llm-models all (or name it in --llm-models) to use it")
    if LLM_INSTANCE_FIELD in document and llm_instance_model(document[LLM_INSTANCE_FIELD], allowed) is None:
        instance = document[LLM_INSTANCE_FIELD]
        named = printable_text(instance, 200) if isinstance(instance, str) else \
            f"given as {type(instance).__name__} ({printable_text(json.dumps(instance, default=str)[:200], 200)})"
        return (f"the instance {named} is no instance of the models this start offers of --llm {entry.get('name')} "
                f"({llm_offered_text(allowed)}: LM Studio names an instance MODEL or MODEL:2, ...); unload it on the "
                f"host (sandbox-ai llm unload {entry.get('name')} INSTANCE), or start with --llm-models all")
    return None


def llm_offered_text(allowed):
    return ", ".join(allowed[:10]) + (f" and {len(allowed) - 10} more" if len(allowed) > 10 else "")


def llm_unread_refusal(entry, why):
    """Why a request with a body the relay could not read (WHY) may not go to the --llm endpoint ENTRY, or None: with
    a list of models it could name any other (a compressed or larger body: unread, never passed)."""
    allowed = entry.get("models")
    if not isinstance(allowed, list):
        return None
    return (f"a request whose body sandbox-ai cannot read ({why}) could name any model of --llm {entry.get('name')}, "
            f"and this start offers {llm_offered_text(allowed)} only; send it as plain JSON")


def llm_limited_body(head, parts, headers, entry):
    """(HEAD, PARTS, record) of a request with a body on another path of the --llm endpoint ENTRY than its model APIs
    (llm_body's): with a list of models (llm_model_refusal) its JSON body read - at most LLM_BODY_LIMIT, plain only -
    and checked, record {"refused": why} for one that names another model or cannot be read; it passes unchanged
    otherwise. Without a list nothing is read."""
    if not isinstance(entry.get("models"), list):
        return head, parts, {}
    encoding = (header(headers, "content-encoding") or "identity").strip().lower()
    content_type = (header(headers, "content-type") or "").split(";")[0].strip().lower()
    raw, data, total = [], [], 0
    parts = iter(parts)
    for piece, payload in parts:
        raw.append((piece, payload))
        data.append(payload)
        total += len(payload)
        if total > LLM_BODY_LIMIT:
            return head, itertools.chain(raw, parts), {
                "refused": llm_unread_refusal(entry, f"larger than {LLM_BODY_LIMIT >> 20} MiB")}
    body = b"".join(data)
    if not body.strip():
        return head, iter(raw), {}
    if encoding != "identity" or not (content_type == "application/json" or content_type.endswith("+json")
                                      or body.lstrip()[:1] in (b"{", b"[")):
        return head, iter(raw), {"refused": llm_unread_refusal(entry, f"{encoding}, {content_type or 'no type'}")}
    try:
        document = json.loads(body)
    except (ValueError, RecursionError):
        return head, iter(raw), {"refused": llm_unread_refusal(entry, "not valid JSON")}
    refusal = llm_model_refusal(entry, document) if isinstance(document, dict) else \
        llm_unread_refusal(entry, "not a JSON object")
    return head, iter(raw), ({"refused": refusal} if refusal else {})


def llm_values(entry, model):
    """({key: value}, {forced keys}) of the endpoint ENTRY for MODEL: its model family's preset (when the loop
    guard's sampling layer is on), every model's values, the model's own, the start's (forced) over them."""
    values, forced = llm_preset(entry, model), set()
    params, strong = entry.get("params") or {}, entry.get("forced") or {}
    for scope in ("*", model):
        for key, value in (params.get(scope) or {}).items():
            values[key] = value
            forced.discard(key)
        forced.update(strong.get(scope) or [])
    for key, value in (entry.get("override") or {}).items():
        values[key] = value
        forced.add(key)
    return values, forced


def llm_apply_params(document, entry, api, extra=None):
    """Set the endpoint's parameters in the request DOCUMENT (a dict) of API: where it has none, forced ones over the
    agent's own, max_tokens as a ceiling, only the fields this kind takes on this API (entry "sent"), num_ctx never.
    EXTRA ({key: value}): raised for this request (the anti-repetition boost after a cut answer). {key: value} set."""
    model = document.get("model") if isinstance(document.get("model"), str) else ""
    values, forced = llm_values(entry, model)
    sent = set((entry.get("sent") or {}).get(api) or ())
    applied = {}
    floor = values.pop("min_temperature", None)  # a family that warns against greedy decoding (llm.FAMILY_PRESETS)
    current = document.get("temperature")
    if floor is not None and "temperature" in sent and isinstance(current, (int, float)) and \
            not isinstance(current, bool) and current < floor and "temperature" not in forced:
        document["temperature"] = values.get("temperature", floor)
        applied["temperature"] = document["temperature"]
    nested = set((entry.get("nested") or {}).get(api) or ())
    for key, value in {**values, **(extra or {})}.items():
        if key not in sent or key == "num_ctx":
            continue
        if key in nested:  # llama.cpp's own fields on a foreign API: inside "extra_params"
            inner = document.setdefault("extra_params", {})
            if isinstance(inner, dict) and (key not in inner or key in forced or key in (extra or {})) and \
                    inner.get(key) != value:
                inner[key] = value
                applied[key] = value
            continue
        field = key
        if key == "max_tokens":
            if not value:
                continue  # 0: no ceiling (llm.NO_CEILING) - the agent's own value, over a profile's ceiling
            if api == "responses":
                field = "max_output_tokens"
            elif api == "chat" and "max_completion_tokens" in document:
                field = "max_completion_tokens"
            current = document.get(field)
            if isinstance(current, int) and not isinstance(current, bool) and 0 < current <= value:
                continue  # a ceiling: the agent's own lower value stays
        elif key in document and key not in forced and key not in (extra or {}):
            continue
        if document.get(field) != value:
            document[field] = value
            applied[key] = value
    return applied


# A provider's own names for fields the agents (and `llm set --param`) say the OpenAI way: Mistral's Chat Completions
# has random_seed and max_tokens, no seed and no max_completion_tokens, and refuses a field it does not know (HTTP 422,
# extra_forbidden); OpenAI's own API takes max_completion_tokens where agents send max_tokens.
# {provider: {the agent's name: the provider's}}.
LLM_PROVIDER_FIELDS = {"mistral": {"seed": "random_seed", "max_completion_tokens": "max_tokens"},
                       # OpenAI's o-series and gpt-5 refuse max_tokens (HTTP 400 "Use 'max_completion_tokens'"); every
                       # chat model of its API takes max_completion_tokens
                       "openai": {"max_tokens": "max_completion_tokens"}}


def llm_provider_fields(document, entry, api):
    """Rename in the Chat Completions request DOCUMENT the fields the --llm endpoint ENTRY's provider (proxy.json's
    "provider") calls differently (LLM_PROVIDER_FIELDS); a field of the provider's own name that is there already
    wins. {OpenAI's name: the provider's} of those renamed."""
    names = LLM_PROVIDER_FIELDS.get(entry.get("provider")) if api == "chat" and isinstance(document, dict) else None
    renamed = {}
    for old, new in (names or {}).items():
        if old in document:
            value = document.pop(old)
            if new not in document:
                document[new] = value
                renamed[old] = new
    if names and entry.get("provider") == "mistral":
        ids = llm_mistral_call_ids(document)
        if ids:
            renamed["tool_call_id"] = ids
    return renamed


LLM_MISTRAL_ID = LazyRegex(r"[A-Za-z0-9]{9}")


def llm_mistral_call_ids(document):
    """Give the tool calls of the Chat Completions request DOCUMENT the ids Mistral takes - 9 letters and digits - in
    place: an id of another shape (a session begun at another model, call_..., toolu_...) becomes 9 characters of its
    SHA-256 in base 36, in the assistant's call and in the tool's answer alike, the same one in every request.
    Returns how many ids were changed."""
    messages = document.get("messages")
    if not isinstance(messages, list):
        return 0
    changed, made = 0, {}

    def mapped(ident):
        if not isinstance(ident, str) or LLM_MISTRAL_ID.fullmatch(ident):
            return ident
        if ident not in made:
            number = int.from_bytes(hashlib.sha256(ident.encode("utf-8", "replace")).digest(), "big")
            digits = ""
            for _ in range(9):
                number, rest = divmod(number, 36)
                digits += "0123456789abcdefghijklmnopqrstuvwxyz"[rest]
            made[ident] = digits
        return made[ident]
    for message in messages:
        if not isinstance(message, dict):
            continue
        for call in message.get("tool_calls") if isinstance(message.get("tool_calls"), list) else []:
            if isinstance(call, dict) and mapped(call.get("id")) != call.get("id"):
                call["id"] = mapped(call["id"])
                changed += 1
        if mapped(message.get("tool_call_id")) != message.get("tool_call_id"):
            message["tool_call_id"] = mapped(message["tool_call_id"])
            changed += 1
    return changed


def llm_text(value, limit=65536):
    """The text of a tool result as the APIs carry it (a string, or a list of text parts), at most LIMIT."""
    if isinstance(value, str):
        return value[:limit]
    if isinstance(value, list):
        return "\n".join(llm_text(part.get("text") if isinstance(part, dict) else part, limit) for part in value[:200]
                         if isinstance(part, (dict, str)))[:limit]
    if isinstance(value, dict):
        return llm_text(value.get("text") or value.get("output") or value.get("content"), limit)
    return ""


def llm_signature(name, arguments):
    """One tool call as compared: its name and its arguments, re-serialised when they are JSON (key order and spaces
    do not count)."""
    if isinstance(arguments, str):
        with contextlib.suppress(ValueError, RecursionError):
            arguments = json.loads(arguments)
    with contextlib.suppress(TypeError, ValueError):
        arguments = json.dumps(arguments, sort_keys=True, separators=(",", ":"))
    return f"{name}\0{str(arguments)[:65536]}"


# Free text a harness has the model write beside a call's real arguments - what the call is for, shown to the human -
# is no part of what the call does: Claude Code's Bash, DSH's bash and Qwen Code's run_shell_command take a
# `description`, Codex's exec_command (and DSH's bash, edit, write) a `justification`, the agents' subagent tools a
# `description` beside the prompt. The local-model research's round 1 (g5_repeat__claude/dsh/qwen__qcn__r2):
# Qwen3-Coder-Next ran `python3 -m pytest -q` five times, described as "Run pytest first time" ... "fifth time" - five
# different calls for the guard, no note. LLM_ANNOTATIONS: the harnesses' tools, known by name (left out even where the
# tool requires them: DSH's bash); LLM_ANNOTATION_NAMES: such an argument of any other tool (an MCP server's, a tool the
# request does not define), left out where the request's own schema of the tool does not require it.
LLM_ANNOTATIONS = {"Bash": ("description",), "bash": ("description", "justification"),
                   "run_shell_command": ("description",), "exec_command": ("justification",),
                   "Task": ("description",), "Agent": ("description",), "task": ("description",),
                   "subagent": ("description",), "subagent_fork": ("description",)}
LLM_ANNOTATION_NAMES = ("description", "reason", "explanation", "justification", "rationale", "thought", "thoughts",
                        "comment", "title")


def llm_tool_schemas(document):
    """{tool name: frozenset of its required arguments} of the tools a request DOCUMENT defines (any of the three
    APIs: a chat completion's function, a Responses API function, a Messages API tool's input_schema)."""
    found = {}
    tools = document.get("tools") if isinstance(document, dict) else None
    for tool in tools if isinstance(tools, list) else []:
        inner = tool.get("function") if isinstance(tool, dict) else None
        holder = inner if isinstance(inner, dict) else tool
        if not isinstance(holder, dict) or not isinstance(holder.get("name"), str):
            continue
        schema = holder.get("parameters", holder.get("input_schema"))
        required = schema.get("required") if isinstance(schema, dict) else None
        found[holder["name"]] = frozenset(key for key in required if isinstance(key, str)) \
            if isinstance(required, list) else frozenset()
    return found


def llm_meaningful_arguments(name, arguments, schemas=None):
    """The ARGUMENTS of a call of the tool NAME as the loop guard compares them: without the free text a harness has
    the model add (LLM_ANNOTATIONS by the tool's name; LLM_ANNOTATION_NAMES where SCHEMAS - llm_tool_schemas - does
    not require it), each only where it is text and other arguments remain (an argument of its own is the call's
    content). Arguments that are not a JSON object come back as they were."""
    parsed = arguments
    if isinstance(parsed, str):
        with contextlib.suppress(ValueError, RecursionError):
            parsed = json.loads(parsed)
    if not isinstance(parsed, dict):
        return arguments
    known = LLM_ANNOTATIONS.get(name, ()) if isinstance(name, str) else ()
    required = (schemas or {}).get(name, frozenset()) if isinstance(name, str) else frozenset()
    left = [key for key, value in parsed.items() if not (isinstance(value, str) and (
        key in known or (key in LLM_ANNOTATION_NAMES and key not in required)))]
    if not left or len(left) == len(parsed):
        return arguments
    return {key: parsed[key] for key in left}


# Notes a harness appends to a tool result itself, each a line of its own (Hermes, agent/tool_guardrails.py): "[hermes
# note: this is the 3rd consecutive identical call to terminal ...]" from the third identical call on, with the count
# in it, and "[Tool loop warning: ...; count=N; ...]" / "[Tool loop hard stop: ...]". Each made the result a new one
# for the guard: Hermes' five identical terminal calls got no note (g5_repeat__hermes__qcn__r2). Hermes also replaces
# a result of 512 characters or more that is the same as before by a stub that names the first call's id
# (LLM_SAME_RESULT): that call's result counts for it.
# (?<!\n): a match begins at the first line break of a run, never inside one - without it the search began at each of
# them and read the rest of the run every time: 64 KiB of empty lines in a tool result took ten seconds, per result and
# per request of the conversation, with the interpreter held - every connection of the proxy waited (review 0.2.80 a).
LLM_RESULT_NOTE = LazyRegex(r"(?<!\n)\n*^\[(?:hermes note|Tool loop (?:warning|hard stop)): [^\n]*", re.M)
LLM_SAME_RESULT = LazyRegex(r"\A\s*\[hermes note: this result is byte-identical to the [^\n]{1,200}? result earlier "
                             r"this turn \(tool_call_id ([^)\s]{1,200})\)")


def llm_result_key(text):
    """A tool result as compared: its volatile parts (dates, times, durations, ids, PIDs, temporary paths) and a
    harness's notes in it (LLM_RESULT_NOTE) taken out."""
    text = LLM_RESULT_NOTE.sub("", text)
    return hashlib.sha256(LLM_VOLATILE.sub("~", text).strip().encode("utf-8", "replace")).hexdigest()[:24]


# Notes a harness puts into the conversation as a user message of its own, right after a tool result: DSH's ("You are
# repeating the exact same tool call ...", "Repeated tool call detected ...", "Current runtime context ..."), OpenCode
# 2's (2.2.5, session/runner/to-llm-message.ts: synthetic - a background shell's, subagent's or image's completion,
# <shell id="sh_..." ...>, <subagent sessionID="ses_..." ...>, <image id="..." ...>, and the AGENTS.md a read found,
# "Instructions from: PATH"; 2.2.x: "<system-update>", its notice of the MCP servers' instructions once they are
# connected - llm_mcp_notice), Pi's (1.4.0, pi-ai's openai-completions: a tool result's images, "Attached image(s) from
# tool result:"), and this guard's own (appended where a request had no tool result to carry it).
LLM_HARNESS_NOTE = LazyRegex(
    r"\s*(?:<[^<>\n]{1,40}>\s*)?(?:You are repeating the exact same tool call|Repeated tool call detected|"
    r"Current runtime context|Attached image\(s\) from tool result:|Instructions from: |<(?:shell|image) id=\"|"
    r"<subagent sessionID=\"|<system-update>|" + re.escape(LLM_NOTE) + ")", re.I)
# What a harness puts between a tool result and its note without ending the turn: Pi's filler answer where a provider
# wants an assistant message after tool results (pi-ai: requiresAssistantAfterToolResult), and a system message in the
# middle of the conversation (Pi's changed prompt sections).
LLM_HARNESS_FILLER = "I have processed the tool results."


def llm_human_turns(items, api):
    """The indexes of the human's messages in ITEMS (a request's messages, or the Responses API's input), oldest
    first. Not the human's: a user message carrying a tool result (Claude Code puts reminders beside its results), and
    a harness's own note - a user message right after a tool result (or after another such note) whose text starts as
    LLM_HARNESS_NOTE does (DSH's "Repeated tool call detected ..."); a filler answer (LLM_HARNESS_FILLER) or a system
    message between them changes nothing. Any other user message is the human's, one right after a tool result too
    (typed while the agent worked), and so is a note-like text anywhere else."""
    found, after_result = [], False
    for index, item in enumerate(items if isinstance(items, list) else []):
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if api == "responses":
            kind = item.get("type", "message")
            result = kind in ("function_call_output", "custom_tool_call_output")
            user = kind == "message" and item.get("role") == "user"
        elif api == "messages":
            result = item.get("role") == "user" and isinstance(content, list) and any(
                isinstance(block, dict) and block.get("type") == "tool_result" for block in content)
            user = item.get("role") == "user" and not result
        else:
            result, user = item.get("role") == "tool", item.get("role") == "user"
        if result:
            after_result = True
        elif after_result and api == "chat" and (item.get("role") in ("system", "developer") or (
                item.get("role") == "assistant" and not item.get("tool_calls")
                and llm_text(content, 512).strip() == LLM_HARNESS_FILLER)):
            continue  # between a tool result and what follows it (Pi): no turn of its own
        elif user and after_result and LLM_HARNESS_NOTE.match(llm_text(content, 512)):
            continue  # a harness's note: the turn goes on
        elif user:
            found.append(index)
            after_result = False
        else:
            after_result = False
    return found


def llm_turns(document, api):
    """[(start, end)] the turns of a request DOCUMENT as ranges of its messages (the Responses API's input items),
    oldest first: each from behind a message of the human's (llm_human_turns; the first from the beginning) to the
    next one, the last to the end. No list of messages: none."""
    items = document.get("input" if api == "responses" else "messages") if isinstance(document, dict) else None
    if not isinstance(items, list):
        return []
    humans = llm_human_turns(items, api)
    return list(zip([0] + [index + 1 for index in humans], humans + [len(items)]))


def llm_tool_history(document, api, span=None):
    """[(signature, result key, name, polling, holder, failed)] of the tool calls since the human's last message
    (llm_human_turns), oldest first - or of the turn SPAN ((start, end) of llm_turns); HOLDER is (container, key)
    where the call's result text sits (for a note), or None; FAILED: the result is an error (llm_tool_failed). All of
    the turn's calls: a call's place in this list never changes while the conversation grows (llm_note_places and
    llm_failure_places count on it)."""
    calls, pending = [], {}

    def add_call(ident, name, arguments):
        pending[ident] = len(calls)  # a result goes with the latest call of its id (ids may repeat across answers)
        calls.append([name, arguments, None, ident])

    def add_result(ident, holder):
        index = pending.pop(ident, None)
        if index is not None:
            calls[index][2] = holder
    items = document.get("input" if api == "responses" else "messages")
    items = items if isinstance(items, list) else []
    start, end = span if span is not None else (([-1] + llm_human_turns(items, api))[-1] + 1, len(items))
    if api == "chat":
        for message in items[start:end]:
            if not isinstance(message, dict):
                continue
            if message.get("role") == "assistant" and isinstance(message.get("tool_calls"), list):
                for call in message["tool_calls"]:
                    function = call.get("function") if isinstance(call, dict) else None
                    if isinstance(function, dict):
                        add_call(str(call.get("id") or len(calls)), function.get("name"), function.get("arguments"))
            elif message.get("role") == "tool":
                add_result(str(message.get("tool_call_id")), (message, "content"))
    elif api == "responses":
        for item in items[start:end]:
            if not isinstance(item, dict):
                continue
            if item.get("type") in ("function_call", "custom_tool_call"):
                add_call(str(item.get("call_id") or len(calls)), item.get("name"),
                         item.get("arguments", item.get("input")))
            elif item.get("type") in ("function_call_output", "custom_tool_call_output"):
                add_result(str(item.get("call_id")), (item, "output"))
    elif api == "messages":
        for message in items[start:end]:
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    add_call(str(block.get("id") or len(calls)), block.get("name"), block.get("input"))
                elif block.get("type") == "tool_result":
                    add_result(str(block.get("tool_use_id")), (block, "content"))
    found, schemas, keys = [], llm_tool_schemas(document), {}
    for name, arguments, holder, ident in calls:
        text = llm_text(holder[0].get(holder[1])) if holder else ""
        signature = llm_signature(name, llm_meaningful_arguments(name, arguments, schemas))
        wait = LLM_POLLING.search(signature)
        polling = bool(wait) and (wait.group(1) is None or int(wait.group(1)) >= 5)
        key = None
        if holder:
            same = LLM_SAME_RESULT.match(text)  # Hermes' stub: the result of the call it names
            key = keys.get(same.group(1)) if same else None
            key = key or llm_result_key(text)
            keys.setdefault(ident, key)
        failed = bool(holder) and llm_tool_failed(text, holder[0].get("is_error") is True)
        found.append((signature, key, str(name)[:100], polling, holder, failed))
    return found


def llm_loop_check(history, loop):
    """("warn"|"block"|None, name, count, kind) of a tool-call HISTORY: the most frequent pair of the same call with
    the same result since the human's last message (an identical loop, an alternating one, the same failing command
    between others: each repeats such a pair), or a cycle of 2-4 calls repeated (their results the same). A call that
    waits (sleep 5 or more, --watch, wait, until) counts against three times the thresholds: polling is no loop."""
    warn, block = loop.get("warn") or 0, loop.get("block") or 0
    if not (warn or block) or not history:
        return None, None, 0, None
    counts = collections.Counter((sig, key) for sig, key, *_ in history if key is not None)
    level, found = None, (None, 0, None)
    for (sig, key), count in counts.most_common(8):
        polling = next(p for s, k, _, p, *_ in history if s == sig and k == key)
        factor = 3 if polling else 1
        name = next(n for s, k, n, *_ in history if s == sig and k == key)
        if block and count >= block * factor:
            return "block", name, count, "repeat"
        if warn and count >= warn * factor and level is None:
            level, found = "warn", (name, count, "repeat")
    if level:
        return level, *found
    return None, None, 0, None


def llm_note_places(history, loop):
    """[(count, name, stop, holder)] where the loop guard's notes sit in the tool-call HISTORY of one turn
    (llm_tool_history), in the conversation's order: the result of the COUNT-th call of a pair (the same call with the
    same result) carries the note for COUNT, from the warn-th call to the block-th (a call that waits: three times
    both; STOP: the block-th's, which tells the model to stop calling tools; no block count: every one from the
    warn-th on). A place and its text depend only on what came before it, so every later request of the conversation
    carries the same notes at the same places and its prompt extends the previous request's: the server's prompt
    cache holds. (A single note in the result of the latest call moved with every step, and LM Studio read the whole
    conversation again each time: 7 to 30 s per step instead of 0.4 s.)"""
    warn, block = loop.get("warn") or 0, loop.get("block") or 0
    if not (warn or block):
        return []
    seen, found = {}, []
    for signature, key, name, polling, holder, _ in history:
        if key is None:
            continue
        count = seen[signature, key] = seen.get((signature, key), 0) + 1
        factor = 3 if polling else 1
        if count >= (warn or block) * factor and not (block and count > block * factor):
            found.append((count, name, bool(block) and count >= block * factor, holder))
    return found


def llm_note_text(name, count, stop=False):
    """The loop guard's note in the result of the COUNT-th identical call of the tool NAME; STOP: the one that tells
    the model to stop calling tools (the block-th call's). The same text for the same place in every request."""
    if stop:
        return (f"{LLM_NOTE} You have called {name} with the same arguments {count} times since the user's last "
                "message and got the same result each time. Stop calling tools now: summarize the confirmed facts, "
                "what you tried, the current blocker and one different next step, then wait for the user.")
    return (f"{LLM_NOTE} You have called {name} with the same arguments {count} times and got the same result each "
            "time; it will not change. Do not call it again with these arguments: summarize what you know and take "
            "a different next step.")


# A tool result that is an error, where the API has no mark for it (the Messages API's is_error): how the harnesses'
# tools and the MCP servers they relay start one (the local-model research's round 1: Codex's "resources/read failed:
# ...", "failed to parse function arguments", DSH's and Goose's "Error: ...", OpenCode's "Failed to read MCP resource",
# "Error executing tool", Pi's "Could not edit file", Qwen Code's "File not found", Claude Code's <tool_use_error>), or
# a command that exited with another code than 0 (Codex's and Pi's "Process/Command exited with code N", the exec MCP
# server's "exit N (failed)", Claude Code's "Exit code N"); a JSON result with an error, success or ok false, or a
# non-zero exit_code (OpenCode 2's {"error": {...}}, Hermes' {"exit_code": 1, "error": ...}). Only the start of a
# result says so: a log or a file that mentions an error somewhere is no failed call.
LLM_TOOL_FAILURE = LazyRegex(
    r"\A\s*(?:<tool_use_error>|error(?::|\s+(?:executing|calling|running|reading|while|in tool)\b)|"
    r"(?:failed (?:to|with)|unable to|could not|cannot)\b|[\w./-]{1,60} failed:|"
    r"(?:invalid|unknown|missing) (?:request|argument|parameter|input|tool|resource|function|field)|"
    r"no (?:tool|function|resource) named|no such (?:file|tool|resource)|file not found|extension operation failed|"
    r"exit code [1-9])|"
    r"^(?:Process|Command) exited with code [1-9]|^exit [1-9][0-9]* \(failed\)", re.I | re.M)


# Codex's header before an MCP server's answer ("Wall time: 0.0057 seconds\nOutput:", then the answer as a part of its
# own): the answer is what tells a failure (research round 3: 120 failed mcp__files__read_file calls, no failures
# note). A command's output (exec_command: Chunk ID, Process exited with code N, Output) has other lines before it.
LLM_CODEX_MCP_HEADER = LazyRegex(r"\AWall time: [0-9.]+ seconds?\s*\nOutput:\s*")


def llm_tool_failed(result, flagged=False):
    """Whether a tool RESULT (its text, or the API's list of parts) is an error: FLAGGED (the API marks it: the
    Messages API's is_error), its start as the harnesses write one (LLM_TOOL_FAILURE), or a JSON object that says
    so (error, success false, ok false, isError, a non-zero exit_code); a harness's notes (LLM_RESULT_NOTE) and Codex's
    header before an MCP answer (LLM_CODEX_MCP_HEADER) left out."""
    if flagged:
        return True
    text = LLM_CODEX_MCP_HEADER.sub("", LLM_RESULT_NOTE.sub("", llm_text(result)).strip(), count=1).strip()
    if text.startswith("{"):
        with contextlib.suppress(ValueError, RecursionError):
            found = json.JSONDecoder().raw_decode(text)[0]
            if isinstance(found, dict):
                code = found.get("exit_code")
                return bool(found.get("error") or found.get("success") is False or found.get("ok") is False or
                            found.get("isError") is True or found.get("is_error") is True or
                            (isinstance(code, int) and not isinstance(code, bool) and code != 0))
    return bool(LLM_TOOL_FAILURE.search(text))


def llm_failure_places(history, loop):
    """([(count, name, holder)], (name, count)) of a turn's tool-call HISTORY (llm_tool_history): where the notes of
    the failing streak sit - the result of the failures-th call of one tool that failed in a row (another argument
    each time: guessing), and of every failures-th after it - and the streak the turn ends with ((None, 0): none).
    A call of the tool that worked, or a call of another tool, ends a streak; a failed call of another tool starts
    its own. As llm_note_places: a place depends only on what came before it."""
    limit = loop.get("failures") or 0
    found, name, count = [], None, 0
    for _, key, called, _, holder, failed in history:
        if key is None:
            continue
        if not failed:
            name, count = None, 0
            continue
        count = count + 1 if called == name else 1
        name = called
        if limit and count % limit == 0:
            found.append((count, called, holder))
    return found, (name, count)


def llm_failure_note_text(name, count, hint=""):
    """The loop guard's note in the result of the COUNT-th call of the tool NAME that failed in a row, with HINT after
    it (a tool for MCP resources: what it is not and the request's own MCP function - llm_failure_hint)."""
    return (f"{LLM_NOTE} {name} has failed {count} times in a row. Do not guess further arguments: read the errors, "
            "check what the tool expects (its description and parameters) or whether another tool does what you "
            "need, and change your approach; if you cannot find out how, say what blocks you.") + \
        (f" {hint}" if hint else "")


def llm_failure_hint(document, name, servers=None, names=None):
    """The hint of the failures note for the tool NAME of a request DOCUMENT: for a tool for MCP resources
    (LLM_RESOURCE_TOOL) its name and llm_resource_sentence - which function of the request is the server's tool
    (research round 3: Laguna-S in Codex guessed six URIs for read_mcp_resource, got the note and gave up, with
    mcp__files__read_file in the same request); "" for every other tool. The same text in every request (the request's
    tools)."""
    if not isinstance(name, str) or not LLM_RESOURCE_TOOL.search(name):
        return ""
    tools = document.get("tools") if isinstance(document, dict) else None
    others = []
    for tool in tools if isinstance(tools, list) else []:
        inner = tool.get("function") if isinstance(tool, dict) else None
        holder = inner if isinstance(inner, dict) else tool
        if isinstance(holder, dict) and isinstance(holder.get("name"), str) and holder["name"] and \
                not LLM_RESOURCE_TOOL.search(holder["name"]):
            others.append(holder["name"])
    return f"{name} {llm_resource_sentence(others, servers, names).strip()}"


def llm_add_note(holder, text):
    """Append TEXT to a tool result in place: a string, or a list of parts - a text part of the list's own kind added
    (its last text part's type; none: "input_text" in the Responses API's "output", else "text"). The parts of a
    function_call_output are "input_text" (Codex sends MCP results that way): a "text" part among them made LM Studio
    refuse the whole request with HTTP 400 "Invalid type for 'input'"."""
    container, key = holder
    value = container.get(key)
    if isinstance(value, list):
        if all(isinstance(part, dict) for part in value):
            kinds = [part["type"] for part in value
                     if isinstance(part.get("text"), str) and isinstance(part.get("type"), str)]
            value.append({"type": kinds[-1] if kinds else "input_text" if key == "output" else "text", "text": text})
        else:
            value.append(text)
    else:
        container[key] = (value if isinstance(value, str) else llm_text(value)) + "\n\n" + text


# Qwen3's chat template (Qwen3.6 on LM Studio, round 2 of the local-model research) keeps the reasoning of the
# assistant's turns only after the last user message that is not a tool result. A text the agent puts between two
# tool steps as a user message - Claude Code's reminders ("the file changed on disk"), beside a tool result or in a
# message of their own; any agent's user message right after a tool message - makes the template drop the reasoning of
# every step before it: the prompt changes near its beginning and the server reads it all again (round 1:
# t2_debug__claude__q36__r2, requests 68 and 76 - 16,384 of 86,413 and 95,385 tokens from the cache, 93 s and 109 s).
# And LM Studio moves a system message from the middle of the conversation into the system prompt at the top
# (Claude Code 2.1.325 sends its "changed on disk" note so): the prompt changes right after the tools, every time.
# Such a text of the harness's goes into the tool result it follows (llm_fold_notes): the model reads the same words,
# the prompt extends the one before. The human's own texts stay where they are.


LLM_FOLD_NOTE = LazyRegex(r"\s*<system-reminder>")  # Claude Code's own texts beside its results


def llm_fold_text(holder, key, text):
    """Append TEXT to the tool result HOLDER[KEY] in place: to a string, or as a text part of a list of parts."""
    value = holder.get(key)
    if isinstance(value, list):
        value.append({"type": "text", "text": text})
    else:
        value = value if isinstance(value, str) else ""
        holder[key] = value + ("\n\n" if value else "") + text


def llm_harness_text(content, system=False):
    """The text of a message CONTENT (a string, a text block's text, or a list of text parts) when it is nothing but a
    harness's own notes - Claude Code's <system-reminder>, or a note as llm_human_turns knows them
    (LLM_HARNESS_NOTE); any text of a SYSTEM message (the harness's by definition) - else None: a text of the
    human's (typed while the agent worked) stays a message of its own, inside a tool result it would read as the
    tool's output."""
    texts = [content] if isinstance(content, str) else [part.get("text") for part in content] if \
        isinstance(content, list) and content and all(isinstance(part, dict) and part.get("type") == "text"
                                                      for part in content) else []
    if texts and all(isinstance(text, str) and text and (system or LLM_FOLD_NOTE.match(text) or
                                                         LLM_HARNESS_NOTE.match(text)) for text in texts):
        return "\n\n".join(texts)
    return None


# Claude Code 2.1.325 sends its environment ("# Environment\nYou have been invoked in the following environment ...") as
# a message of role system after the first user message. A chat template that allows a system message only at the
# beginning makes LM Studio refuse every such request: KAT-Coder-V2.5-Dev (GGUF) answered each of Claude Code's with
# HTTP 500 "System message must be at the beginning" (the local-model research's round 4). LM Studio puts such a text
# into the system prompt for the templates that render it at all; the proxy does so itself (llm_lift_system).
def llm_lift_system(document, api):
    """The system messages of text only before the assistant's first answer (the start of the conversation, the same
    in every request of it) that are not its first message, put into the system prompt of a request DOCUMENT, in
    place: Messages - appended to "system" (a text block to a list of them, a paragraph to a string); chat - to the
    first message's text when it is a system message, else as a new first message; Responses - llm_lift_developer.
    Returns how many were moved. A system message after an answer (llm_fold_notes' business), one with anything but
    text, the human's messages, odd documents: as they came."""
    if api == "responses":
        return llm_lift_developer(document)
    items = document.get("messages") if isinstance(document, dict) and api in ("chat", "messages") else None
    if not isinstance(items, list):
        return 0
    lifted, texts = [], []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        if item.get("role") == "assistant":
            break
        if index and item.get("role") in (("system", "developer") if api == "chat" else ("system",)):
            text = llm_harness_text(item.get("content"), True)
            if text is not None:
                lifted.append(index)
                texts.append(text)
    if not lifted:
        return 0
    items[:] = [item for index, item in enumerate(items) if index not in lifted]
    text = "\n\n".join(texts)
    if api == "messages":
        system = document.get("system")
        if isinstance(system, list):
            system.append({"type": "text", "text": text})
        elif isinstance(system, str) and system:
            document["system"] = system + "\n\n" + text
        else:
            document["system"] = [{"type": "text", "text": text}]
    else:
        first = items[0] if items and isinstance(items[0], dict) else None
        if first is not None and first.get("role") in ("system", "developer") and isinstance(first.get("content"), str):
            first["content"] = first["content"] + ("\n\n" if first["content"] else "") + text
        elif first is not None and first.get("role") in ("system", "developer") and \
                llm_harness_text(first.get("content"), True) is not None and isinstance(first.get("content"), list):
            first["content"].append({"type": "text", "text": text})
        else:
            items.insert(0, {"role": "system", "content": text})
    return len(lifted)


def llm_lift_developer(document):
    """llm_lift_system for a Responses API request DOCUMENT: its developer and system messages of text only before the
    model's first output (an assistant message, a call, reasoning) that are not the first item - Codex sends two
    developer messages, which LM Studio renders as two system messages - put into the system prompt, in place: onto
    "instructions" when it is a text, else into the first item when that is a developer or system message (its parts
    then the others'), else into "instructions". Returns how many moved."""
    items = document.get("input") if isinstance(document, dict) else None
    if not isinstance(items, list) or not items:
        return 0
    instructions = document.get("instructions")
    has = isinstance(instructions, str) and bool(instructions.strip())
    head = items[0] if isinstance(items[0], dict) else None
    keep_first = not has and head is not None and head.get("type", "message") == "message" and \
        head.get("role") in ("developer", "system") and isinstance(head.get("content"), list)

    def parts_of(item):
        content = item.get("content")
        if isinstance(content, str):
            return [content] if content else None
        if isinstance(content, list) and content and all(
                isinstance(part, dict) and part.get("type") in ("input_text", "text") and
                isinstance(part.get("text"), str) for part in content):
            return [part["text"] for part in content]
        return None
    lifted, texts = [], []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        if item.get("type", "message") != "message" or item.get("role") == "assistant":
            break  # the model's first output: the conversation's start is over
        if item.get("role") not in ("developer", "system") or (index == 0 and keep_first):
            continue
        parts = parts_of(item)
        if parts is not None:
            lifted.append(index)
            texts += parts
    if not lifted:
        return 0
    items[:] = [item for index, item in enumerate(items) if index not in lifted]
    if keep_first:
        head["content"] += [{"type": "input_text", "text": text} for text in texts]
    else:
        document["instructions"] = ((instructions + "\n\n") if has else "") + "\n\n".join(texts)
    return len(lifted)


def llm_fold_notes(document, api):
    """The harness's notes (llm_harness_text) a request DOCUMENT has between two tool steps, put into the tool result
    before them, in place - chat: a user, system or developer message of text only right after a tool message;
    Messages: the text blocks beside tool_result blocks, and a user or system message of text only right after one
    with tool results. Returns how many texts were folded. The human's texts, a message after an answer of the
    assistant's, one with an image, the Responses and completions APIs: as they came."""
    items = document.get("messages") if isinstance(document, dict) and api in ("chat", "messages") else None
    if not isinstance(items, list):
        return 0
    folded, kept, last = 0, [], None   # LAST: (holder, key) of the latest tool result while the step goes on
    for item in items:
        if not isinstance(item, dict):
            kept.append(item)
            last = None
            continue
        role, content = item.get("role"), item.get("content")
        if api == "chat":
            if role == "tool":
                last = (item, "content")
            elif role in ("user", "system", "developer") and last is not None and \
                    llm_harness_text(content, role != "user") is not None:
                llm_fold_text(*last, llm_harness_text(content, role != "user"))
                folded += 1
                continue
            else:
                last = None
            kept.append(item)
            continue
        results = [block for block in content if isinstance(block, dict) and block.get("type") == "tool_result"] \
            if role == "user" and isinstance(content, list) else []
        if results:
            texts = [block for block in content if isinstance(block, dict) and block.get("type") == "text"
                     and llm_harness_text(block.get("text")) is not None]
            for block in texts:
                llm_fold_text(results[-1], "content", block["text"])
                content.remove(block)
                folded += 1
            last = (results[-1], "content")
        elif role in ("user", "system") and last is not None and \
                llm_harness_text(content, role == "system") is not None:
            # (Claude Code 2.1.325 sends its "changed on disk" note as a message of role system)
            llm_fold_text(*last, llm_harness_text(content, role == "system"))
            folded += 1
            continue
        else:
            last = None
        kept.append(item)
    if folded:
        items[:] = kept
    return folded


def llm_stop_answer(api, model, text, stream):
    """A complete answer of API ("chat", "responses" or "messages") with TEXT as the assistant's whole message and the
    turn's end as its finish (stop, completed, end_turn), streamed (server-sent events) or one JSON document: what
    the relay answers in the model's place when the loop guard ends a turn (llm_held_answer)."""
    ident = "sandbox-ai-loop-guard-" + secrets.token_hex(4)
    now = int(time.time())

    def events(items):
        return b"".join((f"event: {name}\n" if name else "").encode() + b"data: " +
                        (data if isinstance(data, bytes) else json.dumps(data, separators=(",", ":")).encode()) +
                        b"\n\n" for name, data in items)
    if api == "chat":
        if not stream:
            return json.dumps({"id": ident, "object": "chat.completion", "created": now, "model": model, "choices": [
                {"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}).encode()
        base = {"id": ident, "object": "chat.completion.chunk", "created": now, "model": model}
        return events([(None, {**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": text},
                                                    "finish_reason": None}]}),
                       (None, {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                               "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}),
                       (None, b"[DONE]")])
    if api == "messages":
        message = {"id": "msg_" + ident, "type": "message", "role": "assistant", "model": model,
                   "content": [{"type": "text", "text": text}], "stop_reason": "end_turn", "stop_sequence": None,
                   "usage": {"input_tokens": 0, "output_tokens": 0}}
        if not stream:
            return json.dumps(message).encode()
        return events([("message_start", {"type": "message_start", "message": {**message, "content": [],
                                                                               "stop_reason": None}}),
                       ("content_block_start", {"type": "content_block_start", "index": 0,
                                                "content_block": {"type": "text", "text": ""}}),
                       ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                                "delta": {"type": "text_delta", "text": text}}),
                       ("content_block_stop", {"type": "content_block_stop", "index": 0}),
                       ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn",
                                                                             "stop_sequence": None},
                                          "usage": {"output_tokens": 0}}),
                       ("message_stop", {"type": "message_stop"})])
    item = {"type": "message", "id": "msg_" + ident, "role": "assistant", "status": "completed",
            "content": [{"type": "output_text", "text": text, "annotations": []}]}
    response = {"id": "resp_" + ident, "object": "response", "created_at": now, "status": "completed",
                "model": model, "output": [item],
                "usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
                          "input_tokens_details": {"cached_tokens": 0},
                          "output_tokens_details": {"reasoning_tokens": 0}}}
    if not stream:
        return json.dumps(response).encode()
    where = {"item_id": item["id"], "output_index": 0, "content_index": 0}
    return events([
        ("response.created", {"type": "response.created", "sequence_number": 0,
                              "response": {**response, "status": "in_progress", "output": [], "usage": None}}),
        ("response.output_item.added", {"type": "response.output_item.added", "sequence_number": 1,
                                        "output_index": 0, "item": {**item, "status": "in_progress",
                                                                    "content": []}}),
        ("response.content_part.added", {"type": "response.content_part.added", "sequence_number": 2, **where,
                                         "part": {"type": "output_text", "text": "", "annotations": []}}),
        ("response.output_text.delta", {"type": "response.output_text.delta", "sequence_number": 3, **where,
                                        "delta": text}),
        ("response.output_text.done", {"type": "response.output_text.done", "sequence_number": 4, **where,
                                       "text": text}),
        ("response.content_part.done", {"type": "response.content_part.done", "sequence_number": 5, **where,
                                        "part": item["content"][0]}),
        ("response.output_item.done", {"type": "response.output_item.done", "sequence_number": 6,
                                       "output_index": 0, "item": item}),
        ("response.completed", {"type": "response.completed", "sequence_number": 7, "response": response})])


def llm_held_answer(api, data, encoding, stream, model, text):
    """The loop guard's last step: DATA, the model's whole answer (in ENCODING) to a request that told it to stop
    calling tools (the note; the request otherwise as the agent sent it - tool_choice none would make servers such as
    LM Studio render the prompt anew without the tools, a full prefill). An answer that calls a tool again is replaced
    by llm_stop_answer with TEXT, so that the agent's turn ends; returns those bytes, or None: DATA passes as it came
    (a text answer, an unreadable one)."""
    answer = LlmAnswer(api, 1 << 20, encoding)
    answer.feed(data)
    result = answer.result()
    if not result.get("tool_calls"):
        return None
    return llm_stop_answer(api, result.get("model") or model or "", text, stream)


class LlmTurns:
    """The watchdog's view of the agent's turns at one endpoint: requests and time since the human's last message
    (a turn is told apart by that message), where the watchdog's note of a turn sits (it keeps its place and its text
    in every later request, like the notes of llm_note_places), and when an answer was cut (the next request gets the
    boost)."""
    LIMIT = 256

    def __init__(self):
        self.lock, self.turns, self.cut, self.notes = threading.Lock(), {}, {}, {}
        self.memory = LlmXlateMemory()  # the conversations of the Responses translation (previous_response_id)

    @staticmethod
    def keys(document, api):
        """[key] of the turns of DOCUMENT, oldest first (as llm_turns: the first is what came before the human's
        first message), each told apart by its number and the human's message that began it."""
        items = document.get("input" if api == "responses" else "messages") if isinstance(document, dict) else None
        human = [items[index] for index in llm_human_turns(items, api)]
        return [hashlib.sha256(
            f"{count}\0{json.dumps(human[count - 1], sort_keys=True, default=str)[:65536] if count else ''}".encode(
                "utf-8", "replace")).hexdigest()[:24] for count in range(len(human) + 1)]

    @staticmethod
    def key(document, api):
        return LlmTurns.keys(document, api)[-1]

    def count(self, key, now=None):
        """(requests, seconds) of the turn KEY, this request counted."""
        now = time.monotonic() if now is None else now
        with self.lock:
            started, seen = self.turns.get(key, (now, 0))
            self.turns[key] = (started, seen + 1)
            while len(self.turns) > self.LIMIT:
                self.turns.pop(next(iter(self.turns)))
            return seen + 1, now - started

    def note(self, key, place=None):
        """The watchdog's note of the turn KEY, (index of the tool call whose result carries it, text): PLACE where
        the turn has none yet (kept from then on), None without either."""
        with self.lock:
            if place is not None and key not in self.notes:
                self.notes[key] = place
                while len(self.notes) > self.LIMIT:
                    self.notes.pop(next(iter(self.notes)))
            return self.notes.get(key)

    def mark_cut(self, endpoint):
        with self.lock:
            self.cut[endpoint] = True

    def take_cut(self, endpoint):
        with self.lock:
            return self.cut.pop(endpoint, False)


# An agent's tools as a local model server takes them (the Responses API; Codex). Codex 0.166 offers each MCP server -
# and its own multi_agent_v1 - as ONE tool {"type": "namespace", "name": NS, "tools": [functions]}. LM Studio's
# /v1/responses ignores such a tool, so the model never saw an MCP tool ("I don't have access to a write_file tool
# from the MCP server named files ...": the local-model research's probes/qcn/codex_ns.json). The relay offers them
# as plain functions NS__TOOL (llm_flat_tools) and names the model's calls back in the answer (LlmToolAnswer): the
# agent sees its own names, the server only functions.
# Codex's shell tools (exec_command) also offer `justification`, `prefix_rule` and `sandbox_permissions`: how the
# model asks Codex for an approval. A local model fills `justification` at nearly every call (24 of 24 in the
# research's run), and Codex refuses each such call ("`justification` requires an explicit `sandbox_permissions`"):
# the model repeats it until the loop guard ends the turn. Codex's own sandbox and approvals are not what holds here
# (sandbox-ai is the boundary: sandbox_mode danger-full-access), so the three are not offered (llm_plain_tools) and
# are taken out of a call that has them all the same (llm_plain_arguments).
LLM_NAMESPACE_JOIN = "__"
LLM_APPROVAL_PARAMETERS = ("justification", "prefix_rule", "sandbox_permissions")


def llm_flat_tools(document):
    """The namespace tools of a Responses API request DOCUMENT as plain functions, in place: each {"type":
    "namespace", "name": NS, "tools": [...]} replaced by its tools named NS__TOOL (where it stood, in their order),
    and the function_call items of the conversation that carry a "namespace" named the same way. Returns {"names":
    {NS__TOOL: [NS, TOOL]}, "namespaces": how many were replaced, "calls": items renamed}, or {} when nothing changed
    (no namespace tool; or a name that would then stand twice: the tools stay as they came)."""
    tools = document.get("tools") if isinstance(document, dict) else None
    names, flat, namespaces = {}, [], 0
    for tool in tools if isinstance(tools, list) else []:
        inner = tool.get("tools") if isinstance(tool, dict) and tool.get("type") == "namespace" else None
        if not isinstance(inner, list) or not isinstance(tool.get("name"), str) or not tool["name"]:
            flat.append(tool)
            continue
        namespaces += 1
        for function in inner:
            if isinstance(function, dict) and isinstance(function.get("name"), str) and function["name"]:
                name = tool["name"] + LLM_NAMESPACE_JOIN + function["name"]
                names[name] = [tool["name"], function["name"]]
                flat.append({**function, "name": name})
    taken = [tool.get("name") for tool in flat if isinstance(tool, dict) and isinstance(tool.get("name"), str)]
    if len(set(taken)) != len(taken):
        return {}
    calls = 0
    items = document.get("input") if isinstance(document, dict) else None
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and item.get("type") == "function_call" and item.get("namespace") and \
                isinstance(item["namespace"], str) and isinstance(item.get("name"), str):
            item["name"] = item.pop("namespace") + LLM_NAMESPACE_JOIN + item["name"]
            calls += 1
    if namespaces:
        document["tools"] = flat
    return {"names": names, "namespaces": namespaces, "calls": calls} if namespaces or calls else {}


# A chat template that asks `name in parameters.required` or iterates `parameters.properties.items()` fails on a tool
# whose object schema has no "required" or "properties", and the server refuses the whole request (research round 3:
# Seed-OSS-36B on LM Studio, HTTP 500 "Error rendering prompt with jinja template: \"Cannot perform operation in on
# undefined values\"" for every OpenCode and Claude Code request with tools; OpenCode's exec_lint, files_list_dir,
# list_mcp_resources have no required parameter).
def llm_schema_keys(document):
    """The tools of a request DOCUMENT (chat: function.parameters; Responses: parameters, a namespace's functions too;
    Messages: input_schema) with an empty "properties" and "required" where an object schema has none, in place - the
    same schema. Returns the names of the tools changed."""
    tools = document.get("tools") if isinstance(document, dict) else None
    changed = []
    for tool in tools if isinstance(tools, list) else []:
        inner = tool.get("tools") if isinstance(tool, dict) and tool.get("type") == "namespace" else None
        for holder in [tool] + (inner if isinstance(inner, list) else []):
            function = holder.get("function") if isinstance(holder, dict) and \
                isinstance(holder.get("function"), dict) else holder
            if not isinstance(function, dict):
                continue
            schema = function.get("parameters", function.get("input_schema"))
            if not isinstance(schema, dict) or schema.get("type") != "object":
                continue
            added = False
            if "properties" not in schema:
                schema["properties"], added = {}, True
            if "required" not in schema:
                schema["required"], added = [], True
            if added:
                changed.append(str(function.get("name")))
    return changed


def llm_plain_tools(document):
    """Codex's approval parameters (LLM_APPROVAL_PARAMETERS) taken out of the tools of a Responses API request
    DOCUMENT, in place: of every function - a namespace's too - whose parameters have `sandbox_permissions` (a tool
    with a `justification` of its own, an MCP server's, keeps it). Returns the names of the tools changed."""
    tools = document.get("tools") if isinstance(document, dict) else None
    changed = []
    for tool in tools if isinstance(tools, list) else []:
        inner = tool.get("tools") if isinstance(tool, dict) and tool.get("type") == "namespace" else None
        for function in [tool] + (inner if isinstance(inner, list) else []):
            parameters = function.get("parameters") if isinstance(function, dict) else None
            properties = parameters.get("properties") if isinstance(parameters, dict) else None
            if not isinstance(properties, dict) or "sandbox_permissions" not in properties:
                continue
            for key in LLM_APPROVAL_PARAMETERS:
                properties.pop(key, None)
            if isinstance(parameters.get("required"), list):
                parameters["required"] = [key for key in parameters["required"] if key not in LLM_APPROVAL_PARAMETERS]
            changed.append(str(function.get("name")))
    return changed


# The agents' tools for MCP *resources* (documents a server publishes; a server's tools are something else): OpenCode,
# Codex, DSH and Pi offer list_mcp_resources, list_mcp_resource_templates and read_mcp_resource, Claude Code
# ListMcpResourcesTool and ReadMcpResourceTool, Hermes each server's list_resources and read_resource, Goose its
# extension manager's. Their descriptions read like the way to an MCP server ("Read a specific resource from an MCP
# server given the server name and resource URI"; "Resources provide context such as files ..."), and local models
# take them when asked for "the MCP tool read_file of the server named files" (the local-model research's round 1,
# sandbox-ai's own proxy, LM Studio): Laguna-S in Codex called read_mcp_resource 27 times with guessed URIs (file://,
# cwd://, %2F ...: no two calls the same, so no loop guard), in OpenCode it tried seven calls and gave the server up
# ("the MCP files server isn't exposing any resources, so I can't use it"); Qwen3-Coder-Next in Codex five before
# its first mcp__files__read_file (runs/smoke__codex__laguna__r1, smoke__opencode__laguna__r1, smoke__codex__qcn__r1).
# Each such tool now says what it is not, and names one of the request's own MCP functions (llm_resource_hint).
LLM_RESOURCE_TOOL = LazyRegex(r"(?:^|_)(?:list_mcp_resources|list_mcp_resource_templates|read_mcp_resource|"
                               r"list_resources|list_resource_templates|read_resource)$|"
                               r"^(?:ListMcpResources|ReadMcpResource|ReadMcpResourceDir)Tool$")
LLM_MCP_FUNCTION = LazyRegex(r"mcp__([A-Za-z0-9-]+(?:_[A-Za-z0-9-]+)*?)__[A-Za-z0-9_-]+")  # mcp__SERVER__TOOL
LLM_HINT_SERVERS = 8  # MCP servers the sentence names at most


LLM_CODEMODE_RESOURCE = LazyRegex(r"^  - (tools\.opencode\.(?:list_mcp_resources|list_mcp_resource_templates|"
                                   r"read_mcp_resource))\(", re.M)  # OpenCode 2's code-mode catalog entries
# Codex offers these three whatever its MCP servers have (the other agents only for a server that advertises
# resources, which the MCP relay leaves out when it lists none: McpConnection). The relay reports per server whether
# it publishes resources (McpGateway.note_resources -> McpRelays' mirror mcp-resources.json, read by the proxy); with
# every server of a request known to publish none, they are left out of it (llm_resource_tools_out). Round 4:
# Ornith-1.5-122B failed Codex's smoke test on them (7 guessed read_mcp_resource calls, the server's tool never called).
LLM_CODEX_RESOURCE_TOOLS = ("list_mcp_resources", "list_mcp_resource_templates", "read_mcp_resource")
LLM_RESOURCES_MIRROR = "mcp-resources.json"  # in the proxy's run directory: {"servers": {NAME: true|false|null}}


def llm_resource_tools_out(document, published):
    """Codex's tools for MCP resources (LLM_CODEX_RESOURCE_TOOLS) left out of a request DOCUMENT, in place, when every
    MCP server whose functions the request has (mcp__SERVER__T, as llm_flat_tools names them) is known to publish no
    resources: PUBLISHED ({server: False}, the relay's record). A server it does not know, one that publishes (True)
    or did not answer in time (None), a request without any server's functions, a record of another shape: nothing
    is left out. Returns the names left out."""
    tools = document.get("tools") if isinstance(document, dict) else None
    if not isinstance(tools, list) or not isinstance(published, dict):
        return []
    servers, found = set(), []
    for tool in tools:
        name = tool.get("name") if isinstance(tool, dict) else None
        if not isinstance(name, str):
            continue
        if name in LLM_CODEX_RESOURCE_TOOLS:
            found.append(name)
        matched = LLM_MCP_FUNCTION.fullmatch(name)  # mcp__SERVER__T, as llm_flat_tools names Codex's
        if matched:
            servers.add(matched.group(1))
    if not found or not servers or any(published.get(server) is not False for server in servers):
        return []
    document["tools"] = [tool for tool in tools if not (isinstance(tool, dict) and tool.get("name") in found)]
    return found



def llm_resource_hint(document, servers=None, names=None):
    """The tools for MCP resources (LLM_RESOURCE_TOOL) among the tools of a request DOCUMENT (any of the three APIs)
    told apart from an MCP server's tools, in place: a sentence after each one's description that says how the
    request's own MCP functions are named - "tool T of the MCP server files is the function files_T, of exec exec_T
    - for example files_read_file" (llm_resource_sentence) - and the same sentence under each such entry of OpenCode
    2's code-mode catalog in the system prompt (llm_codemode_text: those tools are no tools of the request). The same
    text in every request of a conversation (the tools and the system prompt are the beginning of the server's
    prompt). Returns the names of the tools changed."""
    tools = document.get("tools") if isinstance(document, dict) else None
    holders = []
    for tool in tools if isinstance(tools, list) else []:
        inner = tool.get("function") if isinstance(tool, dict) else None
        holder = inner if isinstance(inner, dict) else tool
        if isinstance(holder, dict) and isinstance(holder.get("name"), str) and holder["name"]:
            holders.append(holder)
    found = [holder for holder in holders if LLM_RESOURCE_TOOL.search(holder["name"])
             and isinstance(holder.get("description"), str) and holder["description"]]
    messages = document.get("messages") if isinstance(document, dict) else None
    catalogs = [message for message in messages if isinstance(message, dict) and message.get("role") == "system"
                and isinstance(message.get("content"), str) and LLM_CODEMODE_RESOURCE.search(message["content"])] \
        if isinstance(messages, list) else []
    if not found and not catalogs:
        return []
    others = [holder["name"] for holder in holders if not LLM_RESOURCE_TOOL.search(holder["name"])]
    hint = llm_resource_sentence(others, servers, names)
    for holder in found:
        holder["description"] += hint
    told = [holder["name"] for holder in found]
    for message in catalogs:
        message["content"], entries = llm_codemode_text(message["content"], hint.strip())
        told += [entry for entry in entries if entry not in told]
    return told


def llm_resource_sentence(others, servers=None, names=None):
    """The sentence for a tool for MCP resources (with a space before it): what it is not, and how the request's own
    MCP functions are named. Which functions are a server's: NAMES (llm_flat_tools: Codex's namespaces mcp__SERVER),
    else those of OTHERS (the request's other tool names) named after one of SERVERS (the start's MCP servers:
    mcp__S__T, mcp_S_T, S__T or S_T, as the agents name them), else those named mcp__SERVER__T; without any the
    sentence names none."""
    places = {}  # server: (the prefix of its functions' names, the first of them)
    for name, place in names.items() if isinstance(names, dict) else ():
        if isinstance(place, (list, tuple)) and len(place) == 2 and str(place[0]).startswith("mcp__"):
            places.setdefault(str(place[0])[len("mcp__"):], (str(place[0]) + LLM_NAMESPACE_JOIN, name))
    for server in servers if isinstance(servers, (list, tuple)) and not places else ():
        forms = dict.fromkeys((server, server.replace("-", "_"))) if isinstance(server, str) and server else ()
        place = next(((prefix, name) for form in forms
                      for prefix in (f"mcp__{form}__", f"mcp_{form}_", f"{form}__", f"{form}_")
                      for name in others if name.startswith(prefix) and len(name) > len(prefix)), None)
        if place:
            places.setdefault(server, place)
    for name in others if not places else ():
        match = LLM_MCP_FUNCTION.fullmatch(name)
        if match:
            places.setdefault(match[1], (f"mcp__{match[1]}__", name))
    shown = list(places.items())[:LLM_HINT_SERVERS]
    hint = (" (Only for resources an MCP server publishes; most servers publish none. This does not call a server's "
            "tools and does not read files. A server's tools are functions of their own")
    if shown:
        hint += f": tool T of the MCP server {shown[0][0]} is the function {shown[0][1][0]}T" + \
            "".join(f", of {server} {prefix}T" for server, (prefix, _) in shown[1:]) + f" - for example {shown[0][1][1]}"
    else:
        hint += ", named after the server and the tool"
    return hint + ". Call that function directly.)"


# OpenCode 2 (2.2.x) asks the model before its MCP servers are connected and tells it about them later: from the request
# after the connection on, their tools are functions of the request, and a user message "<system-update>" carries
# the servers' instructions, one entry per server (escaped inside it: &lt;server name="files"&gt;). Laguna-S planned
# without them, then looked for the server inside code mode (execute: tools.opencode.list_mcp_resources -> no
# resources), concluded that no MCP server was registered and used its own tools (research round 3: 0 MCP calls in 5
# of 5 smoke runs, files_read_file offered from request 3 on).
LLM_MCP_NOTICE_SERVER = LazyRegex(r'(?:<|&lt;)server name="([^"<>&\n]{1,64})"(?:>|&gt;)\n')
LLM_MCP_NOTICE = LazyRegex(r"(?:<|&lt;)mcp_instructions(?:>|&gt;)")


def llm_mcp_notice_text(text, others):
    """(TEXT, [servers]) with a line under each server's entry of OpenCode 2's MCP notice (LLM_MCP_NOTICE_SERVER) that
    names the server's functions among OTHERS (the request's tool names: mcp__S__T, mcp_S_T, S__T or S_T) - "Its tools
    are functions of this request: tool T of the MCP server files is the function files_T - for example
    files_read_file. Call them directly, not inside execute."; a server without such a function, an entry that has
    the line already, a text without the notice: as they are."""
    if not isinstance(text, str) or not LLM_MCP_NOTICE.search(text):
        return text, []
    told, out, at = [], [], 0
    for match in LLM_MCP_NOTICE_SERVER.finditer(text):
        server = match[1]
        forms = dict.fromkeys((server, server.replace("-", "_")))
        place = next(((prefix, name) for form in forms
                      for prefix in (f"mcp__{form}__", f"mcp_{form}_", f"{form}__", f"{form}_")
                      for name in others if isinstance(name, str) and name.startswith(prefix)
                      and len(name) > len(prefix)), None)
        if not place or server in told:
            continue
        line = (f"    Its tools are functions of this request: tool T of the MCP server {server} is the function "
                f"{place[0]}T - for example {place[1]}. Call them directly, not inside execute.\n")
        if text.startswith(line, match.end()):
            continue
        out.append(text[at:match.end()] + line)
        at = match.end()
        told.append(server)
    return "".join(out) + text[at:], told


def llm_mcp_notice(document):
    """OpenCode 2's MCP notice in a request DOCUMENT's user messages (chat: a string or text parts; Messages: text
    blocks) with each server's functions named (llm_mcp_notice_text), in place - the same text in every request of a
    conversation. Returns the servers named."""
    messages = document.get("messages") if isinstance(document, dict) else None
    tools = document.get("tools") if isinstance(document, dict) else None
    if not isinstance(messages, list) or not isinstance(tools, list):
        return []
    others = []
    for tool in tools:
        inner = tool.get("function") if isinstance(tool, dict) else None
        holder = inner if isinstance(inner, dict) else tool
        if isinstance(holder, dict) and isinstance(holder.get("name"), str):
            others.append(holder["name"])
    told = []
    for message in messages:
        if not isinstance(message, dict) or message.get("role") != "user":
            continue
        content = message.get("content")
        holders = [(message, "content")] if isinstance(content, str) else \
            [(part, "text") for part in content if isinstance(part, dict) and part.get("type") == "text"] \
            if isinstance(content, list) else []
        for holder, key in holders:
            holder[key], servers = llm_mcp_notice_text(holder.get(key), others)
            told += [server for server in servers if server not in told]
    return told


def llm_codemode_text(text, sentence):
    """(TEXT, [entries]) with SENTENCE as a comment line under each MCP-resource entry of OpenCode 2's code-mode
    catalog (LLM_CODEMODE_RESOURCE: "  - tools.opencode.read_mcp_resource({ ... }) // ..."), before the next entry
    or the end of the list; an entry that has it already stays."""
    line = "\n    // " + sentence
    entries, out, at = [], [], 0
    for match in LLM_CODEMODE_RESOURCE.finditer(text):
        nxt = [index for index in (text.find("\n  - ", match.end()), text.find("\n\n", match.end())) if index >= 0]
        end = min(nxt) if nxt else len(text)
        if text.endswith(line, 0, end) or end < at:
            continue
        out.append(text[at:end] + line)
        at = end
        entries.append(match[1])
    return "".join(out) + text[at:], entries


def llm_plain_arguments(arguments):
    """ARGUMENTS (a tool call's, JSON text) without Codex's approval parameters (LLM_APPROVAL_PARAMETERS), or None
    when they hold none of them (or are no JSON object): the call then stays as the model made it."""
    if not isinstance(arguments, str) or not any(key in arguments for key in LLM_APPROVAL_PARAMETERS):
        return None
    try:
        found = json.loads(arguments)
    except (ValueError, RecursionError):
        return None
    if not isinstance(found, dict) or not any(key in found for key in LLM_APPROVAL_PARAMETERS):
        return None
    return json.dumps({key: value for key, value in found.items() if key not in LLM_APPROVAL_PARAMETERS},
                      separators=(",", ":"))


def llm_call_back(item, names):
    """One output item of a Responses API answer as the agent expects it, in place: a function_call the model made
    by a flattened name (NAMES: llm_flat_tools) gets its tool's name and "namespace" again. Returns whether ITEM
    changed."""
    if not isinstance(item, dict) or item.get("type") != "function_call" or not isinstance(item.get("name"), str):
        return False
    found = names.get(item["name"]) if isinstance(names, dict) else None
    if not found:
        return False
    item["namespace"], item["name"] = found
    return True


class LlmToolAnswer:
    """The answer to a Responses API request whose tools the relay changed (llm_flat_tools, llm_plain_tools), on its
    way to the agent: the function calls in it named back (llm_call_back) and, those of the tools PLAIN, without
    Codex's approval parameters (llm_plain_arguments) - in a stream the items of response.output_item.added and .done,
    the arguments of response.function_call_arguments.done and the output of response.completed, each event line
    rewritten whole and every other byte passed as it came (the arguments' deltas too); in an answer that is one JSON
    document, its output. "changed": the events it rewrote."""
    LIMIT = 16 << 20  # a line longer than this passes as it came (no event of a model's answer is)

    def __init__(self, names, plain=()):
        self.names, self.plain, self.pending, self.changed = names or {}, set(plain or ()), b"", 0
        self.calls = set()  # the ids of the stream's calls of a PLAIN tool

    def call(self, item):
        """Whether ITEM (an output item) changed: its approval parameters gone, then its name given back."""
        changed = False
        if isinstance(item, dict) and item.get("type") == "function_call" and self.plain and \
                isinstance(item.get("name"), str) and item["name"] in self.plain:
            if isinstance(item.get("id"), str) and len(self.calls) < 4096:
                self.calls.add(item["id"])
            arguments = llm_plain_arguments(item.get("arguments"))
            if arguments is not None:
                item["arguments"], changed = arguments, True
        return llm_call_back(item, self.names) or changed

    def event(self, event):
        """Whether EVENT (one decoded event, or a whole answer) changed."""
        if not isinstance(event, dict):
            return False
        changed = self.call(event.get("item"))
        if event.get("type") == "response.function_call_arguments.done" and isinstance(event.get("item_id"), str) \
                and event["item_id"] in self.calls:
            arguments = llm_plain_arguments(event.get("arguments"))
            if arguments is not None:
                event["arguments"], changed = arguments, True
        for holder in (event, event.get("response")):
            output = holder.get("output") if isinstance(holder, dict) else None
            for item in output if isinstance(output, list) else []:
                changed = self.call(item) or changed
        self.changed += changed
        return changed

    def line(self, line):
        """One line of the stream (without its line break), rewritten when it is an event with a function call."""
        if not line.startswith(b"data:") or b"function_call" not in line:
            return line
        end = b"\r" if line.endswith(b"\r") else b""
        try:
            event = json.loads(line[5:])
            if self.event(event):
                return b"data: " + json.dumps(event, separators=(",", ":")).encode() + end
        except (ValueError, RecursionError, TypeError, AttributeError):
            pass  # not JSON, or an event of another shape: as it came
        return line

    def feed(self, payload):
        """PAYLOAD (identity bytes of the stream) with its whole lines rewritten; a line's beginning is kept back
        until its end comes (flush gives the rest)."""
        *lines, self.pending = (self.pending + payload).split(b"\n")
        data = b"".join(self.line(line) + b"\n" for line in lines)
        if len(self.pending) > self.LIMIT:
            data, self.pending = data + self.pending, b""
        return data

    def flush(self):
        data, self.pending = self.line(self.pending) if self.pending else b"", b""
        return data

    def whole(self, data):
        """DATA, a whole answer: one JSON document rewritten (as it came when nothing in it changes); anything else as
        a stream's lines (a server that sends its events with a length)."""
        try:
            document = json.loads(data)
        except (ValueError, RecursionError):
            return self.feed(data) + self.flush()
        try:
            if self.event(document):
                return json.dumps(document, separators=(",", ":")).encode()
        except (TypeError, AttributeError):
            pass
        return data


def llm_tool_pieces(pieces, answer, chunked):
    """The raw PIECES of a streamed answer's body with ANSWER (LlmToolAnswer) applied to the payload. Chunked: newly
    framed, what it gives of each piece as one chunk (a rewritten line has another length); else the bytes as they
    come, to the connection's end."""
    for raw, payload in pieces:
        if chunked and not payload:
            if re.match(rb"0+(?:;[^\r\n]*)?\r\n", raw):  # the last chunk and its trailer: what was kept back first
                rest = answer.flush()
                if rest:
                    yield b"%x\r\n" % len(rest) + rest + b"\r\n", rest
                yield raw, b""
            continue
        data = answer.feed(payload)
        if data:
            yield (b"%x\r\n" % len(data) + data + b"\r\n" if chunked else data), data
    if not chunked:
        rest = answer.flush()
        if rest:
            yield rest, rest


# The usage of a Messages API answer as Anthropic defines it. LM Studio's /v1/messages (its MLX and llama.cpp runtimes
# alike) reports {"input_tokens": 49217, "cache_read_input_tokens": 49191}: input_tokens the WHOLE prompt, the cache
# counter the part of it that came from the prompt cache. In Anthropic's API input_tokens are the tokens NOT read from
# the cache - the prompt is input_tokens + cache_creation_input_tokens + cache_read_input_tokens - and Claude Code adds
# them up that way: 98,408, and it compacts when that reaches the window less the answer's tokens (131,072 - 32,768 =
# 98,304). So it compacted at half the window, again and again - a summary request of 65-81 s, the conversation
# started over at 22k tokens, what the model had found out gone (the local-model research's round 1, runs/
# t2_debug__claude__laguna__r1: at 50,589 and 50,308 prompt tokens; unsolved in 20 minutes what the same pair had
# solved in 5 while its prompt stayed under 45k). The relay takes the cached tokens out of input_tokens on the
# answer's way to the agent (LlmUsageAnswer), for the kinds of server measured to count that way.
LLM_USAGE_KINDS = ("lmstudio",)
LLM_USAGE_CACHED = ("cache_read_input_tokens", "cache_creation_input_tokens")


def llm_messages_usage(usage):
    """USAGE (the "usage" of a Messages API answer) as Anthropic defines it, in place: input_tokens without the
    cached tokens, when the server counted them in (input_tokens at least the cached ones, and some cached). Returns
    whether it changed; anything else stays as it came (no cache counter, nothing cached, fewer input tokens than
    cached ones - counted Anthropic's way already -, counters that are no numbers)."""
    if not isinstance(usage, dict):
        return False
    counts = [usage.get(key, 0) for key in ("input_tokens",) + LLM_USAGE_CACHED]
    if "cache_read_input_tokens" not in usage or "input_tokens" not in usage or any(
            not isinstance(value, int) or isinstance(value, bool) or value < 0 for value in counts):
        return False
    cached = counts[1] + counts[2]
    if not cached or counts[0] < cached:
        return False
    usage["input_tokens"] = counts[0] - cached
    return True


class LlmUsageAnswer:
    """A Messages API answer on its way to the agent with its usage as Anthropic defines it (llm_messages_usage;
    USAGE) and the model's calls of a tool that was left out of its tools (HIDDEN: names, llm_hide_tools) under a name
    Claude Code does not know (NAME + LLM_HIDDEN_MARK): in a stream the usage of message_start (its message's) and of
    message_delta and the tool_use block of content_block_start, each event line rewritten whole and every other byte
    passed as it came; in an answer that is one JSON document, its usage and its content's tool_use blocks.
    "changed": the events (documents) it rewrote, "renamed" the calls among them. The same feed/flush/whole as
    LlmToolAnswer (llm_tool_pieces applies either)."""
    LIMIT = 16 << 20  # a line longer than this passes as it came

    def __init__(self, usage=True, hidden=()):
        self.pending, self.changed, self.renamed = b"", 0, 0
        self.usage, self.hidden = usage, set(hidden or ())

    def rename(self, block):
        """Whether BLOCK (a content block) is a call of a hidden tool, now named NAME + LLM_HIDDEN_MARK."""
        if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") in self.hidden:
            block["name"] += LLM_HIDDEN_MARK
            self.renamed += 1
            return True
        return False

    def event(self, event):
        """Whether EVENT (one decoded event, or a whole answer) changed."""
        if not isinstance(event, dict):
            return False
        changed = False
        if self.usage:
            changed = llm_messages_usage(event.get("usage"))
            message = event.get("message")
            if isinstance(message, dict) and llm_messages_usage(message.get("usage")):
                changed = True
        if self.hidden:
            changed = self.rename(event.get("content_block")) or changed
            for block in event.get("content") if isinstance(event.get("content"), list) else []:
                changed = self.rename(block) or changed
        self.changed += changed
        return changed

    def line(self, line):
        """One line of the stream (without its line break), rewritten when it is an event whose usage changes or a
        call of a hidden tool."""
        if not line.startswith(b"data:") or not ((self.usage and b'"cache_read_input_tokens"' in line) or
                                                 (self.hidden and b'"tool_use"' in line)):
            return line
        end = b"\r" if line.endswith(b"\r") else b""
        try:
            event = json.loads(line[5:])
            if self.event(event):
                return b"data: " + json.dumps(event, separators=(",", ":")).encode() + end
        except (ValueError, RecursionError, TypeError, AttributeError):
            pass  # not JSON, or an event of another shape: as it came
        return line

    def feed(self, payload):
        """PAYLOAD (identity bytes of the stream) with its whole lines rewritten; a line's beginning is kept back
        until its end comes (flush gives the rest)."""
        *lines, self.pending = (self.pending + payload).split(b"\n")
        data = b"".join(self.line(line) + b"\n" for line in lines)
        if len(self.pending) > self.LIMIT:
            data, self.pending = data + self.pending, b""
        return data

    def flush(self):
        data, self.pending = self.line(self.pending) if self.pending else b"", b""
        return data

    def whole(self, data):
        """DATA, a whole answer: one JSON document rewritten (as it came when nothing in it changes); anything else as
        a stream's lines."""
        try:
            document = json.loads(data)
        except (ValueError, RecursionError):
            return self.feed(data) + self.flush()
        try:
            if self.event(document):
                return json.dumps(document, separators=(",", ":")).encode()
        except (TypeError, AttributeError):
            pass
        return data
