"""An own model server for the wizard (sandbox-ai llm, the "raw API" of LM Studio, Ollama, llama.cpp, vLLM or any
OpenAI-compatible server): what the wizard's "Model server" step and the presets' <llm:...> placeholders need, without
Qt (tested without a display).

- the registered servers (`sandbox-ai llm list --json`, an unusable entry reported in a line before the JSON),
- a new one (`sandbox-ai llm add NAME --kind KIND --url URL [--api-key-secret NAME] [--vpn PROFILE] [--anthropic]`),
  then checked for the chosen agent (`sandbox-ai llm check NAME --agent AGENT`),
- its models (`sandbox-ai llm models NAME --json`: [{name, size, loaded, details}] and, when the server gives them,
  type, arch, parameters, quantization and context), as the columns of a table (model_columns, model_cells),
- the LLM servers page's dialog: a name checked as it is typed (name_problem, suggest_name), every option of `llm add`
  (server_argv), an existing server's settings from `llm show NAME --json` kept by a --replace (fields_of, changes;
  the CA it has stays without --ca), and the models of a server not registered yet (`sandbox-ai wizard models --kind
  --url --json`: probe_argv),
- what a server has loaded and uses now (`sandbox-ai llm status [NAME] --json`, `wizard models --status`: the loaded
  models with their sizes, VRAM/RAM, KV cache, requests - what its API reports; parse_status, status_text),
- the Model choice beside the agent on the launch page and the board's agent node (model_choices, form_values,
  apply): the agent's provider, or a registered server as NAME or NAME:MODEL,
- servers found on this machine's loopback and at the addresses named (`sandbox-ai llm detect --json`: one read-only
  request for the model list per usual port, short timeouts; detect_argv, parse_detected),
- the cloud providers OpenRouter, Mistral and Melious (`sandbox-ai llm providers --json`, `llm add NAME --provider P`:
  providers_argv, parse_providers, read_providers, provider_rows; sandbox-ai 0.2.72 and newer), and the new fields of
  `llm models --json` (tool calling, vision, reasoning, output, prices, a model that takes no chat),
- what goes on the board: --llm NAME[:MODEL[,MODEL...]] for whichever agent (Claude Code needs a server with the Anthropic
  Messages API; Codex and OpenCode take any OpenAI-compatible one), --no-provider-defaults for "only this server",
  and no --model (the launcher refuses --model with --llm: the model is the server's).

The functions that run a command (list_endpoints, add_and_check, list_models, detect) block: the pages hand them to
widgets.background (tests/test_references.py knows them). Values that go back to sandbox-ai as arguments are checked
as sandbox-ai llm checks them, and none may read as an option.
"""
from __future__ import annotations

import ipaddress
import json
import re
import unicodedata

from . import l10n
from .files import printable, printable_text
from .i18n import N_, tr
from . import applog, limits_text

# As sandbox-ai llm checks them (llm.py: NAME, SECRET, MODEL_NAME, VPN_PROFILE, URL).
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")
SECRET = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
MODEL = re.compile(r"[\w.:/@+-]{1,200}", re.ASCII)
VPN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")
URL = re.compile(r"https?://(\[[0-9A-Fa-f:.]{2,45}\]|[A-Za-z0-9.-]{1,253})(?::[0-9]{1,5})?(/[A-Za-z0-9._~/-]{0,200})?")
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode")
# (kind, label, the port it listens on by default): llm.py's KINDS, in the order the wizard offers them.
KINDS = (("lmstudio", N_("LM Studio"), 1234), ("ollama", N_("Ollama"), 11434), ("llamacpp", N_("llama.cpp"), 8080),
         ("vllm", N_("vLLM"), 8000), ("openai-compatible", N_("OpenAI-compatible API"), None))
LIST_SECONDS, ADD_SECONDS, CHECK_SECONDS, MODELS_SECONDS = 60, 90, 150, 120
DETECT_SECONDS = 60
MODELS_MAX = 50  # --llm NAME:MODEL,MODEL...: at most this many (llm.parse_models)


def kind_label(kind):
    return tr(next((label for key, label, _ in KINDS if key == kind), kind)) if kind else ""


def default_port(kind, sai=None):
    """The port KIND listens on by default (sandbox-ai's own table when it loads, else the one above), or None."""
    try:
        port = sai.module("llm").KINDS[kind]["port"] if sai is not None else None
        if isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536:
            return port
    except Exception as _exc:  # noqa: BLE001 - an older or broken sandbox-ai: the table above
        applog.swallowed("wizard_llm", "default_port: an older or broken sandbox-ai: the table above", _exc)
    return next((port for key, _, port in KINDS if key == kind), None)


def default_url(kind, sai=None):
    """http://127.0.0.1:PORT for KIND (this machine, its usual port); "" for a kind without one."""
    port = default_port(kind, sai)
    return f"http://127.0.0.1:{port}" if port else ""


def free_name(base, taken):
    """BASE, or BASE-2, BASE-3 ... when an endpoint of that name exists already."""
    taken = set(taken or ())
    base = base if NAME.fullmatch(base or "") else "llm"
    if base not in taken:
        return base
    return next(f"{base}-{n}" for n in range(2, 1000) if f"{base}-{n}" not in taken)


def valid_name(name):
    """NAME if it may go back to sandbox-ai as an endpoint's name (never one that reads as an option), else None."""
    return name if isinstance(name, str) and not name.startswith("-") and NAME.fullmatch(name) else None


def valid_model(model):
    return model if isinstance(model, str) and not model.startswith("-") and MODEL.fullmatch(model) else None


def valid_models(text):
    """TEXT if it is one model or several, comma-separated (--llm NAME:MODEL,MODEL...: the first is the agent's,
    the agent offers exactly these), each a valid_model; else None."""
    if not isinstance(text, str):
        return None
    parts = text.split(",")
    return text if 1 <= len(parts) <= MODELS_MAX and all(valid_model(part) for part in parts) else None


# -- the cloud providers (sandbox-ai 0.2.72: OpenRouter, Mistral, Melious) --

PROVIDER_ID = re.compile(r"[a-z][a-z0-9-]{0,31}")
PROVIDER_NAMES = ("openrouter", "mistral", "melious")  # what `llm add --provider` takes (brand names: never translated)
PROVIDERS_SECONDS = 60
STATUS_WORDS = {"ok": N_("works|ok"), "note": N_("works|note"), "no": N_("works|cannot")}
# Where the connection proxy translates the agent's API to Chat Completions (`llm providers --json`: "via"
# translation), the agent works all the same: shown so, never as "cannot" (the status of a provider that has no API of
# its own for the agent can only be ok or note since sandbox-ai 0.2.78).
VIA_WORDS = {"ok": N_("works|via translation"), "note": N_("works|note, via translation")}
# API translation (sandbox-ai 0.2.78: llm add|set --translate, --llm-translate): how Claude Code's Messages API and
# Codex's Responses API reach the server.
TRANSLATE = (("auto", N_("translate|Automatic")), ("always", N_("translate|Always")), ("never", N_("translate|Never")))
TRANSLATE_VALUES = tuple(key for key, _ in TRANSLATE)
TRANSLATE_HELP = N_("How Claude Code's Anthropic Messages API and Codex's Responses API reach this server. Automatic: "
                    "the connection proxy translates them to Chat Completions where the server has no such API of its "
                    "own, and passes them as they are where it has. Always: translate even then (a server whose own "
                    "API works badly). Never: never (Claude Code and Codex then meet the server's own refusal where it "
                    "lacks their API; the start says so and goes on). A start can choose another way (--llm-translate).")
API_WORDS = {"chat": N_("Chat Completions"), "responses": N_("Responses"), "messages": N_("Messages")}


class ProvidersTooOld(ValueError):
    """The sandbox-ai asked has no `llm providers` (older than 0.2.72)."""


def providers_argv():
    return ["llm", "providers", "--json"]


def provider_add_argv(name, provider):
    """`llm add NAME --provider P` alone (server_argv adds what differs from the preset)."""
    return ["llm", "add", name, "--provider", provider]


def _text(value, limit):
    return printable(value.strip())[:limit] if isinstance(value, str) else ""


