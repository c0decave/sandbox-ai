#!/usr/bin/env python3
"""The cloud model providers sandbox-ai knows by name: OpenRouter, Mistral (La Plateforme) and Melious.

`sandbox-ai llm add NAME --provider openrouter|mistral|melious` fills an endpoint of llm.py from these presets (kind,
URL, the Anthropic-compatible API where the provider has one, the key's secret name), and `sandbox-ai llm providers`
lists them. Everything here is plain data and small functions: what a provider's API is (its base URLs, which APIs
it offers), what each agent can do with it (the matrix of docs/design/cloud-llm-providers.md), how its model listing
looks (llm.py reads it) and how it says that a key's credits are used up (runtime.py's proxy tells the agent).

The provider facts are those of the providers' own documentation (docs/design/cloud-llm-providers.md names the
sources); what has not been seen against a real key is marked there as open. Standard library only.
"""
import math
import re

# The agents the launcher has (llm.AGENTS; a test keeps both the same) and the API each one speaks to an --llm server.
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot",
          "letta", "pi", "omp", "vibe", "zcode")
API_OF = {"claude": "messages", "codex": "responses"}  # every other agent: Chat Completions
API_LABELS = {"messages": "the Anthropic Messages API (/v1/messages)",
              "responses": "the OpenAI Responses API (/v1/responses)",
              "chat": "the OpenAI Chat Completions API (/v1/chat/completions)"}

# status of an agent at a provider: "ok" (works as is), "note" (works, with what the text says: a start prints it),
# "no" (cannot: llm.agent_problem refuses it with the text). Claude Code and Codex speak the Anthropic Messages API and
# the OpenAI Responses API; a provider without the one an agent speaks gets it translated to Chat Completions by the
# connection proxy (llm.translation: "via translation" in `llm providers`), so no agent is "no" anywhere. "responses":
# whether the provider has the Responses API itself (Codex's).
PROVIDERS = {
    "openrouter": {
        "label": "OpenRouter",
        "host": "openrouter.ai",
        "url": "https://openrouter.ai/api/v1",
        "anthropic": True,
        "responses": True,
        "anthropic_url": "https://openrouter.ai/api",
        "secret": "OPENROUTER_API_KEY",
        "key_prefix": "sk-or-",
        "docs": "https://openrouter.ai/docs",
        "example_model": "anthropic/claude-sonnet-4.5",
        "credits": {"status": 402, "type": None},
        "cost": "usage.cost of each answer (the request asks for it: usage.include)",
        "data": "OpenRouter routes each request to one of many model providers (the model's name says which "
                "family, not where it runs); what happens to your prompts depends on that provider and on your "
                "OpenRouter privacy settings (openrouter.ai/settings/privacy). No residency is promised.",
        "agents": {
            "claude": ("note", "OpenRouter's Anthropic-compatible API (https://openrouter.ai/api) is documented for "
                               "Claude Code with Anthropic's models (anthropic/...); other models are not "
                               "supported through it"),
            "codex": ("note", "Codex speaks only the Responses API, which OpenRouter offers as a beta "
                              "(/api/v1/responses)"),
        },
    },
    "mistral": {
        "label": "Mistral (La Plateforme)",
        "host": "api.mistral.ai",
        "url": "https://api.mistral.ai/v1",
        "anthropic": False,
        "responses": False,
        "anthropic_url": None,
        "secret": "MISTRAL_API_KEY",
        "key_prefix": None,
        "docs": "https://docs.mistral.ai/api/",
        "example_model": "mistral-large-latest",
        "credits": {"status": None, "type": None},
        "cost": None,
        "data": "Mistral AI is a French company; where the API processes requests and how long it keeps them is "
                "in Mistral's own terms (docs.mistral.ai).",
        "agents": {},
    },
    "melious": {
        "label": "Melious",
        "host": "api.melious.ai",
        "url": "https://api.melious.ai/v1",
        "anthropic": True,
        "responses": False,
        "anthropic_url": "https://api.melious.ai",
        "secret": "MELIOUS_API_KEY",
        "key_prefix": "sk-mel-",
        "docs": "https://melious.ai/docs",
        "example_model": "gpt-oss-120b",
        "credits": {"status": 429, "type": "billing_error"},
        "cost": "billing_cost of each answer",
        "data": "Melious (Melious AI GmbH) says it runs open-weight models on EU infrastructure (its own statement, not "
                "verified here; its terms say what happens to your prompts) and reports the "
                "environmental impact of each answer.",
        "agents": {},
    },
}


def provider_of_host(host):
    """The id of the provider whose API lives at HOST (lower case, as llm.parse_url gives it), else None."""
    host = (host or "").lower()
    for name, entry in PROVIDERS.items():
        if host == entry["host"]:
            return name
    return None


def provider_of(endpoint):
    """The provider an endpoint (llm.check_record's) points at, by its host: an endpoint added by hand with the
    provider's URL is the provider's as much as a preset one. None for any other server (a local one too)."""
    if endpoint.get("kind") != "openai-compatible":
        return None
    parsed = endpoint.get("parsed") or {}
    return provider_of_host(parsed.get("host")) if parsed.get("scheme") == "https" else None