def parse_providers(out):
    """[provider] of `sandbox-ai llm providers --json`, each {id, label, url, anthropic, anthropic_url, api_key_secret,
    key_prefix, example_model, docs, data, agents: {agent: {api, status, note}}} checked (a host's answer is
    untrusted: texts printable and short, an unknown agent or status left out); ValueError: not that list."""
    try:
        data = json.loads(out or "")
    except (ValueError, RecursionError):
        raise ValueError(printable_text((out or "").strip()[-500:]) or tr("no answer")) from None
    if not isinstance(data, list):
        raise ValueError(tr("not a list of providers"))
    found = []
    for entry in data:
        ident = entry.get("id") if isinstance(entry, dict) else None
        if not isinstance(ident, str) or not PROVIDER_ID.fullmatch(ident):
            continue
        secret, example = entry.get("api_key_secret"), entry.get("example_model")
        agents = {}
        matrix = entry.get("agents") if isinstance(entry.get("agents"), dict) else {}
        for agent in AGENTS:
            row = matrix.get(agent)
            if isinstance(row, dict) and row.get("status") in STATUS_WORDS:
                agents[agent] = {"api": row.get("api") if row.get("api") in API_WORDS else "chat",
                                 "status": row["status"], "note": _text(row.get("note"), 600),
                                 "via": "translation" if row.get("via") == "translation" else "native"}
        found.append({"id": ident, "label": _text(entry.get("label"), 60) or ident,
                      "url": _text(entry.get("url"), 300), "anthropic": entry.get("anthropic") is True,
                      "api_key_secret": secret if isinstance(secret, str) and SECRET.fullmatch(secret) else "",
                      "example_model": example if valid_model(example) else "", "docs": _text(entry.get("docs"), 200),
                      "data": _text(entry.get("data"), 800), "agents": agents})
    return found


def read_providers(run):
    """The providers (parse_providers) from RUN(*argv, timeout=...) - a command of that host's sandbox-ai (blocking:
    the page hands it to a background call). ProvidersTooOld: that sandbox-ai has no `llm providers`; ValueError:
    another failure."""
    status, out, err = run(*providers_argv(), timeout=PROVIDERS_SECONDS)
    if status != 0:
        if "invalid choice" in (err or "") or "unrecognized arguments" in (err or ""):
            raise ProvidersTooOld(tr("The cloud providers (OpenRouter, Mistral, Melious) need sandbox-ai 0.2.72 or "
                                     "newer: update it on that host."))
        raise ValueError(message(status, out, err))
    return parse_providers(out)


def status_words(row):
    """The words of one row of a provider's matrix (parse_providers' agents entry): ok, note or cannot, and where the
    agent works through the API translation, that."""
    if row.get("via") == "translation" and row.get("status") in VIA_WORDS:
        return tr(VIA_WORDS[row["status"]])
    return tr(STATUS_WORDS[row["status"]])


def provider_rows(provider):
    """[(agent, API words, status, status words, note)] of PROVIDER (parse_providers' entry): what each agent can do
    there - ok, note (works, with what the note says) or cannot."""
    return [(agent, tr(API_WORDS[row["api"]]), row["status"], status_words(row), row["note"])
            for agent, row in provider["agents"].items()]


def provider_label(provider_id, providers=()):
    """The label of the provider PROVIDER_ID (the list read, else the id's own name): "" for none."""
    if not isinstance(provider_id, str) or not provider_id:
        return ""
    found = next((p["label"] for p in providers or () if p.get("id") == provider_id), None)
    return found or {"openrouter": "OpenRouter", "mistral": "Mistral", "melious": "Melious"}.get(
        provider_id, printable(provider_id)[:40])


def provider_problem(endpoint, agent):
    """Why AGENT cannot use ENDPOINT at its cloud provider, in the provider's words (endpoint["provider_agents"]:
    `llm providers --json`'s matrix of that endpoint's provider, set by SandboxAI.host_llm_servers), or ""."""
    row = ((endpoint or {}).get("provider_agents") or {}).get(agent)
    if not isinstance(row, dict) or row.get("status") != "no":
        return ""
    return tr("{provider} cannot be used with {agent}: {reason}", provider=provider_label(endpoint.get("provider")),
              agent=agent, reason=row.get("note") or tr("it does not offer the API {agent} speaks", agent=agent))


# -- the commands --

def add_argv(fields):
    """The arguments of `sandbox-ai llm add` for FIELDS ({name, kind, url, secret, vpn, anthropic}), each value
    checked as sandbox-ai llm checks it; ValueError says what is wrong. Remote hosts, Tailscale and LAN addresses
    are allowed as the CLI allows them (it refuses plain http to a public address itself)."""
    name = valid_name(fields.get("name"))
    if name is None:
        raise ValueError(name_problem(fields.get("name")) or tr("Not a server's name: {name}",
                                                                 name=printable(fields.get("name"))))
    kind = fields.get("kind")
    if kind not in [key for key, _, _ in KINDS]:
        raise ValueError(tr("Choose the kind of server."))
    url = (fields.get("url") or "").strip()
    if not URL.fullmatch(url):
        raise ValueError(tr("The URL is http(s)://HOST[:PORT][/PREFIX], without user, query or fragment."))
    args = ["llm", "add", name, "--kind", kind, "--url", url]
    secret = (fields.get("secret") or "").strip()
    if secret:
        if not SECRET.fullmatch(secret):
            raise ValueError(tr("A secret's name is letters, digits and '_', not starting with a digit."))
        args += ["--api-key-secret", secret]
    vpn = (fields.get("vpn") or "").strip()
    if vpn:
        if vpn.startswith("-") or not VPN.fullmatch(vpn):
            raise ValueError(tr("Not a VPN profile's name: {name}", name=printable(vpn)))
        args += ["--vpn", vpn]
    if fields.get("anthropic") and kind == "openai-compatible":
        args.append("--anthropic")
    return args


def check_argv(name, agent=None, model=None):
    """`sandbox-ai llm check NAME [--agent AGENT] [--model MODEL]`: reachability, TLS, the key, the models and the
    API AGENT needs."""
    if valid_name(name) is None:
        raise ValueError(tr("Not a server's name: {name}", name=printable(name)))
    args = ["llm", "check", name]
    if agent in AGENTS:
        args += ["--agent", agent]
    if model:
        if valid_model(model) is None:
            raise ValueError(tr("Not a model name: {model}", model=printable(model)))
        args += ["--model", model]
    return args


def models_argv(name):
    if valid_name(name) is None:
        raise ValueError(tr("Not a server's name: {name}", name=printable(name)))
    return ["llm", "models", name, "--json"]


def message(status, out, err):
    """What a failed command said (its error output, else its output), printable, its end kept."""
    text = (err or "").strip() or (out or "").strip()
    return "\n".join(printable(line) for line in text[-1500:].splitlines()) or \
        tr("exit status {status}", status=status)


def parse_endpoints(out):
    """([endpoint], [note]) of `sandbox-ai llm list --json`; an endpoint the CLI found unusable is said in a line of
    its own before the JSON (those lines are the notes). ValueError: no list in the answer."""
    text, notes = out or "", []
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        lines = text.splitlines()
        start = next((i for i, line in enumerate(lines) if line.startswith("[")), None)
        if start is None:
            raise ValueError(printable(text.strip()[-500:]) or tr("no answer")) from None
        notes = [printable(line) for line in lines[:start] if line.strip()]
        try:
            data = json.JSONDecoder().raw_decode("\n".join(lines[start:]))[0]  # notes after it: left out
        except ValueError:
            raise ValueError(printable(text.strip()[-500:])) from None
    if not isinstance(data, list):
        raise ValueError(tr("not a list of servers"))
    return [e for e in data if isinstance(e, dict) and valid_name(e.get("name"))], notes


def list_endpoints(sai):
    """([endpoint], [note]) of the servers registered on this machine (blocking); ValueError with the CLI's message."""
    status, out, err = sai.call("llm", "list", "--json", timeout=LIST_SECONDS)
    if status != 0:
        raise ValueError(message(status, out, err))
    return parse_endpoints(out)


def add_and_check(sai, fields, agent=None, keep_key=None, remove_key=None):
    """KEEP_KEY() first - the page's `sandbox-ai secrets set` of a typed key, its value on standard input, asked for
    first when that secret exists; a store that is locked or has no primary password asks - then `sandbox-ai llm add`
    with FIELDS and (when it was added) `sandbox-ai llm check NAME --agent AGENT` (blocking). A server never names a
    secret that was not kept (user 2026-12-11): a key that was not kept adds nothing; a server refused calls
    REMOVE_KEY() (the key was new: removed again; its words in "removed"). {"name", "added": (status, out, err) or
    None (not tried), "kept": (status, out, err) or None, "checked": (status, out, err) or None, "removed": words or
    None}."""
    args = add_argv(fields)
    kept = keep_key() if keep_key is not None else None
    if kept is not None and kept[0] != 0:
        return {"name": args[2], "added": None, "kept": kept, "checked": None, "removed": None}
    added = sai.call(*args, timeout=ADD_SECONDS)
    checked = removed = None
    if added[0] == 0:
        checked = sai.call(*check_argv(args[2], agent), timeout=CHECK_SECONDS)
    elif kept is not None and remove_key is not None:
        removed = remove_key()
    return {"name": args[2], "added": added, "kept": kept, "checked": checked, "removed": removed}


def detect_argv(addresses=()):
    """`sandbox-ai llm detect --json` with --address for each of ADDRESSES besides this machine's loopback (always
    looked at); ValueError for one that is not an IP address (a name is never resolved for a look)."""
    args = ["llm", "detect", "--json"]
    for address in dict.fromkeys(a.strip() for a in addresses if a and a.strip()):
        try:
            ipaddress.ip_address(address)
        except ValueError:
            raise ValueError(tr("Not an IP address: {value}", value=printable(address))) from None
        if address != "127.0.0.1":
            args += ["--address", address]
    return args


def parse_detected(out):
    """[{kind, url, models: [model names]}] of `sandbox-ai llm detect --json`, each checked (a server's answer is
    untrusted): a kind this wizard knows, a URL `llm add` takes, model names that may go back as arguments."""
    try:
        data = json.loads(out or "")
    except (ValueError, RecursionError):
        raise ValueError(printable_text((out or "").strip()[-500:]) or tr("no answer")) from None
    if not isinstance(data, list):
        raise ValueError(tr("not a list of servers"))
    kinds = [key for key, _, _ in KINDS]
    found = []
    for entry in data:
        if not isinstance(entry, dict) or entry.get("kind") not in kinds or not isinstance(entry.get("url"), str) \
                or not URL.fullmatch(entry["url"]):
            continue
        models = [m.get("name") for m in entry.get("models") or [] if isinstance(m, dict)] \
            if isinstance(entry.get("models"), list) else []
        found.append({"kind": entry["kind"], "url": entry["url"],
                      "models": [m for m in models if valid_model(m)][:500]})
    return found


def detect(sai, addresses=()):
    """The servers found on this machine's loopback and at ADDRESSES (blocking; see detect_argv, parse_detected);
    ValueError with the CLI's message (an older sandbox-ai knows no llm detect)."""
    status, out, err = sai.call(*detect_argv(addresses), timeout=DETECT_SECONDS)
    if status != 0:
        raise ValueError(message(status, out, err))
    return parse_detected(out)


def parse_models(out):
    """[{name, size, loaded, details}] of `sandbox-ai llm models --json`, each checked (a server's answer is
    untrusted); ValueError: not a list. `wizard models --status --json` ({"models": [...], "status": {...}}): its
    models (models_and_status gives both)."""
    return models_and_status(out)[0]


def models_and_status(out):
    """([model], status or None) of `sandbox-ai llm models --json` or `wizard models [--status] --json` (see
    parse_models, parse_status)."""
    try:
        data = json.loads(out or "")
    except (ValueError, RecursionError):
        raise ValueError(printable_text((out or "").strip()[-500:]) or tr("no answer")) from None
    status = None
    if isinstance(data, dict) and isinstance(data.get("models"), list):
        status = parse_status(data.get("status")) if isinstance(data.get("status"), dict) else None
        data = data["models"]
    if not isinstance(data, list):
        raise ValueError(tr("not a list of models"))
    found = []
    for entry in data:
        name = entry.get("name") if isinstance(entry, dict) else None
        if valid_model(name) is None:
            continue
        size, loaded, details = entry.get("size"), entry.get("loaded"), entry.get("details")
        model = {"name": name,
                 "size": size if isinstance(size, int) and not isinstance(size, bool) and size >= 0 else None,
                 "loaded": loaded if isinstance(loaded, bool) else None,
                 "details": printable(details)[:80] if isinstance(details, str) else ""}
        # The further columns (LM Studio, Ollama give them; llm.py's clean_models): only when known.
        for key, limit in (("type", 20), ("arch", 40), ("parameters", 20), ("quantization", 20)):
            value = entry.get(key)
            if isinstance(value, str) and value.strip():
                model[key] = printable(value.strip())[:limit]
        context = entry.get("context")
        if isinstance(context, int) and not isinstance(context, bool) and 0 < context < 1 << 31:
            model["context"] = context
        # What a cloud provider's listing says (llm.py's clean_models): the most tokens of one answer, the prices
        # (USD per million tokens), and False for a model that takes no chat completions.
        output = entry.get("max_output")
        if isinstance(output, int) and not isinstance(output, bool) and 0 < output < 1 << 31:
            model["max_output"] = output
        for key in ("price_in", "price_out"):
            price = entry.get(key)
            if isinstance(price, (int, float)) and not isinstance(price, bool) and 0 <= price < 1e6:
                model[key] = float(price)
        if entry.get("chat") is False:
            model["chat"] = False
        # Ollama: the window it serves the model with and how that was learnt (llm.py's served_windows).
        served = entry.get("served_context")
        if isinstance(served, int) and not isinstance(served, bool) and 0 < served < 1 << 31:
            model["served_context"] = served
        if entry.get("served_how") in SERVED_HOW:
            model["served_how"] = entry["served_how"]
        # What the server says it can do, and Ollama's families (llm.py's clean_models): model_tags reads them.
        for key in ("capabilities", "families"):
            words = entry.get(key)
            if isinstance(words, list):
                model[key] = [printable(w)[:20] for w in words[:8] if isinstance(w, str) and w.strip()]
        found.append(model)
    return found, status


def list_models(sai, name):
    """The models server NAME offers now (blocking); ValueError with the CLI's message (e.g. the server is down)."""
    status, out, err = sai.call(*models_argv(name), timeout=MODELS_SECONDS)
    if status != 0:
        raise ValueError(message(status, out, err))
    return parse_models(out)


# -- what a server has loaded and uses now: sandbox-ai llm status --

STATUS_SECONDS = 45  # `llm status` reads every server at the same time, each request at most 5 s
STATUS_REFRESH = 20  # seconds between two readings while a page shows them
USAGE_COUNTS = ("vram_bytes", "ram_bytes", "vram_total_bytes", "vram_free_bytes", "requests_running",
                "requests_waiting", "slots_total")
USAGE_PERCENTS = ("kv_cache_percent", "cpu_kv_cache_percent")
NOT_REPORTED = {"loaded": N_("the loaded models"), "memory": N_("VRAM/RAM use"), "kv_cache": N_("KV cache"),
                "requests": N_("requests"), "totals": N_("the host's total RAM/VRAM")}
TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


def status_argv(name=None):
    """`sandbox-ai llm status [NAME] --json`: what each server (or NAME) has loaded and uses now."""
    if name is not None and valid_name(name) is None:
        raise ValueError(tr("Not a server's name: {name}", name=printable(name)))
    return ["llm", "status", *([name] if name else []), "--json"]