def agent_status(provider, agent):
    """(status, text) of AGENT at PROVIDER: "ok", "note" or "no", with what the text says ("" for ok)."""
    status, text = PROVIDERS[provider]["agents"].get(agent, ("ok", ""))
    return status, text


def agent_problem(provider, agent):
    """Why AGENT cannot work at PROVIDER at all (llm.agent_problem refuses a start with it), or None. A provider
    that lacks the API an agent speaks is no problem: the connection proxy translates (the status "no" of an agent is
    for what no translation helps - none today)."""
    status, text = agent_status(provider, agent)
    if status != "no":
        return None
    return f"{PROVIDERS[provider]['label']}: {text}"


def agent_note(provider, agent, model=None):
    """A note a start prints for AGENT at PROVIDER with MODEL, or None. A note is no refusal: what a provider
    supports may change, and the agent's own answer is the last word (llm check probes the APIs)."""
    status, text = agent_status(provider, agent)
    label = PROVIDERS[provider]["label"]
    if status == "note" and agent == "claude" and provider == "openrouter":
        if model and str(model).lower().startswith("anthropic/"):
            return None
        return f"{label}: {text}; {model or 'this model'} may not work with Claude Code"
    if status == "note":
        return f"{label}: {text}"
    return None


def matrix(provider):
    """{agent: {"api", "status", "note"}} of every agent at PROVIDER (what `llm providers --json` shows)."""
    found = {}
    for agent in AGENTS:
        status, text = agent_status(provider, agent)
        api = API_OF.get(agent, "chat")
        native = PROVIDERS[provider]["anthropic"] if api == "messages" else \
            PROVIDERS[provider].get("responses", False) if api == "responses" else True
        found[agent] = {"api": api, "status": status, "note": text or None,
                        "via": "native" if native else "translation"}
    return found


def view(name):
    """The provider NAME as `llm providers --json` shows it."""
    entry = PROVIDERS[name]
    return {"id": name, "label": entry["label"], "kind": "openai-compatible", "url": entry["url"],
            "host": entry["host"], "anthropic": entry["anthropic"], "anthropic_url": entry["anthropic_url"],
            "responses": bool(entry.get("responses")),
            "api_key_secret": entry["secret"], "key_prefix": entry["key_prefix"],
            "example_model": entry["example_model"], "docs": entry["docs"], "data": entry["data"],
            "credits_error": dict(entry["credits"]), "reports_cost": bool(entry["cost"]),
            "agents": matrix(name)}


def views():
    return [view(name) for name in PROVIDERS]


def preset(name, url=None, secret=None):
    """The record fields of `llm add --provider NAME`: {"kind", "url", "anthropic", "api_key_secret"}; URL and SECRET
    (given on the command line) win over the preset's. ValueError for an unknown provider."""
    if name not in PROVIDERS:
        raise ValueError(f"unknown provider {name!r}; known: {', '.join(PROVIDERS)} (sandbox-ai llm providers)")
    entry = PROVIDERS[name]
    return {"kind": "openai-compatible", "url": url or entry["url"], "anthropic": entry["anthropic"],
            "api_key_secret": secret or entry["secret"]}


def table_lines(textout=None):
    """The providers as text lines (`llm providers`): a heading each, its fields aligned (with TEXTOUT, textout.py:
    laid out for the terminal, coloured for one)."""
    lines = []
    for name, entry in PROVIDERS.items():
        items = [("openai API", entry["url"]),
                 ("anthropic API", entry["anthropic_url"] or "none (Claude Code works via translation)")]
        if not entry.get("responses"):
            items.append(("responses API", "none (Codex works via translation)"))
        items.append(("key", f"secret {entry['secret']}" + (f" (keys start with {entry['key_prefix']})"
                                                            if entry["key_prefix"] else "")))
        for agent in AGENTS:
            status, text = agent_status(name, agent)
            if status != "ok":
                items.append((agent, f"{'cannot' if status == 'no' else 'note'}: {text}"))
        items += [("data", entry["data"]),
                  ("add", f"sandbox-ai llm add my-{name} --provider {name} --model {entry['example_model']}")]
        if textout is None:
            lines += [f"{name}  {entry['label']}"] + [f"  {key}: {value}" for key, value in items]
            continue
        if lines:
            lines.append("")
        textout.section(name, out=lines.append, note=entry["label"])
        textout.fields(items, out=lines.append)
    return lines


# --- model listings ----------------------------------------------------------------------------------------------
#
# What each provider's model listing says (a document is untrusted: llm.clean_models checks what comes out of here).
#   OpenRouter  GET /api/v1/models: id, context_length, architecture {input_modalities, output_modalities, modality},
#               pricing {prompt, completion: USD per token, as text}, top_provider {max_completion_tokens},
#               supported_parameters (a list: "tools", "tool_choice", "reasoning" ...)
#   Mistral     GET /v1/models: id, max_context_length, capabilities {completion_chat, function_calling, vision,
#               completion_fim ...}
#   Melious     GET /v1/models?include_meta=true: the metadata the include_meta flag adds sits under the model (field
#               names are taken as they come; the reader below knows the usual ones and leaves out what it does not
#               find - to be confirmed against a real key, docs/design/cloud-llm-providers.md)