def whole(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 1 << 62 else None


def parse_status(entry):
    """One server's status as `llm status --json` gives it (or `wizard models --status`'s "status"), checked (it
    holds what a server said): {name, kind, reachable, error, read_at, models, loaded (None: not reported), usage,
    not_reported}; None for what is not a status."""
    if not isinstance(entry, dict):
        return None
    loaded = None
    if isinstance(entry.get("loaded"), list):
        loaded = []
        for item in entry["loaded"][:200]:
            name = item.get("name") if isinstance(item, dict) else None
            if valid_model(name) is None:
                continue
            model = {"name": name}
            for key in ("size", "memory_bytes", "vram_bytes", "ram_bytes"):
                if whole(item.get(key)) is not None:
                    model[key] = item[key]
            if whole(item.get("context")):
                model["context"] = item["context"]
            if isinstance(item.get("expires_at"), str) and item["expires_at"].strip():
                model["expires_at"] = printable(item["expires_at"].strip())[:40]
            if item.get("jit") is True:  # LM Studio loaded it JIT: Auto-Evict may unload it for another model
                model["jit"] = True
            loaded.append(model)
    raw = entry.get("usage") if isinstance(entry.get("usage"), dict) else {}
    usage = {key: raw[key] for key in USAGE_COUNTS if whole(raw.get(key)) is not None}
    usage.update({key: float(raw[key]) for key in USAGE_PERCENTS if isinstance(raw.get(key), (int, float))
                  and not isinstance(raw.get(key), bool) and 0 <= raw[key] <= 100})
    name = entry.get("name") if valid_name(entry.get("name")) else None
    return {"name": name, "kind": entry.get("kind") if entry.get("kind") in {k for k, *_ in KINDS} else None,
            "reachable": entry.get("reachable") if isinstance(entry.get("reachable"), bool) else True,
            "error": printable(entry["error"])[:600] if isinstance(entry.get("error"), str) else "",
            "read_at": entry["read_at"] if isinstance(entry.get("read_at"), str) and TIME.fullmatch(entry["read_at"])
            else "", "models": whole(entry.get("models")), "loaded": loaded, "usage": usage,
            "not_reported": [k for k in entry.get("not_reported") or [] if k in NOT_REPORTED],
            **({"limits": limits} if (limits := limits_text.clean(entry.get("limits"))) else {})}


def parse_statuses(out):
    """{name: status} of `sandbox-ai llm status --json` (it says 1 when a server did not answer, and prints the JSON
    all the same). ValueError: no list in the answer."""
    try:
        data = json.loads(out or "")
    except (ValueError, RecursionError):
        raise ValueError(printable_text((out or "").strip()[-500:]) or tr("no answer")) from None
    if not isinstance(data, list):
        raise ValueError(tr("not a list of servers"))
    found = {}
    for entry in data:
        status = parse_status(entry)
        if status is not None and status["name"]:
            found[status["name"]] = status
    return found


def status_unknown(status, out, err):
    """Why `llm status` gave no list: that host's sandbox-ai does not know it yet (an update), or what it said."""
    if status == 2 and "invalid choice" in (err or ""):
        return tr("The sandbox-ai there does not know llm status yet: update the host (Hosts › Update sandbox-ai).")
    return message(status, out, err)


def usage_parts(usage):
    """The usage numbers as short texts: VRAM (of its total), RAM, free VRAM, KV cache, requests, slots."""
    parts = []
    if "vram_bytes" in usage:
        parts.append(tr("VRAM {size} of {total}", size=size_text(usage["vram_bytes"]),
                        total=size_text(usage["vram_total_bytes"])) if "vram_total_bytes" in usage
                     else tr("VRAM {size}", size=size_text(usage["vram_bytes"])))
    if "ram_bytes" in usage:
        parts.append(tr("RAM {size}", size=size_text(usage["ram_bytes"])))
    if "vram_free_bytes" in usage:
        parts.append(tr("{size} VRAM free", size=size_text(usage["vram_free_bytes"])))
    if "kv_cache_percent" in usage:
        parts.append(tr("KV cache {percent} %", percent=l10n.general(usage['kv_cache_percent'])))
    if "cpu_kv_cache_percent" in usage:
        parts.append(tr("CPU KV cache {percent} %", percent=l10n.general(usage['cpu_kv_cache_percent'])))
    if "requests_running" in usage or "requests_waiting" in usage:
        parts.append(tr("requests: {running} running, {waiting} waiting",
                        running=usage.get("requests_running", "?"), waiting=usage.get("requests_waiting", "?")))
    if "slots_total" in usage:
        parts.append(tr("{count} slots", count=usage["slots_total"]))
    return parts


def loaded_text(model):
    """A loaded model in a few words: its name, the memory it takes (VRAM, RAM) or its size, its context."""
    extra = []
    if "memory_bytes" in model:
        split = [tr("VRAM {size}", size=size_text(model["vram_bytes"]))] if "vram_bytes" in model else []
        split += [tr("RAM {size}", size=size_text(model["ram_bytes"]))] if "ram_bytes" in model else []
        extra.append(tr("{size} in memory", size=size_text(model["memory_bytes"])) +
                     (f": {', '.join(split)}" if split else ""))
    elif "size" in model:
        extra.append(size_text(model["size"]))
    if model.get("context"):
        extra.append(tr("context {tokens}", tokens=model["context"]))
    if model.get("jit"):
        extra.append(tr("JIT: LM Studio may unload it when another sandbox's model is loaded (Auto-Evict; Help › "
                        "Keeping models loaded on the server)"))
    return model["name"] + (f" ({'; '.join(extra)})" if extra else "")


def status_text(status, name=None):
    """STATUS (parse_status) in one line: what is loaded (with sizes), the usage, what the server does not report.
    NAME: said first."""
    if status is None:
        return ""
    head = f"{name}: " if name else ""
    if not status["reachable"]:
        return head + tr("not reachable: {error}", error=status["error"] or "?")
    parts = []
    if status["loaded"] is None:
        parts.append(tr("what is loaded is not reported"))
    elif not status["loaded"]:
        parts.append(tr("no model loaded"))
    else:
        parts.append(tr("loaded: {models}", models=", ".join(loaded_text(m) for m in status["loaded"][:4])
                        + (" …" if len(status["loaded"]) > 4 else "")))
    parts += usage_parts(status["usage"])
    missing = [tr(NOT_REPORTED[key]) for key in status["not_reported"] if key not in ("loaded", "totals")]
    if missing:
        parts.append(tr("not reported: {what}", what=", ".join(missing)))
    return head + " · ".join(parts)


def limits_lines(accounts):
    """The lines of the limits an LLM server's account has left (the tooltip): each account, its line and when it was seen,
    and what an active poll found (when, whether it worked; an unofficial endpoint said so)."""
    lines = []
    for account in accounts or []:
        seen = f" ({tr('seen {time}', time=l10n.day_time(account['seen_at']))})" if account.get("seen_at") else ""
        lines.append(f"{account['label']}: {account['line'] or tr('no limits seen')}{seen}")
        for ident, probe in sorted(account.get("probes", {}).items()):
            when = l10n.day_time(probe["at"]) if probe.get("at") else "?"
            lines.append("  " + (tr("active poll {name}: asked {time}", name=ident, time=when) if probe["ok"] else
                                  tr("active poll {name}: failed {time}: {error}", name=ident, time=when,
                                     error=probe["error"] or "?"))
                         + (" " + tr("(unofficial endpoint)") if probe.get("unofficial") else ""))
    return lines


def status_detail(status):
    """STATUS in lines (a tooltip): each loaded model, the usage, when it was read, what its API does not report."""
    if status is None:
        return ""
    if not status["reachable"]:
        return tr("not reachable: {error}", error=status["error"] or "?")
    lines = [tr("Loaded: {model}", model=loaded_text(m)) + (f" · {tr('unloaded at {time}', time=m['expires_at'])}"
                                                             if m.get("expires_at") else "")
             for m in status["loaded"] or []]
    lines += usage_parts(status["usage"])
    if status["read_at"]:
        lines.append(tr("read at {time} (UTC)", time=status["read_at"][11:19]))
    missing = [tr(NOT_REPORTED[key]) for key in status["not_reported"]]
    if missing:
        lines.append(tr("Not reported by its API: {what}", what=", ".join(missing)))
    if status["kind"] == "llamacpp" and "requests_waiting" not in status["usage"]:
        lines.append(tr("llama-server --metrics also reports the requests waiting."))
    return "\n".join(lines)


def llm_name_of(value):
    """The server's name of --llm NAME[:MODEL] as a start records it (sandbox-ai list --json: "llm"), or None."""
    name, _, _ = (value or "").partition(":") if isinstance(value, str) else ("", "", "")
    return valid_name(name) or None


# -- which agent can use which server --

def usable_by(endpoint, agent):
    """Whether AGENT can use ENDPOINT (as `llm list --json` says in "agents"; Codex and OpenCode any server)."""
    agents = endpoint.get("agents")
    if isinstance(agents, list):
        return agent in agents
    return agent != "claude" or endpoint.get("kind") in ("ollama", "lmstudio", "llamacpp", "vllm") or \
        bool(endpoint.get("anthropic"))


def agent_hint(endpoint, agent, sai=None):
    """Why AGENT cannot use ENDPOINT (sandbox-ai's own words when its llm module loads), or ""."""
    if usable_by(endpoint, agent):
        return ""
    problem = provider_problem(endpoint, agent)  # a cloud provider's own reason (llm providers: agents.AGENT.note)
    if problem:
        return problem
    try:
        problem = sai.module("llm").agent_problem(endpoint, agent) if sai is not None else None
        if problem:
            return printable_text(problem)
    except Exception as _exc:  # noqa: BLE001 - an entry the module cannot read: the short form
        applog.swallowed("wizard_llm", "agent_hint: an entry the module cannot read: the short form", _exc)
    if agent == "claude":
        return tr("Claude Code needs a server with the Anthropic Messages API (Ollama, LM Studio, llama.cpp, vLLM, or "
                  "an OpenAI-compatible one added with --anthropic); Codex and OpenCode can use this one.")
    return tr("{agent} cannot use this server.", agent=agent)


def loopback(endpoint):
    """Whether ENDPOINT is on this machine's loopback (127.0.0.1, localhost, [::1]): only the Podman backend reaches
    it (the launcher opens it with --allow-host-port), Bubblewrap does not."""
    match = URL.fullmatch(str((endpoint or {}).get("url") or ""))
    host = match[1].strip("[]").lower() if match else ""
    return host in ("localhost", "::1") or host.startswith("127.")


def bare_name_works(endpoint):
    """Whether --llm NAME alone (no :MODEL) starts with ENDPOINT: it has a default model (llm add --model), or it
    listed at most one model when it was last checked (none listed: not known, the launcher tells). With several
    models and no default the launcher refuses NAME and asks for NAME:MODEL."""
    models = [m for m in endpoint.get("models") or [] if valid_model(m)] if isinstance(endpoint.get("models"), list) \
        else []
    return bool(endpoint.get("model")) or len(models) <= 1


def placeholder_choices(endpoint):
    """What an <llm:...> placeholder may take for ENDPOINT: its name when that alone starts (bare_name_works: the
    server's default or only model), then NAME:MODEL for each model it listed when it was last checked."""
    name = valid_name(endpoint.get("name"))
    if name is None:
        return []
    models = [m for m in endpoint.get("models") or [] if valid_model(m)] if isinstance(endpoint.get("models"), list) \
        else []
    return ([name] if bare_name_works(endpoint) else []) + [f"{name}:{model}" for model in models]


def endpoint_row(endpoint):
    """[name, kind, URL, agents] as the server list shows them."""
    agents = endpoint.get("agents")
    return [printable(endpoint.get("name", ""))[:64], kind_label(endpoint.get("kind")) or "?",
            printable(str(endpoint.get("url") or ""))[:300],
            ", ".join(a for a in agents if isinstance(a, str)) if isinstance(agents, list) else "?"]


def endpoint_detail(endpoint):
    """The kind, URL and VPN of ENDPOINT in one line (a tooltip)."""
    return " · ".join(printable(str(endpoint.get(k))) for k in ("kind", "url", "vpn") if endpoint.get(k))


# -- what goes on the board --

def llm_value(name, model=""):
    """--llm's value NAME[:MODEL[,MODEL...]] (ValueError for a name or model that cannot be passed on)."""
    if valid_name(name) is None:
        raise ValueError(tr("Not a server's name: {name}", name=printable(name)))
    if model and valid_models(model) is None:
        raise ValueError(tr("Not a model name: {model}", model=printable(model)))
    return f"{name}:{model}" if model else name


def parse_value(value):
    """(name, model) of --llm NAME[:MODEL[,MODEL...]] (a model may hold ':' itself: qwen2.5-coder:7b; MODEL is all
    the models named, comma-separated); ("", "") if invalid."""
    name, _, model = str(value or "").partition(":")
    if valid_name(name) is None or (model and valid_models(model) is None):
        return "", ""
    return name, model


def chosen_model(endpoint, model, listed=()):
    """The model for --llm: the one chosen or typed; "" when the server's default (llm add --model) will do; the
    only one listed; ValueError when a start would not know which (the launcher asks for NAME:MODEL then)."""
    model = (model or "").strip()
    if model:
        if valid_models(model) is None:
            raise ValueError(tr("Not a model name: {model}", model=printable(model)))
        return model
    if (endpoint or {}).get("model"):
        return ""
    names = [m["name"] if isinstance(m, dict) else m for m in listed or (endpoint or {}).get("models") or []]
    names = [n for n in names if isinstance(n, str) and valid_model(n)]
    if len(names) == 1:
        return names[0]
    raise ValueError(tr("Choose or type a model: {name} has no default model, so a start needs one.",
                        name=printable((endpoint or {}).get("name", ""))))


def options(choice):
    """The launcher options of CHOICE ({name, model, only}, or None for the agent's own provider)."""
    if not choice:
        return []
    return ["--llm", llm_value(choice["name"], choice.get("model") or "")] + \
        (["--no-provider-defaults"] if choice.get("only") else []) + \
        (["--use-case", str(choice["use_case"])] if choice.get("use_case") else [])


def apply(board, choice):
    """Put CHOICE on BOARD (a board.Board): the LLM server node with --llm NAME[:MODEL] (for whichever agent the
    board has) and --use-case when CHOICE has a use_case (an empty one takes the board's away: the existing project's
    use case let go; a choice without the key leaves it), --no-provider-defaults on the network node as "only this
    server" says, and the agent node's own model removed (the model is the server's: the launcher refuses --model
    with --llm). None leaves the board."""
    if not choice:
        return board
    value = llm_value(choice["name"], choice.get("model") or "")
    node = board.first("llm") or board.add("llm")
    node.props["--llm"] = value
    if choice.get("use_case"):  # the wizard's use case (a choice without one leaves the board's as it is)
        node.props["--use-case"] = str(choice["use_case"])
    elif "use_case" in choice:  # "none" chosen for a project that had one
        node.props.pop("--use-case", None)
    agent = board.first("agent")
    if agent is not None:
        if agent.id not in [a for a, b in board.edges if b == node.id]:
            board.connect(agent.id, node.id)
        agent.props.pop("model", None)
    network = board.first("network") or board.add("network")
    if choice.get("only"):
        network.props["--no-provider-defaults"] = True
    else:
        network.props.pop("--no-provider-defaults", None)
    return board


def clear(board):
    """Take an own server off BOARD (the agent's provider again): the LLM server node and --no-provider-defaults."""
    node = board.first("llm")
    if node is not None:
        board.remove(node.id)
    network = board.first("network")
    if network is not None:
        network.props.pop("--no-provider-defaults", None)
    return board


def used_model(board, endpoints):
    """(model, source) the agent of BOARD works with through its model server (--llm), as far as known here: the
    model named in --llm NAME:MODEL ("named"), else the server's default (llm add --model: "default"), else the one
    model it listed ("only"); ("", "unknown") when the server decides (several models and no default: the launcher
    asks for NAME:MODEL; none listed yet: not known). None without a model server."""
    if not uses_server(board):
        return None
    name, model = parse_value(board.first("llm").props.get("--llm"))
    if model:
        return model, "named"
    endpoint = next((e for e in endpoints or [] if isinstance(e, dict) and e.get("name") == name), None)
    if endpoint is None:
        return "", "unknown"
    if valid_model(str(endpoint.get("model") or "")):
        return str(endpoint["model"]), "default"
    models = [m for m in endpoint.get("models") or [] if valid_model(m)] if isinstance(endpoint.get("models"), list) \
        else []
    return (models[0], "only") if len(models) == 1 else ("", "unknown")


def uses_server(board):
    """Whether BOARD starts with --llm (a value or a placeholder still to fill in): no --model then."""
    node = board.first("llm")
    return node is not None and board.connected(node) and bool(str(node.props.get("--llm") or "").strip())


def from_board(board):
    """The choice ({name, model, only}, and use_case when the LLM part has --use-case) a board holds already (an
    existing project's --llm), or None."""
    node = board.first("llm")
    if node is None or not board.connected(node):
        return None
    name, model = parse_value(node.props.get("--llm"))
    if not name:
        return None
    network = board.first("network")
    choice = {"name": name, "model": model, "only": bool(network and network.props.get("--no-provider-defaults"))}
    if node.props.get("--use-case"):
        choice["use_case"] = str(node.props["--use-case"])
    return choice


# -- the "Model" choice beside the agent (the launch page, the board's agent node) --

def launcher_takes_name(endpoint):
    """Whether the launcher starts with --llm NAME alone for ENDPOINT: it has a default model (llm add --model) or
    exactly one model is known (listed at its last check, or asked now). With none known it asks for NAME:MODEL."""
    models = [m for m in endpoint.get("models") or [] if valid_model(m)] if isinstance(endpoint.get("models"), list) \
        else []
    return bool(endpoint.get("model")) or len(models) == 1


def no_models_hint(endpoint):
    """Why a registered server is shown but not offered: no model of it is known (it has no default model, it listed
    none at its last check, and it did not answer now), and how to change that."""
    name = printable(str(endpoint.get("name") or ""))[:64]
    if endpoint.get("answered") is False:
        return tr("No models known: the server did not answer - start it, or: sandbox-ai llm check {name}",
                  name=name)
    return tr("No models known yet: start the server and read its models (sandbox-ai llm check {name}), or give it "
              "a default model (sandbox-ai llm add {name} ... --model MODEL)", name=name)


def model_choices(endpoints, agent, sai=None):
    """[(label, value, hint)] for the Model choice beside AGENT: the agent's own provider first (value ""), then EVERY
    registered server: as NAME where the launcher takes that alone (its default or only model: launcher_takes_name),
    and as NAME:MODEL for each model known (listed at its last check, or asked now). A server with no model known is
    still listed - by its name, with no_models_hint (it did not answer, or was never checked). HINT says why AGENT
    cannot use that entry ("" when it can): such an entry is shown, not offered."""
    found = [(tr("the agent's provider (cloud)"), "", "")]
    for endpoint in endpoints or []:
        if not isinstance(endpoint, dict):
            continue
        name = valid_name(endpoint.get("name"))
        if name is None:
            continue
        hint = agent_hint(endpoint, agent, sai)
        kind = kind_label(endpoint.get("kind"))
        values = [value for value in placeholder_choices(endpoint) if value != name or launcher_takes_name(endpoint)]
        if not values:
            label = f"{name} ({kind})" if kind else name
            found.append((tr("{server} - no models known", server=label), name, hint or no_models_hint(endpoint)))
            continue
        info = endpoint.get("model_info") if isinstance(endpoint.get("model_info"), dict) else {}
        for value in values:
            label = f"{value} ({kind})" if value == values[0] and kind else value
            _, model = parse_value(value)
            if model and not_chat(info.get(model)):  # an embedding or moderation model: no chat, so no agent
                found.append((label + " - " + tr("no chat"), value, hint or tr(
                    "It takes no chat completions: no agent can use it.")))
                continue
            if model and no_tools(info.get(model), bool(endpoint.get("provider"))):
                label += " - " + tr("no tool calling")  # the agents work through tool calls: marked, not refused
            found.append((label, value, hint))
    return found


def choice_of(value, only=False):
    """The choice ({name, model, only}) of a Model value NAME[:MODEL] ("" or an invalid one: None, the agent's
    provider)."""
    name, model = parse_value(value)
    return {"name": name, "model": model, "only": bool(only)} if name else None


def form_values(values, choice):
    """The launch page's form VALUES ({option: value}) with CHOICE: --llm NAME[:MODEL], --no-provider-defaults as
    "only this server" says, --model emptied (the launcher refuses it with --llm: the model is the server's); None
    (the agent's provider) empties --llm and --no-provider-defaults."""
    values = dict(values)
    if choice:
        values["--llm"] = llm_value(choice["name"], choice.get("model") or "")
        values["--no-provider-defaults"] = bool(choice.get("only"))
        if "--model" in values:
            values["--model"] = ""
    else:
        values["--llm"] = ""
        values["--no-provider-defaults"] = False
    return values


def from_values(values):
    """The choice the form VALUES hold (--llm and --no-provider-defaults), or None."""
    return choice_of(str((values or {}).get("--llm") or "").strip(), (values or {}).get("--no-provider-defaults"))


def prefilled(preset, choice, endpoint=None):
    """{marker: value} for the <llm:...> placeholders of PRESET from the wizard's CHOICE (NAME[:MODEL]), and for a
    VPN placeholder that follows one of them the VPN profile ENDPOINT (the chosen server) is reached through
    ({} without a choice)."""
    if not choice or preset is None:
        return {}
    value = llm_value(choice["name"], choice.get("model") or "")
    found = {p.marker: value for p in preset.placeholders if p.kind == "llm"}
    vpn = (endpoint or {}).get("vpn")
    if isinstance(vpn, str) and VPN.fullmatch(vpn):
        found.update({p.marker: vpn for p in preset.placeholders if p.follows in found})
    return found


def needs_form(preset, values):
    """Whether PRESET leaves something to ask for once VALUES ({marker: value}) are filled in."""
    return any(p.marker not in values for p in getattr(preset, "placeholders", ()) or ())


# -- the LLM servers page's dialog: a name as it is typed, every option of llm add, an edit kept by --replace --

NAME_LIMIT = 32
NAME_CHAR = re.compile(r"[A-Za-z0-9_-]")
HEADER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,63}")  # llm.py's HEADER
RESERVED_HEADERS = {"host", "content-length", "transfer-encoding", "connection", "upgrade", "te", "trailer"}
NAME_EXAMPLE = "lmstudio"  # the same in every language


def char_name(char):
    """CHAR as a message names it: '.', a space, or U+0009 for one that does not print."""
    if char == " ":
        return tr("a space")
    return f"'{char}'" if char.isprintable() else f"U+{ord(char):04X}"


def name_problem(name):
    """Why NAME cannot be a server's name, naming what is wrong (the first character that cannot be in it, a first
    character that may not come first, the length), or None. As sandbox-ai llm checks it: 1-32 of A-Z, a-z, 0-9,
    '_' and '-', the first a letter or a digit (so a name may start with digits: 4090-box)."""
    name = name if isinstance(name, str) else ""
    if not name:
        return tr("Give the server a name: 1-32 letters, digits, '_' or '-', e.g. {example}.", example=NAME_EXAMPLE)
    bad = next((char for char in name if not NAME_CHAR.fullmatch(char)), None)
    if bad is not None:
        return tr("Not allowed in a server's name: {char}. A name holds only the letters A-Z and a-z, digits, '_' "
                  "and '-' (a digit may come first).", char=char_name(bad))
    if name[0] in "-_":
        return tr("A server's name starts with a letter or a digit, not '{char}'.", char=name[0])
    if len(name) > NAME_LIMIT:
        return tr("A server's name is at most 32 characters; this one has {count}.", count=len(name))
    return None