CONTEXT_KEYS = ("context_length", "max_context_length", "context_window", "context_size", "max_model_len",
                "max_input_tokens")


def _number(value):
    """VALUE as a finite, non-negative number when it is one (a number, or a decimal text like "0.000003"), else
    None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str) and len(value) <= 40:
        try:
            value = float(value)
        except ValueError:
            return None
    if isinstance(value, (int, float)):
        try:
            number = float(value)  # (an integer of 400 digits is no float: OverflowError)
        except OverflowError:
            return None
        if math.isfinite(number) and number >= 0:
            return number
    return None


def amount(value):
    """VALUE as a finite number of USD (a key's limit, what it has left: may be below 0 once overspent) when it is one,
    else None - an answer's NaN, infinity, huge integer or text says nothing."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) and abs(number) < 1e12 else None


def _whole(value):
    number = _number(value)
    return int(number) if number is not None and number == int(number) else None


def _dicts(model):
    """The model's own fields and, behind them, the nested metadata a listing may carry (meta, metadata, info)."""
    return [model] + [model[key] for key in ("meta", "metadata", "info") if isinstance(model.get(key), dict)]


def listing_context(model):
    """The context window (tokens) a listing's MODEL entry reports, or None."""
    for part in _dicts(model):
        for key in CONTEXT_KEYS:
            value = _whole(part.get(key))
            if value:
                return value
    top = model.get("top_provider")
    return _whole(top.get("context_length")) if isinstance(top, dict) else None


def listing_output(model):
    """The most tokens of one answer a listing's MODEL entry reports (OpenRouter's top_provider), or None."""
    top = model.get("top_provider")
    value = _whole(top.get("max_completion_tokens")) if isinstance(top, dict) else None
    return value or _whole(model.get("max_output_tokens"))


def listing_prices(model, provider=None):
    """(input, output) USD per million tokens of a listing's MODEL entry, None where it says none. Only OpenRouter's
    pricing (prompt and completion: USD per token, as text) is read: what another provider's listing means by a
    price is not documented."""
    pricing = model.get("pricing")
    if provider != "openrouter" or not isinstance(pricing, dict):
        return None, None
    low, high = _number(pricing.get("prompt")), _number(pricing.get("completion"))
    return (round(low * 1e6, 6) if low is not None else None, round(high * 1e6, 6) if high is not None else None)


# the booleans a listing says a model's abilities with (Mistral's capabilities, a gateway's flags)
CAPABILITY_KEYS = (("function_calling", "tools"), ("tool_calling", "tools"), ("tools", "tools"),
                   ("supports_tools", "tools"), ("supports_function_calling", "tools"),
                   ("supports_tool_calling", "tools"), ("vision", "vision"), ("supports_vision", "vision"),
                   ("reasoning", "reasoning"), ("supports_reasoning", "reasoning"), ("embedding", "embedding"))


def listing_capabilities(model):
    """(capabilities, chat) of a listing's MODEL entry: the words of llm.CAPABILITIES it names (tools, vision,
    reasoning, embedding) and False when the listing says the model cannot chat (Mistral's completion_chat), else
    None."""
    found, chat = [], None
    supported = model.get("supported_parameters")
    if isinstance(supported, list):
        if "tools" in supported:
            found.append("tools")
        if "reasoning" in supported or "include_reasoning" in supported:
            found.append("reasoning")
    parts = _dicts(model)
    sources = [part["capabilities"] for part in parts if isinstance(part.get("capabilities"), (dict, list))]
    sources += parts[1:]  # (flat booleans in the nested metadata)
    for given in sources:
        if isinstance(given, list):
            found += [word for word in ("tools", "vision", "reasoning", "embedding") if word in given]
            if "function_calling" in given or "tool_calling" in given:
                found.append("tools")
            continue
        for key, word in CAPABILITY_KEYS:
            if given.get(key) is True:
                found.append(word)
        if given.get("completion_chat") is False:
            chat = False
        elif given.get("completion_chat") is True and chat is None:
            chat = True
    return list(dict.fromkeys(found)), chat


# --- credits used up ---------------------------------------------------------------------------------------------

def credits_used_up(provider, status, body):
    """True when an answer of PROVIDER with STATUS and the (parsed JSON) BODY says the key's credits are used up:
    OpenRouter answers 402, Melious 429 with an error of type billing_error (a plain 429 there is a rate limit)."""
    rule = PROVIDERS[provider]["credits"]
    if rule["status"] != status:
        return False
    if not rule["type"]:
        return True
    error = body.get("error") if isinstance(body, dict) else None
    texts = [error.get(key) for key in ("type", "code")] if isinstance(error, dict) else []
    texts.append(body.get("type") if isinstance(body, dict) else None)
    return rule["type"] in [t for t in texts if isinstance(t, str)]