def suggest_name(name):
    """A valid name close to NAME (an accented letter without its accent, each other character that cannot be in a
    name as '-', no '-' or '_' first, at most 32 characters), or None when there is none or NAME is valid already."""
    if not isinstance(name, str) or valid_name(name):
        return None
    out = []
    for char in name:
        plain = unicodedata.normalize("NFKD", char).encode("ascii", "ignore").decode()
        out.append(plain if plain and all(NAME_CHAR.fullmatch(c) for c in plain) else "-")
    text = re.sub(r"-{2,}", "-", "".join(out)).lstrip("-_")[:NAME_LIMIT].rstrip("-")
    return text if valid_name(text) and text != name else None


def server_argv(fields):
    """The arguments of `sandbox-ai llm add` for FIELDS ({name, kind, url, model, vpn, secret, anthropic, headers,
    ca, insecure, replace}: the LLM servers page's dialog), each value checked as sandbox-ai llm checks it and none
    that reads as an option; ValueError says what is wrong. Keys are never among them."""
    name = valid_name(fields.get("name"))
    if name is None:
        raise ValueError(name_problem(fields.get("name")) or tr("Not a server's name: {name}",
                                                                 name=printable(fields.get("name"))))
    provider = fields.get("provider")
    kind = fields.get("kind")
    if provider:
        # A cloud provider's preset (sandbox-ai 0.2.72): its kind, Anthropic API and key secret come from sandbox-ai;
        # only what differs from the preset goes along (the URL, the secret's name).
        if not isinstance(provider, str) or not PROVIDER_ID.fullmatch(provider):
            raise ValueError(tr("Not a provider: {name}", name=printable(provider)))
        kind = "openai-compatible"
    elif kind not in [key for key, _, _ in KINDS]:
        raise ValueError(tr("Choose the kind of server."))
    url = fields.get("url") or ""
    if not URL.fullmatch(url):
        raise ValueError(tr("The URL is http(s)://HOST[:PORT][/PREFIX], without user, query or fragment."))
    if provider:
        args = provider_add_argv(name, provider)
        if url != (fields.get("preset_url") or ""):
            args += ["--url", url]
    else:
        args = ["llm", "add", name, "--kind", kind, "--url", url]
    model = fields.get("model")
    if model:
        if valid_model(model) is None:
            raise ValueError(tr("Not a model name: {model}", model=printable(model)))
        args += ["--model", model]
    vpn = fields.get("vpn")
    if vpn:
        if vpn.startswith("-") or not VPN.fullmatch(vpn):
            raise ValueError(tr("Not a VPN profile's name: {name}", name=printable(vpn)))
        args += ["--vpn", vpn]
    secret = fields.get("secret")
    if secret:
        if not SECRET.fullmatch(secret):
            raise ValueError(tr("A secret's name is letters, digits and '_', not starting with a digit."))
        if not provider or secret != (fields.get("preset_secret") or ""):
            args += ["--api-key-secret", secret]
    if fields.get("anthropic") and kind == "openai-compatible" and not provider:
        args.append("--anthropic")
    translate = fields.get("translate")
    if translate is not None and translate not in TRANSLATE_VALUES:
        raise ValueError(tr("The API translation is automatic, always or never."))
    # (a new server: only a choice that differs from the default; an edited or replaced one: always, so that
    # "automatic" takes an earlier "always" back - `llm add --replace` keeps what it is not told)
    if translate in ("always", "never") or (translate == "auto" and fields.get("replace")):
        args += ["--translate", translate]
    for pair in (fields.get("headers") or "").replace(",", " ").split():
        header, sep, secret = pair.partition("=")
        if not sep or not HEADER.fullmatch(header) or header.lower() in RESERVED_HEADERS or not SECRET.fullmatch(secret):
            raise ValueError(tr("A header from a secret is HEADER=SECRET (a header name, a secret's name): {value}",
                                value=printable(pair)))
        args.append(f"--header-secret={header}={secret}")
    ca = fields.get("ca")
    if ca:
        if not ca.startswith("/") or "\0" in ca or not ca.isprintable():
            raise ValueError(tr("Give the CA as the absolute path of a file."))
        args.append(f"--ca={ca}")
    elif fields.get("no_ca") and fields.get("replace"):
        args.append("--no-ca")  # the CA an edited server has is dropped (--replace keeps it otherwise)
    if fields.get("insecure"):
        args.append("--insecure-http")
    if fields.get("replace"):
        args.append("--replace")
    return args


def parse_show(out):
    """The endpoint of `sandbox-ai llm show NAME --json` (a dict with a valid name); ValueError otherwise."""
    try:
        data = json.loads(out or "")
    except (ValueError, RecursionError):
        raise ValueError(printable_text((out or "").strip()[-500:]) or tr("no answer")) from None
    if not isinstance(data, dict) or valid_name(data.get("name")) is None:
        raise ValueError(tr("not an LLM server"))
    return data


def fields_of(view):
    """The dialog's FIELDS (see server_argv) of an endpoint as `llm show NAME --json` gives it, with replace on: what
    `llm add NAME ... --replace` needs to keep every setting it has. The CA is not among them: the store holds only a
    copy of it, which `llm add --replace` keeps by itself (without --ca; --no-ca drops it), so "has_ca" only says
    there is one, and a path typed into the dialog replaces it."""
    def text(key):
        value = view.get(key)
        return value if isinstance(value, str) else ""
    headers = view.get("headers") if isinstance(view.get("headers"), dict) else {}
    return {"name": text("name"), "kind": text("kind"), "url": text("url"), "model": text("model"),
            "vpn": text("vpn"), "secret": text("api_key_secret"),
            "anthropic": view.get("anthropic") is True and view.get("kind") == "openai-compatible",
            "translate": view.get("translate") if view.get("translate") in TRANSLATE_VALUES else "auto",
            "headers": " ".join(f"{h}={s}" for h, s in sorted(headers.items()) if isinstance(h, str) and
                                isinstance(s, str)),
            "ca": "", "has_ca": bool(view.get("ca")), "insecure": view.get("insecure_http") is True,
            "replace": True}


FIELD_LABELS = (("kind", N_("Kind")), ("url", N_("URL")), ("model", N_("Default model")), ("vpn", N_("VPN profile")),
                ("anthropic", N_("Anthropic Messages API")), ("translate", N_("API translation")),
                ("secret", N_("Key secret")),
                ("headers", N_("Headers from secrets")), ("ca", N_("CA certificate")),
                ("insecure", N_("Plain http outside the local networks")))


def changes(old, new):
    """["Label: old → new"] for each field of the dialog that NEW changes from OLD (both as fields_of gives them)."""
    def shown(value):
        if isinstance(value, bool):
            return tr("yes") if value else tr("no")
        return printable(str(value)) if value else tr("none")
    found = []
    for key, label in FIELD_LABELS:
        before, after = old.get(key), new.get(key)
        if key == "ca" and old.get("has_ca"):
            # The endpoint has a CA and `llm add --replace` keeps it: only a file named in the dialog replaces it.
            if (after or "").strip():
                found.append(f"{tr(label)}: {tr('the CA kept now')} \u2192 {printable(str(after))}")
            elif new.get("no_ca"):
                found.append(f"{tr(label)}: {tr('the CA kept now')} \u2192 {tr('none')}")
            continue
        if isinstance(before, bool) or isinstance(after, bool):
            before, after = bool(before), bool(after)
        else:
            before, after = (before or "").strip(), (after or "").strip()
        if before != after:
            found.append(f"{tr(label)}: {shown(before)} → {shown(after)}")
    return found


# -- what a model can do, how big it is: the tags, sorts and filters of the model choosers (model_picker.py) --

TAGS = (("text", N_("text")), ("code", N_("code")), ("vision", N_("vision")), ("image", N_("image generation")),
        ("embedding", N_("embedding")), ("reasoning", N_("reasoning")))
# A model's name says what it is when its server does not (the fallback of model_tags).
NAME_TAGS = (("vision", re.compile(r"(?i)(?:^|[-_./:])(?:vl|vlm|vision|llava|pixtral|moondream|minicpm-v|"
                                   r"bakllava|qwen\d*(?:\.\d+)?-?vl|gemma3|llama3\.2-vision)(?:$|[-_./:\d])")),
             ("code", re.compile(r"(?i)(?:coder|codestral|starcoder|codellama|codegemma|devstral|code(?:$|[-_.:]))")),
             ("image", re.compile(r"(?i)(?:diffusion|sdxl|(?:^|[-_/])flux(?:$|[-_.:])|dall-?e|imagen|kandinsky)")),
             ("embedding", re.compile(r"(?i)(?:embed|(?:^|[-_/])bge(?:$|[-_.:])|(?:^|[-_/])e5(?:$|[-_.:])|"
                                      r"minilm|gte-)")),
             ("reasoning", re.compile(r"(?i)(?:(?:^|[-_/:])r1(?:$|[-_.:])|reason|think|qwq|(?:^|[-_/])o[134]"
                                      r"(?:$|[-_.:])|magistral)")))
FAMILY_TAGS = {"clip": "vision", "mllama": "vision", "bert": "embedding", "nomic-bert": "embedding"}
PARAMS = re.compile(r"(?i)^\s*(?:(\d+)\s*x\s*)?(\d+(?:\.\d+)?)\s*([kmbt])\b")
PARAMS_IN_NAME = re.compile(r"(?i)(?:^|[-_:/])(?:(\d+)x)?(\d+(?:\.\d+)?)([mb])(?:$|[-_.:])")


def model_tags(model):
    """What MODEL (parse_models' entry, or only its name) is for, as TAGS' keys: what its server says (capabilities,
    LM Studio's type vlm, Ollama's families clip/bert), else what its name says (-vl, coder, diffusion, embed, r1 ...);
    text unless it is only an embedding or image model."""
    model = model if isinstance(model, dict) else {"name": str(model or "")}
    found = set(c for c in model.get("capabilities") or [] if c in dict(TAGS))
    if str(model.get("type") or "").lower() == "vlm":
        found.add("vision")
    if str(model.get("type") or "").lower() in ("embedding", "embeddings"):
        found.add("embedding")
    found |= {FAMILY_TAGS[f.lower()] for f in model.get("families") or [] if f.lower() in FAMILY_TAGS}
    name = str(model.get("name") or "")
    found |= {tag for tag, pattern in NAME_TAGS if pattern.search(name)}
    if not found & {"embedding", "image"} or found & {"code", "reasoning", "vision"}:
        found.add("text")
    return [key for key, _ in TAGS if key in found]


def parameter_billions(model):
    """MODEL's parameter count in billions (7.0 for "7B", 0.35 for "350M", 56.0 for "8x7B"), from its server's
    "parameters", else from its name (qwen2.5-coder:7b, llama-3.1-70b); None when neither says it."""
    model = model if isinstance(model, dict) else {"name": str(model or "")}
    match = PARAMS.match(str(model.get("parameters") or ""))
    if match is None:
        found = PARAMS_IN_NAME.findall(str(model.get("name") or "").split("/")[-1])
        match = found[-1] if found else None
        if match is None:
            return None
        count, number, unit = match
    else:
        count, number, unit = match.groups()
    value = float(number) * (int(count) if count else 1)
    return round(value * {"k": 1e-6, "m": 1e-3, "b": 1.0, "t": 1e3}[unit.lower()], 6)


def picker_rows(endpoints, agent, sai=None):
    """The entries a model picker offers (model_choices) with what is known of each model: [{"label", "value",
    "hint", "server", "model", "tags", "params" (billions or None), "size" (bytes or None), "support" (the traffic
    light of sandbox-ai's research: model_profile.support_of, None without SAI or a model)}]. A server's details come
    from its models' answer (host_llm_servers: "model_info"); a value without a model (the server's name, the agent's
    provider) has no tags."""
    from . import model_profile as MP
    info = {}
    for endpoint in endpoints or []:
        if isinstance(endpoint, dict) and isinstance(endpoint.get("model_info"), dict):
            info[endpoint.get("name")] = endpoint["model_info"]
    rows = []
    for label, value, hint in model_choices(endpoints, agent, sai):
        server, model = parse_value(value) if value else (None, None)
        details = (info.get(server) or {}).get(model) if model else None
        details = details if isinstance(details, dict) else ({"name": model} if model else None)
        size = details.get("size") if details else None
        cloud = bool(next((e.get("provider") for e in endpoints or [] if isinstance(e, dict)
                           and e.get("name") == server), None))
        rows.append({"label": label, "value": value, "hint": hint, "server": server or "", "model": model or "",
                     "no_tools": bool(details and no_tools(details, cloud)),
                     "tags": model_tags(details) if details else [],
                     "params": parameter_billions(details) if details else None,
                     "size": size if isinstance(size, int) and not isinstance(size, bool) else None,
                 "support": MP.support_of(sai, model) if model and sai is not None else None})
    return rows


def sort_rows(rows, by):
    """ROWS (picker_rows) by "name", "params" (largest first; unknown last) or "size" (largest first; unknown last);
    the agent's own provider stays first."""
    first = [r for r in rows if not r["value"]]
    rest = [r for r in rows if r["value"]]
    if by == "params":
        rest.sort(key=lambda r: (r["params"] is None, -(r["params"] or 0), r["value"].lower()))
    elif by == "size":
        rest.sort(key=lambda r: (r["size"] is None, -(r["size"] or 0), r["value"].lower()))
    else:
        rest.sort(key=lambda r: r["value"].lower())
    return first + rest


def filter_rows(rows, text="", tag=""):
    """ROWS whose label or value holds every word of TEXT (any case, any order: "qwen 30b") and, with TAG, that have
    it."""
    words = (text or "").lower().split()
    return [r for r in rows if all(word in r["label"].lower() or word in r["value"].lower() for word in words)
            and (not tag or tag in r["tags"])]


def params_label(value):
    if value is None:
        return ""
    return f"{value * 1000:.0f}M" if value < 1 else f"{value:.1f}B".replace(".0B", "B")


# -- a server's models as a table --

MODEL_COLUMNS = (("name", N_("Name")), ("loaded", N_("Loaded")), ("type", N_("Type")), ("parameters", N_("Params")),
                 ("quantization", N_("Quant")), ("context", N_("Context")), ("abilities", N_("Abilities")),
                 ("max_output", N_("Max output")), ("price", N_("USD per M tokens (in / out)")), ("size", N_("Size")),
                 ("support", N_("Support")))  # the traffic light (model_profile.support_of): last
ABILITIES = (("tools", N_("tools")), ("vision", N_("vision")), ("reasoning", N_("reasoning")))


def no_tools(model, cloud=False):
    """True when a listing says MODEL cannot call tools: the agents work through tool calls, so such a model starts
    but does little. Only for a cloud provider's listing (CLOUD), whose capabilities are complete: a local server's
    list of capabilities says nothing about the ones it leaves out."""
    caps = model.get("capabilities") if isinstance(model, dict) else None
    return bool(cloud and isinstance(caps, list) and caps and "tools" not in caps)


def not_chat(model):
    """True for a model its provider lists as taking no chat completions (an embedding or moderation model)."""
    return isinstance(model, dict) and model.get("chat") is False


def price_text(model):
    """"in / out" in USD per million tokens as the provider lists them ("" without any)."""
    low, high = model.get("price_in"), model.get("price_out")
    if low is None and high is None:
        return ""
    return " / ".join(l10n.decimal(p, 4, trim=True) if p is not None else "?" for p in (low, high))


def size_text(value):
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return ""
    for unit, factor in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if value >= factor:
            return f"{l10n.decimal(value / factor, 1)} {unit}"
    return f"{value} B"


# How the window Ollama serves a model with was learnt (`llm models --json`'s served_how).
SERVED_HOW = {"loaded": N_("as it is loaded"), "modelfile": N_("its Modelfile's num_ctx")}
SERVED_DEFAULT = N_("Ollama's default window for a model that is not loaded (OLLAMA_CONTEXT_LENGTH on the server; "
                    "its API does not say it): the start learns it by loading the model")
SERVED_HOW["default"] = SERVED_DEFAULT


def served_text(model):
    """The window Ollama serves MODEL (parse_models' entry) with, in words with how it was learnt; "" when the
    listing does not say (another kind of server)."""
    how = model.get("served_how")
    if how == "default" and not model.get("served_context"):
        return tr(SERVED_DEFAULT)
    if model.get("served_context") and how in SERVED_HOW:
        return tr("{tokens} tokens, as Ollama serves it ({how})", tokens=model["served_context"],
                  how=tr(SERVED_HOW[how]))
    return ""


def model_cell(model, key):
    """(text, sort value) of column KEY for MODEL (parse_models' entry). Context: the server's (LM Studio's, vLLM's
    ...), else the window Ollama serves it with (served_text says how), "default" for Ollama's own default."""
    value = model.get(key)
    if key == "support":  # the traffic light of the research: green first, then yellow, red, no data yet
        from . import model_profile as MP
        if not isinstance(value, dict):
            return "", 9
        return MP.light_label(value), ("green", "yellow", "red", "grey").index(value.get("light", "grey")) \
            if value.get("light") in ("green", "yellow", "red", "grey") else 3
    if key == "loaded":
        text = {True: tr("yes"), False: tr("no")}.get(value, "") if isinstance(value, bool) else ""
        return text, {True: 0, False: 1}.get(value, 2) if isinstance(value, bool) else 2
    if key == "context":
        value = value or model.get("served_context")
        if not value and model.get("served_how") == "default":
            return tr("default"), 0
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            return "", -1
        return (f"{value // 1024}k" if value >= 1024 else str(value)), value
    if key == "size":
        return size_text(value), value if isinstance(value, int) and not isinstance(value, bool) else -1
    if key == "abilities":
        caps = model.get("capabilities") if isinstance(model.get("capabilities"), list) else []
        words = [tr(label) for word, label in ABILITIES if word in caps]
        if not_chat(model):
            words = [tr("no chat")]
        return ", ".join(words), len(words)
    if key == "max_output":
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            return "", -1
        return (f"{value // 1024}k" if value >= 1024 else str(value)), value
    if key == "price":
        return price_text(model), model.get("price_out") if isinstance(model.get("price_out"), float) else -1
    text = printable(value) if isinstance(value, str) else ""
    return text, text.lower()


def model_columns(models):
    """The columns (key, title) a table of MODELS shows: the name, and each other column some model has a value in."""
    return [(key, title) for key, title in MODEL_COLUMNS
            if key == "name" or any(model_cell(m, key)[0] for m in models)]


def model_order(models):
    """MODELS loaded first, then by name (as `llm models --sort loaded` lists them)."""
    return sorted(models, key=lambda m: ({True: 0, False: 1}.get(m.get("loaded"), 2), str(m.get("name", ""))))


# -- the models of a server not registered yet: sandbox-ai wizard models --

# The kinds `sandbox-ai wizard models --kind` knows (wizard.py's SERVERS): an OpenAI-compatible server is not among
# them, so that one is reached with `llm check` once it is saved.
PROBE_KINDS = ("ollama", "lmstudio", "llamacpp", "vllm")
PROBE_SECONDS = 60


def probe_argv(kind, url, secret=None, insecure=False, status=False, ca=None, ca_of=None):
    """`sandbox-ai wizard models --kind KIND --url URL [--ca FILE | --ca-of NAME] [--api-key-secret SECRET
    [--insecure-http]] --sort loaded --json` for a server at URL that is not registered anywhere: it lists the models
    and stores nothing (https and a path prefix included). CA: the PEM file (on the host asked) that signed its
    certificate; CA_OF: the saved server whose CA an edit keeps (the field left empty), as the web sends it - both
    only for https (review 6 N3: a server behind a private CA failed every test). SECRET: the secret (of that host) whose key goes with the request, named, never the key;
    sandbox-ai refuses to send it over plain http to a public address unless INSECURE (--insecure-http, asked first:
    llm-insecure). STATUS: --status, what it has loaded and uses now too ({"models", "status"}: models_and_status).
    ValueError says why that command cannot ask this one (an OpenAI-compatible server is tested with `llm check`
    once it is saved)."""
    if kind not in PROBE_KINDS:
        raise ValueError(tr("An OpenAI-compatible server cannot be tested before it is saved."))
    url = (url or "").strip()
    if not URL.fullmatch(url):
        raise ValueError(tr("The URL is http(s)://HOST[:PORT][/PREFIX], without user, query or fragment."))
    argv = ["wizard", "models", "--kind", kind, "--url", url]
    if url.lower().startswith("https://"):
        if ca:
            if ca.startswith("-") or "\0" in ca:
                raise ValueError(tr("The CA is the path of a PEM file."))
            argv += ["--ca", ca]
        elif ca_of:
            if not SECRET_NAME_OF_SERVER.fullmatch(ca_of):
                raise ValueError(tr("Not an LLM server's name: {name}", name=ca_of))
            argv += ["--ca-of", ca_of]
    if secret:
        if not SECRET.fullmatch(secret):
            raise ValueError(tr("A secret's name is letters, digits and '_', not starting with a digit."))
        argv += ["--api-key-secret", secret]
        if insecure and url.lower().startswith("http://"):
            argv.append("--insecure-http")
    return argv + (["--status"] if status else []) + ["--sort", "loaded", "--json"]


SECRET_NAME_OF_SERVER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")  # an LLM server's name (llm.py: as --ca-of)
# What a TLS check that has no CA for the server's certificate says (Python's ssl, curl, Go)
TLS_UNTRUSTED = ("certificate verify failed", "CERTIFICATE_VERIFY_FAILED", "unable to get local issuer certificate",
                 "self signed certificate", "self-signed certificate", "x509: certificate signed by unknown authority")


def tls_untrusted(text):
    """Whether TEXT (a failed test's error) says the server's certificate is signed by a CA nobody named."""
    return any(marker in str(text or "") for marker in TLS_UNTRUSTED)


# What `wizard models --url` says when it will not send the key over plain http to an address outside the local
# networks (llm.discover_url: plain_http_problem, then "(the API key would go with it)"): only that refusal is
# answered with the llm-insecure question and a test again with --insecure-http.
PLAIN_HTTP_REFUSED = ("would cross networks you do not control unencrypted", "(the API key would go with it)")


def plain_http_refused(text):
    """Whether TEXT (the error output of `sandbox-ai wizard models --url ... --api-key-secret ...`) is its refusal to
    send the key over plain http to a public address."""
    return all(part in (text or "") for part in PLAIN_HTTP_REFUSED)
