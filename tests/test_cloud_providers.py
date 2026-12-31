"""The cloud model providers of --llm: OpenRouter, Mistral (La Plateforme) and Melious.

`llm add NAME --provider ...` (presets), `llm providers [--json]`, what each agent gets at each provider (the URL of
its API style, the placeholder, never the key), the key on the wire only to the provider's host, the model listings
(context, tool calling, vision, prices; recorded answers of each API - no network), `llm check --agent --model`, the
credits used up (OpenRouter HTTP 402, Melious HTTP 429 billing_error) told by the proxy, and the cost the providers
report counted by the spend meter. docs/design/cloud-llm-providers.md is the audit these tests keep true."""
import argparse
import http.server
import importlib.util
import json
from pathlib import Path
import re
import shutil
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import test_llm_loop_live as live  # noqa: E402 - its Relay (the real proxy)

llm, rt = live.llm, live.rt
cp = llm.providers_module()
KEY = "sk-cloud-fixture-0123456789abcdef"  # shaped like a key, valid nowhere

# Recorded shapes of each provider's GET /models (what their documentation shows; only the fields read are kept).
OPENROUTER_MODELS = {"data": [
    {"id": "anthropic/claude-sonnet-4.5", "created": 1759000000, "context_length": 1000000,
     "architecture": {"modality": "text+image->text", "input_modalities": ["text", "image"],
                      "output_modalities": ["text"]},
     "pricing": {"prompt": "0.000003", "completion": "0.000015", "request": "0"},
     "top_provider": {"context_length": 1000000, "max_completion_tokens": 64000},
     "supported_parameters": ["tools", "tool_choice", "reasoning", "max_tokens", "temperature"]},
    {"id": "meta-llama/llama-3.2-1b-instruct:free", "context_length": 131072,
     "architecture": {"modality": "text->text", "input_modalities": ["text"], "output_modalities": ["text"]},
     "pricing": {"prompt": "0", "completion": "0"}, "top_provider": {"max_completion_tokens": None},
     "supported_parameters": ["max_tokens", "temperature"]}]}
MISTRAL_MODELS = {"object": "list", "data": [
    {"id": "mistral-large-latest", "object": "model", "owned_by": "mistralai", "max_context_length": 131072,
     "capabilities": {"completion_chat": True, "completion_fim": False, "function_calling": True,
                      "fine_tuning": True, "vision": False, "classification": False}},
    {"id": "pixtral-large-latest", "object": "model", "max_context_length": 131072,
     "capabilities": {"completion_chat": True, "function_calling": True, "vision": True}},
    {"id": "codestral-latest", "object": "model", "max_context_length": 262144,
     "capabilities": {"completion_chat": True, "completion_fim": True, "function_calling": True, "vision": False}},
    {"id": "mistral-embed", "object": "model", "max_context_length": 8192,
     "capabilities": {"completion_chat": False, "function_calling": False, "vision": False}}]}
MELIOUS_MODELS = {"object": "list", "data": [
    {"id": "gpt-oss-120b", "object": "model", "meta": {"context_length": 131072, "supports_tools": True}},
    {"id": "glm-5.3-flash", "object": "model", "meta": {"context_length": 200000, "supports_tools": True,
                                                         "supports_vision": False}}]}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH", "1")


def secret(name, value):
    llm.load_secret_store_module().FileStore().set(name, value)


def run(*argv):
    lines = []
    status = llm.main(list(argv), out=lines.append)
    return status, "\n".join(lines)


PROVIDER_MODEL = {"openrouter": "anthropic/claude-sonnet-4.5", "mistral": "mistral-large-latest",
                  "melious": "gpt-oss-120b"}
OPENAI_URL = {"openrouter": "https://openrouter.ai/api/v1", "mistral": "https://api.mistral.ai/v1",
              "melious": "https://api.melious.ai/v1"}
ANTHROPIC_URL = {"openrouter": "https://openrouter.ai/api", "mistral": None, "melious": "https://api.melious.ai"}


def added(provider, name=None, **options):
    name = name or provider
    extra = [x for key, value in options.items() for x in (f"--{key.replace('_', '-')}", value)]
    assert run("add", name, "--provider", provider, "--model", PROVIDER_MODEL[provider], *extra)[0] == 0
    return llm.endpoint(name)


# --- the presets ---------------------------------------------------------------------------------------------------

def test_providers_are_listed_as_text_and_json():
    status, text = run("providers")
    assert status == 0
    for word in ("openrouter", "mistral", "melious", "OPENROUTER_API_KEY", "MISTRAL_API_KEY", "MELIOUS_API_KEY",
                 "https://openrouter.ai/api/v1", "https://api.mistral.ai/v1", "https://api.melious.ai/v1"):
        assert word in text
    assert "anthropic API  none (Claude Code works via translation)" in text and "\n  data " in text
    assert "responses API  none (Codex works via translation)" in text and "cannot:" not in text
    assert run("add", "--provider", "list") == (0, text)  # the same, as the task names it
    status, out = run("providers", "--json")
    found = {entry["id"]: entry for entry in json.loads(out)}
    assert list(found) == ["openrouter", "mistral", "melious"]
    for name, entry in found.items():
        assert set(entry) == {"id", "label", "kind", "url", "host", "anthropic", "anthropic_url", "responses",
                              "api_key_secret", "key_prefix", "example_model", "docs", "data", "credits_error",
                              "reports_cost", "agents"}
        assert entry["kind"] == "openai-compatible" and entry["url"] == OPENAI_URL[name]
        assert entry["anthropic_url"] == ANTHROPIC_URL[name] and entry["anthropic"] == bool(ANTHROPIC_URL[name])
        assert sorted(entry["agents"]) == sorted(llm.AGENTS)
        assert all(set(v) == {"api", "status", "note", "via"} for v in entry["agents"].values())
    # (no agent is refused anywhere: what a provider lacks of an agent's API the connection proxy translates)
    assert found["mistral"]["agents"]["claude"]["status"] == "ok" and found["melious"]["agents"]["claude"]["api"] == "messages"
    assert found["mistral"]["agents"]["claude"]["via"] == "translation" and found["mistral"]["agents"]["codex"]["via"] == "translation"
    assert found["openrouter"]["agents"]["claude"]["via"] == "native" and found["openrouter"]["agents"]["codex"]["via"] == "native"
    assert found["melious"]["agents"]["claude"]["via"] == "native" and found["melious"]["agents"]["codex"]["via"] == "translation"
    assert found["mistral"]["agents"]["opencode"]["via"] == "native"
    assert found["openrouter"]["credits_error"] == {"status": 402, "type": None}
    assert found["melious"]["credits_error"] == {"status": 429, "type": "billing_error"}
    assert found["openrouter"]["key_prefix"] == "sk-or-" and found["melious"]["key_prefix"] == "sk-mel-"
    # review A of 0.2.72 (ae3b4bdc2): a provider's claim about where it runs is its own statement, never said as a fact here
    assert "says it runs open-weight models on EU infrastructure (its own statement" in found["melious"]["data"]


@pytest.mark.parametrize("provider", ["openrouter", "mistral", "melious"])
def test_add_provider_fills_kind_url_anthropic_and_the_secret(provider):
    status, out = run("add", "cloud", "--provider", provider, "--model", PROVIDER_MODEL[provider])
    assert status == 0
    secret_name = f"{provider.upper()}_API_KEY"
    assert f"no secret {secret_name} yet" in out and "trailing /v1" not in out
    stored = json.loads(llm.store_path().read_text())["endpoints"]["cloud"]
    assert stored["kind"] == "openai-compatible" and stored["api_key_secret"] == secret_name
    assert stored["url"] == OPENAI_URL[provider].removesuffix("/v1") and stored["model"] == PROVIDER_MODEL[provider]
    assert stored.get("anthropic", False) == bool(ANTHROPIC_URL[provider])
    found = llm.endpoint("cloud")
    assert llm.provider_of(found) == provider
    view = json.loads(run("show", "cloud", "--json")[1])
    assert view["provider"] == provider and "claude" in view["agents"]  # (Mistral's through the API translation)
    assert view["translation"]["messages"] == (not ANTHROPIC_URL[provider])
    assert "\n  cloud provider  " in run("show", "cloud")[1]
    assert f"sandbox-ai llm models cloud" in out and "--no-provider-defaults" in out and "data:" in out


def test_add_provider_keeps_the_options_that_are_yours():
    status, out = run("add", "or", "-P", "openrouter", "-s", "MY_OR_KEY", "-p", "temperature=0.2")
    assert status == 0 and "no secret MY_OR_KEY yet" in out
    stored = json.loads(llm.store_path().read_text())["endpoints"]["or"]
    assert stored["api_key_secret"] == "MY_OR_KEY" and stored["params"] == {"*": {"temperature": 0.2}}
    # --url of the provider's other API wins over the preset's (Mistral's OpenAI-compatible endpoint)
    run("add", "mi", "--provider", "mistral", "--url", "https://api.mistral.ai/openai/v1")
    found = llm.endpoint("mi")
    assert found["url"] == "https://api.mistral.ai/openai" and llm.agent_url(found) == "https://api.mistral.ai/openai/v1"


def test_add_provider_refusals_and_the_manual_way_stays():
    assert run("add", "x")[0] == 1                                    # neither --kind/--url nor --provider
    assert run("add", "x", "--kind", "vllm")[0] == 1
    assert run("add", "x", "--provider", "openrouter", "--kind", "vllm")[0] == 1
    assert run("add", "x", "--provider", "mistral", "--anthropic")[0] == 1  # Mistral has no Anthropic API
    assert run("add", "--provider", "melious")[0] == 1                 # a name is needed
    assert not llm.load_store()["endpoints"]
    # the manual way of the docstring: the same endpoint, found by its host
    assert run("add", "manual", "-k", "openai-compatible", "-u", "https://openrouter.ai/api/v1", "-s", "K")[0] == 0
    manual = llm.endpoint("manual")
    assert llm.provider_of(manual) == "openrouter"
    assert llm.agent_problem(manual, "claude") is None, "OpenRouter has the Anthropic API whether or not --anthropic"
    run("add", "own", "-k", "openai-compatible", "-u", "https://gw.example")
    assert llm.provider_of(llm.endpoint("own")) is None and llm.agent_problem(llm.endpoint("own"), "claude") is None
    assert llm.translation(llm.endpoint("own")) == {"messages": True, "responses": True}
    run("add", "own", "-k", "openai-compatible", "-u", "https://gw.example", "--translate", "never", "--replace")
    assert llm.agent_problem(llm.endpoint("own"), "claude") and llm.translation(llm.endpoint("own")) == {
        "messages": False, "responses": False}
    run("add", "local", "-k", "openai-compatible", "-u", "http://127.0.0.1:9")
    assert llm.provider_of(llm.endpoint("local")) is None


def test_claude_at_mistral_works_through_the_translation_unless_it_is_switched_off():
    found = added("mistral")
    assert llm.agent_problem(found, "claude") is None and llm.agent_problem(found, "codex") is None
    assert json.loads(run("list", "--json")[1])[0]["agents"] == list(llm.AGENTS)
    assert llm.translation(found) == {"messages": True, "responses": True}
    assert "no Anthropic Messages API of its own" in llm.translation_text(found, "claude")
    assert llm.translation_text(found, "opencode") is None
    run("add", "mistral2", "--provider", "mistral", "--translate", "never")
    problem = llm.agent_problem(llm.endpoint("mistral2"), "claude")
    assert "Anthropic Messages API" in problem and "--translate never" in problem and "OpenCode" in problem
    for provider in ("openrouter", "melious"):
        assert llm.agent_problem(added(provider), "claude") is None
    assert llm.translation(llm.endpoint("openrouter")) == {"messages": False, "responses": False}
    assert llm.translation(llm.endpoint("melious")) == {"messages": False, "responses": True}


def test_the_notes_a_start_prints():
    note = cp.agent_note
    assert note("openrouter", "claude", "anthropic/claude-sonnet-4.5") is None
    assert "may not work with Claude Code" in note("openrouter", "claude", "openai/gpt-5")
    assert "Responses API" in note("openrouter", "codex", "openai/gpt-5") and "beta" in note("openrouter", "codex")
    assert note("mistral", "codex", "mistral-large-latest") is None and note("melious", "codex", "gpt-oss-120b") is None
    for agent in set(llm.AGENTS) - {"claude", "codex"}:
        assert all(note(p, agent, "m") is None for p in cp.PROVIDERS)
    assert cp.agent_problem("mistral", "claude") is None and cp.agent_problem("mistral", "codex") is None


def test_consistency_of_the_tables():
    assert cp.AGENTS == llm.AGENTS
    for name, entry in cp.PROVIDERS.items():
        assert cp.provider_of_host(entry["host"]) == name
        assert llm.parse_url(entry["url"])["host"] == entry["host"]
        assert (rt.spend_host(entry["host"]) or "") == name, "the spend meter knows the provider's host"
        assert name in rt.SPEND_HOSTS.values()
        credits = entry["credits"]
        if name in rt.LLM_CREDITS:  # runtime.py carries its own copy (it loads no sibling): the same rule
            assert (rt.LLM_CREDITS[name]["status"], rt.LLM_CREDITS[name]["type"]) == (credits["status"],
                                                                                    credits["type"])
        else:
            assert credits["status"] is None
        assert (name in rt.SPEND_REPORTING) == bool(entry["cost"])
    guard = importlib.util.spec_from_file_location("sandbox_secret_guard_cloud", ROOT / "sandbox/secret_guard.py")
    module = importlib.util.module_from_spec(guard)
    guard.loader.exec_module(module)
    for name, entry in cp.PROVIDERS.items():
        assert module.ENV_HOSTS[entry["secret"]] == [entry["host"]], "the secret guard knows the key's host"


# --- the URL each agent gets, the key stays on the proxy's side ---------------------------------------------------------

def start(provider, agent, model=None):
    found = added(provider)
    a = argparse.Namespace(llm=f"{provider}:{model or PROVIDER_MODEL[provider]}", agent=agent, no_provider_defaults=True)
    a.llm_addresses = []
    return found, a


@pytest.mark.parametrize("provider", ["openrouter", "mistral", "melious"])
def test_each_agent_gets_the_url_of_its_api_style(provider):
    """Chat Completions agents and Codex (Responses): the OpenAI base with /v1; Claude Code: the Anthropic root (no
    /v1: it adds /v1/messages); the placeholder as the key of each; the key itself nowhere."""
    secret(f"{provider.upper()}_API_KEY", KEY)
    openai = OPENAI_URL[provider]
    model = PROVIDER_MODEL[provider]
    found = added(provider)
    seen = []
    for agent in llm.AGENTS:
        assert llm.agent_problem(found, agent) is None
        a = argparse.Namespace(llm=f"{provider}:{model}", agent=agent, no_provider_defaults=True, llm_addresses=[])
        text = json.dumps(llm.agent_environment(a, windows=False))
        if agent == "claude":
            env = llm.claude_environment(found, model)
            # (where the provider has no Anthropic API the proxy translates: the root of its own URL)
            assert env["ANTHROPIC_BASE_URL"] == (ANTHROPIC_URL[provider] or "https://api.mistral.ai")
            assert env["ANTHROPIC_AUTH_TOKEN"] == llm.PLACEHOLDER and env["ANTHROPIC_API_KEY"] == ""
            assert env["ANTHROPIC_MODEL"] == model
        elif agent == "codex":
            profile = llm.codex_profile(found, model)
            assert f'base_url = "{openai}"' in profile and 'wire_api = "responses"' in profile
            seen.append(profile)
        elif agent in ("opencode", "opencode2"):
            config = llm.opencode_config(found, model)
            assert config["provider"][llm.provider_id(found)]["options"] == {"baseURL": openai, "apiKey": llm.PLACEHOLDER}
        elif agent == "goose":
            env = llm.agent_environment(a, windows=False)
            assert env["OPENAI_BASE_URL"] == openai and env["GOOSE_PROVIDER"] == "openai"
            assert env["OPENAI_API_KEY"] == llm.PLACEHOLDER
        elif agent == "qwen":
            env = llm.agent_environment(a, windows=False)
            assert env["OPENAI_BASE_URL"] == openai and env["OPENAI_API_KEY"] == llm.PLACEHOLDER
        elif agent == "nanobot":
            assert llm.nanobot_config(a)["providers"]["custom"] == {"apiBase": openai, "apiKey": llm.PLACEHOLDER}
        elif agent == "openhands":
            settings = llm.openhands_llm(a)
            assert settings["base_url"] == openai and settings["model"] == "openai/" + model
            assert settings["api_key"] == llm.PLACEHOLDER
        elif agent == "letta":
            assert llm.letta_environment(a, found) == {llm.LETTA_URL_VARIABLE: openai,
                                                       llm.LETTA_KEY_VARIABLE: llm.PLACEHOLDER}
        elif agent == "pi":
            assert llm.pi_llm(a)["provider"]["config"]["baseUrl"] == openai
        elif agent == "dsh":
            route = llm.dsh_config(a)["route"]
            assert route["baseURL"] == openai and route["api"] == "openai-completions"
        elif agent == "hermes":
            section = llm.hermes_config(a)["model"]
            assert section["base_url"] == openai and section["default"] == model
            # Hermes' own OpenRouter provider (with OpenRouter's key prefix) only at OpenRouter
            assert (section["provider"] == "openrouter") == (provider == "openrouter")
            env = llm.agent_environment(a, windows=False)
            assert (env == {"OPENROUTER_API_KEY": "sk-or-v1-sandbox-ai-placeholder"}) == (provider == "openrouter")
        assert KEY not in text
    assert all(KEY not in profile for profile in seen)


@pytest.mark.parametrize("provider", ["openrouter", "mistral", "melious"])
def test_the_key_goes_on_the_wire_only_to_the_providers_host(provider):
    """The proxy swaps the placeholder for the key at the provider's host and below its path prefix; the Anthropic
    API (Claude Code's ANTHROPIC_AUTH_TOKEN) and the OpenAI APIs alike, always as a Bearer token; nowhere else."""
    secret(f"{provider.upper()}_API_KEY", KEY)
    found, a = start(provider, "opencode")
    entry = llm.proxy_entry(a)[0]
    parsed = llm.parse_url(OPENAI_URL[provider])
    assert (entry["host"], entry["port"], entry["scheme"], entry["prefix"]) == (parsed["host"], 443, "https",
                                                                                    parsed["prefix"])
    assert entry["key"] == KEY and entry["placeholder"] == llm.PLACEHOLDER
    paths = [f"{parsed['prefix']}/v1/chat/completions", f"{parsed['prefix']}/v1/messages",
             f"{parsed['prefix']}/v1/responses", f"{parsed['prefix']}/v1/models"]
    for path in paths:
        head = (f"POST {path} HTTP/1.1\r\nHost: {parsed['host']}\r\nAuthorization: Bearer {llm.PLACEHOLDER}\r\n\r\n"
                ).encode()
        new, name = rt.llm_head([entry], "https", parsed["host"], 443, path, head)
        assert name == provider  # (the endpoint of that name)
        assert f"Authorization: Bearer {KEY}".encode() in new and llm.PLACEHOLDER.encode() not in new
    other = f"POST {paths[0]} HTTP/1.1\r\nHost: evil.example\r\nAuthorization: Bearer {llm.PLACEHOLDER}\r\n\r\n".encode()
    unchanged, name = rt.llm_head([entry], "https", "evil.example", 443, paths[0], other)
    assert name is None and unchanged == other and KEY.encode() not in unchanged
    # no attribution headers of ours: nothing that says who the user is is added
    added_head, _ = rt.llm_head([entry], "https", parsed["host"], 443, paths[0], head)
    assert not re.search(rb"(?im)^(http-referer|referer|x-title|x-openrouter-[a-z-]+|user-agent):", added_head)
    client = llm.Client(found, get=lambda name: KEY)
    assert {k.lower() for k in client.headers} == {"accept", "user-agent", "authorization"}
    assert client.headers["User-Agent"] == "sandbox-ai"


def test_claude_code_at_openrouter_keeps_its_own_key_out():
    found, a = start("openrouter", "claude")
    env = llm.agent_environment(a, windows=False)
    assert env["ANTHROPIC_BASE_URL"] == "https://openrouter.ai/api" and env["ANTHROPIC_API_KEY"] == ""
    assert env["ANTHROPIC_AUTH_TOKEN"] == llm.PLACEHOLDER
    secret("OPENROUTER_API_KEY", KEY)
    entry = llm.proxy_entry(a)[0]
    head = f"POST /api/v1/messages HTTP/1.1\r\nHost: openrouter.ai\r\nAuthorization: Bearer {llm.PLACEHOLDER}\r\n\r\n".encode()
    assert f"Bearer {KEY}".encode() in rt.llm_head([entry], "https", "openrouter.ai", 443, "/api/v1/messages", head)[0]


# --- the model listings ----------------------------------------------------------------------------------------------

def fetcher(documents):
    asked = []

    def fetch(path):
        asked.append(path)
        if path not in documents:
            raise ValueError(f"HTTP 404 {path}")
        return documents[path]
    return fetch, asked


def test_openrouter_listing_reports_context_tools_vision_and_prices():
    fetch, asked = fetcher({"/v1/models": OPENROUTER_MODELS})
    models = {m["name"]: m for m in llm.discover("openai-compatible", fetch, "openrouter")}
    sonnet, free = models["anthropic/claude-sonnet-4.5"], models["meta-llama/llama-3.2-1b-instruct:free"]
    assert sonnet["context"] == 1000000 and sonnet["max_output"] == 64000
    assert sonnet["price_in"] == 3.0 and sonnet["price_out"] == 15.0
    assert {"tools", "vision", "reasoning", "text"} <= set(sonnet["capabilities"])
    assert free["price_in"] == 0 and free["price_out"] == 0 and "tools" not in free["capabilities"]
    assert "max_output" not in free and asked == ["/v1/models"]


def test_mistral_listing_reports_capabilities_and_context():
    fetch, _ = fetcher({"/v1/models": MISTRAL_MODELS})
    models = {m["name"]: m for m in llm.discover("openai-compatible", fetch, "mistral")}
    assert models["mistral-large-latest"]["context"] == 131072 and "tools" in models["mistral-large-latest"]["capabilities"]
    assert "vision" in models["pixtral-large-latest"]["capabilities"]
    assert "vision" not in models["mistral-large-latest"]["capabilities"]
    assert models["mistral-embed"]["chat"] is False and "chat" not in models["codestral-latest"]
    assert models["codestral-latest"]["context"] == 262144
    assert "price_in" not in models["mistral-large-latest"], "Mistral's listing has no prices: none are made up"
    assert [m["name"] for m in models.values() if llm.chat_model(m)] == ["mistral-large-latest",
                                                                           "pixtral-large-latest", "codestral-latest"]


def test_melious_listing_asks_for_its_metadata_and_falls_back_to_the_plain_list():
    fetch, asked = fetcher({"/v1/models?include_meta=true": MELIOUS_MODELS, "/v1/models": MELIOUS_MODELS})
    models = {m["name"]: m for m in llm.discover("openai-compatible", fetch, "melious")}
    assert asked == ["/v1/models?include_meta=true"]
    assert models["gpt-oss-120b"]["context"] == 131072 and "tools" in models["gpt-oss-120b"]["capabilities"]
    assert models["glm-5.3-flash"]["context"] == 200000
    fetch, asked = fetcher({"/v1/models": {"data": [{"id": "gpt-oss-120b"}]}})
    assert [m["name"] for m in llm.discover("openai-compatible", fetch, "melious")] == ["gpt-oss-120b"]
    assert asked == ["/v1/models?include_meta=true", "/v1/models"]
    fetch, asked = fetcher({"/v1/models": MELIOUS_MODELS})
    llm.discover("openai-compatible", fetch, "mistral")
    assert asked == ["/v1/models"], "only Melious is asked for metadata"


def test_other_openai_compatible_servers_list_as_before():
    fetch, _ = fetcher({"/v1/models": {"data": [{"id": "gpt-oss-20b", "created": 1700000000}, {"nope": 1}]}})
    assert llm.discover("openai-compatible", fetch) == [{"name": "gpt-oss-20b", "size": None, "loaded": None,
                                                          "details": llm.with_date("", 1700000000)}]


def test_listing_values_are_checked():
    odd = {"data": [{"id": "m", "context_length": "lots", "pricing": {"prompt": "x", "completion": -1},
                     "top_provider": {"max_completion_tokens": True}, "supported_parameters": "tools",
                     "capabilities": ["tools", "bogus"]}]}
    models = llm.discover("openai-compatible", fetcher({"/v1/models": odd})[0], "openrouter")
    assert models == [{"name": "m", "size": None, "loaded": None, "details": "", "capabilities": ["tools"]}]


def json_server(documents, key=None, post=None):
    """A fake provider on the loopback: GET paths from DOCUMENTS (the recorded answers), POST of every API answered by
    POST(path, body) -> (status, document)."""
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def reply(self, status, document):
            body = json.dumps(document).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            seen.append(("GET", self.path, self.headers.get("Authorization")))
            if key and self.headers.get("Authorization") != f"Bearer {key}":
                return self.reply(401, {"error": {"message": "no key"}})
            if self.path in documents:
                return self.reply(200, documents[self.path])
            return self.reply(404, {"error": "not found"})

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            seen.append(("POST", self.path, self.headers.get("Authorization")))
            status, document = (post or (lambda path, body: (400, {"error": {"message": "bad request"}})))(
                self.path, body)
            self.reply(status, document)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


@pytest.mark.parametrize("provider, documents", [
    ("openrouter", {"/v1/models": OPENROUTER_MODELS, "/v1/key": {"data": {"limit": 20, "limit_remaining": 12.5,
                                                                         "usage": 7.5}}}),
    ("mistral", {"/v1/models": MISTRAL_MODELS}),
    ("melious", {"/v1/models?include_meta=true": MELIOUS_MODELS, "/v1/models": MELIOUS_MODELS})])
def test_models_command_json_and_table(provider, documents, monkeypatch):
    secret("K", KEY)
    server, seen = json_server(documents, key=KEY)
    try:
        monkeypatch.setattr(llm, "provider_of", lambda endpoint: provider)  # (the fake server is on the loopback)
        assert run("add", "cloud", "-k", "openai-compatible", "-u", f"http://127.0.0.1:{server.server_address[1]}",
                   "-s", "K")[0] == 0
        status, out = run("models", "cloud", "--json")
        models = json.loads(out)
        assert status == 0 and models and any("tools" in m.get("capabilities", []) for m in models)
        assert all(auth == f"Bearer {KEY}" for _, _, auth in seen) and KEY not in out
        remembered = llm.endpoint("cloud")
        assert sorted(remembered["models"]) == sorted(m["name"] for m in models)
        assert remembered["contexts"][models[0]["name"]] == models[0]["context"]
        status, table = run("models", "cloud")
        assert status == 0 and "CAPS" in table and "tools" in table and "CONTEXT" in table
        assert ("PRICE" in table) == (provider == "openrouter") and ("3.00/15.00" in table) == (provider == "openrouter")
    finally:
        server.shutdown()


@pytest.mark.parametrize("agent, model, ok, expected", [
    ("opencode", "mistral-large-latest", True, "has tool calling at Mistral"),
    ("opencode", "mistral-embed", False, "is no chat model at Mistral"),
    ("codex", "codestral-latest", True, "the OpenAI Responses API (Codex) is not at /v1/responses; m has no OpenAI "
                                       "Responses API of its own: the connection proxy translates"),
    ("claude", "mistral-large-latest", True, "the Anthropic Messages API (Claude Code) is not at /v1/messages"),
])
def test_check_says_whether_the_agent_can_use_the_model_at_mistral(agent, model, ok, expected, monkeypatch):
    secret("K", KEY)
    post = lambda path, body: (400, {"error": {"message": "bad"}}) if path.endswith("/chat/completions") \
        else (404, {"detail": "Not Found"})
    server, _ = json_server({"/v1/models": MISTRAL_MODELS}, key=KEY, post=post)
    try:
        monkeypatch.setattr(llm, "provider_of", lambda endpoint: "mistral")
        run("add", "m", "-k", "openai-compatible", "-u", f"http://127.0.0.1:{server.server_address[1]}", "-s", "K")
        lines = []
        passed = llm.check(llm.endpoint("m"), agent, model, out=lines.append)
        text = "\n".join(lines)
        assert expected in text, text
        assert passed is ok, text
    finally:
        server.shutdown()


def test_check_for_openrouter_reads_the_keys_limit_and_wants_tools_for_the_agent(monkeypatch):
    secret("K", KEY)
    post = lambda path, body: (400, {"error": {"message": "bad"}})
    server, _ = json_server({"/v1/models": OPENROUTER_MODELS,
                             "/v1/key": {"data": {"limit": 20, "limit_remaining": 12.5, "usage": 7.5}}},
                            key=KEY, post=post)
    try:
        monkeypatch.setattr(llm, "provider_of", lambda endpoint: "openrouter")
        run("add", "o", "-k", "openai-compatible", "-u", f"http://127.0.0.1:{server.server_address[1]}", "-s", "K")
        lines = []
        assert llm.check(llm.endpoint("o"), "opencode", "anthropic/claude-sonnet-4.5", out=lines.append)
        text = "\n".join(lines)
        assert "has tool calling at OpenRouter" in text and "context 1000k tokens" in text and "3.00 in / 15.00 out" in text
        assert "USD 12.50 left of its limit of 20.00" in text
        lines = []  # a model without tool calling: the coding agent would only chat with it
        assert llm.check(llm.endpoint("o"), "opencode", "meta-llama/llama-3.2-1b-instruct:free", out=lines.append) is False
        assert any("FAIL" in line and "lists no tool calling" in line for line in lines)
        lines = []  # without --agent it is a note, not a failure
        assert llm.check(llm.endpoint("o"), None, "meta-llama/llama-3.2-1b-instruct:free", out=lines.append) is True
        lines = []  # Claude Code with a model that is not Anthropic's
        llm.check(llm.endpoint("o"), "claude", "meta-llama/llama-3.2-1b-instruct:free", out=lines.append)
        assert any("may not work with Claude Code" in line for line in lines)
    finally:
        server.shutdown()


# --- the cost the providers report, counted ---------------------------------------------------------------------------

def scan(*documents, sse=False):
    scanner = rt.UsageScanner()
    for document in documents:
        scanner.feed((b"data: " if sse else b"") + json.dumps(document).encode() + (b"\n\n" if sse else b"\n"))
    return scanner.result()


def test_the_scanner_reads_openrouters_usage_cost_and_melious_billing_cost():
    openrouter = scan({"model": "openai/gpt-5", "choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 20,
                                                                         "total_tokens": 120, "cost": 0.00123,
                                                                         "cost_details": {"upstream_inference_cost": 1}}})
    assert openrouter["cost"] == pytest.approx(0.00123) and openrouter["usage"]["prompt_tokens"] == 100
    melious = scan({"model": "gpt-oss-120b", "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                    "billing_cost": 0.0042, "environment_impact": {"co2_g": 0.1}})
    assert melious["cost"] == pytest.approx(0.0042)
    streamed = scan({"model": "m", "choices": [{"delta": {}}]},
                    {"model": "m", "choices": [], "usage": {"prompt_tokens": 3, "completion_tokens": 4, "cost": 0.5}},
                    sse=True)
    assert streamed["cost"] == 0.5
    assert "cost" not in scan({"model": "m", "usage": {"prompt_tokens": 1, "completion_tokens": 1}})
    assert "cost" not in scan({"model": "m", "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": "free"}})
    assert "cost" not in scan({"model": "m", "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": -3}})


def test_a_reported_cost_counts_in_place_of_the_price_table(tmp_path):
    import os
    path = tmp_path / "spend.jsonl"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    prices = {"providers": {"openai": {"gpt-5": {"in": 1.25, "out": 10.0}}}}
    meter = rt.SpendMeter({"run": "r", "name": "b", "project": "/p", "project_key": "p", "agent": "opencode",
                           "prices": prices, "budgets": [{"id": "run", "scope": "run", "usd": 1.0, "used": 0,
                                                          "label": "budget"}]}, fd, tmp_path / "control.json")
    usage = {"prompt_tokens": 1000, "completion_tokens": 100}
    found = {"model": "some/unknown-model", "usage": usage, "cost": 0.25}
    target = {"name": "or", "host": "openrouter.ai", "kind": "openai-compatible"}
    reported = rt.spend_reported(found, "openrouter.ai", target)
    assert reported == 0.25
    line = meter.record("llm:or", "some/unknown-model", "api", "chat", usage, "or", reported=reported)
    assert line["usd"] == 0.25 and line["reported"] is True and "fallback" not in line
    assert meter.spent == pytest.approx(0.25)
    # no reported cost: an unknown model is counted at the fallback price (as before)
    line = meter.record("llm:or", "some/unknown-model", "api", "chat", usage, "or")
    assert "reported" not in line and line.get("fallback")
    # only a provider that reports is believed: another host's "cost" is ignored, and a local server costs nothing
    assert rt.spend_reported(found, "api.openai.com") is None
    assert rt.spend_reported(found, "x", {"host": "gpu.example.org"}) is None
    assert rt.spend_reported(found, "api.melious.ai") == 0.25
    assert meter.record("llm:o", "m", "local", "chat", usage, "o", reported=5.0)["usd"] == 0.0


def request_document(document, extra=b"", host="openrouter.ai"):
    body = json.dumps(document).encode()
    head = (f"POST /api/v1/chat/completions HTTP/1.1\r\nHost: {host}\r\nContent-Type: application/json\r\n".encode()
            + extra + b"Content-Length: %d\r\n\r\n" % len(body))
    return head, [(body, body)], rt.parse_head(head)[1], body


def sent(head, parts):
    body = b"".join(raw for raw, _ in parts)
    assert f"Content-Length: {len(body)}".encode() in head
    return json.loads(body)


def test_under_a_budget_openrouter_is_asked_for_its_cost_and_mistral_for_nothing_it_may_not_know():
    document = {"model": "m", "stream": True, "messages": []}
    head, parts, headers, body = request_document(document)
    new_head, new_parts, added_ = rt.spend_include_usage(head, parts, headers, "openrouter")
    new_parts = list(new_parts)
    assert added_ and sent(new_head, new_parts) == {**document, "stream_options": {"include_usage": True},
                                                    "usage": {"include": True}}
    assert body[1:] in b"".join(raw for raw, _ in new_parts), "the agent's bytes stay as they were"
    # not streamed: the cost only
    head, parts, headers, _ = request_document({"model": "m", "messages": []})
    new_head, new_parts, added_ = rt.spend_include_usage(head, parts, headers, "openrouter")
    assert added_ and sent(new_head, new_parts)["usage"] == {"include": True}
    # the agent's own usage setting is left alone
    head, parts, headers, _ = request_document({"model": "m", "usage": {"include": False}, "messages": []})
    assert rt.spend_include_usage(head, parts, headers, "openrouter")[2] is False
    # an empty object stays valid JSON
    head, parts, headers, _ = request_document({})
    assert sent(*rt.spend_include_usage(head, parts, headers, "openrouter")[:2]) == {"usage": {"include": True}}
    # Mistral: nothing added to a stream; Melious and the others: the usual stream_options
    head, parts, headers, _ = request_document(document, host="api.mistral.ai")
    new_head, new_parts, added_ = rt.spend_include_usage(head, parts, headers, "mistral")
    assert added_ is False and list(new_parts) == parts and new_head == head
    head, parts, headers, _ = request_document(document, host="api.melious.ai")
    assert sent(*rt.spend_include_usage(head, parts, headers, "melious")[:2])["stream_options"] == {"include_usage": True}
    head, parts, headers, _ = request_document(document)
    assert sent(*rt.spend_include_usage(head, parts, headers)[:2]) == {**document, "stream_options": {"include_usage": True}}


# --- credits used up -------------------------------------------------------------------------------------------------

def test_credits_used_up_are_recognised_by_status_and_type():
    c = cp.credits_used_up
    assert c("openrouter", 402, {"error": {"code": 402, "message": "Insufficient credits"}})
    assert c("openrouter", 402, None) and not c("openrouter", 429, {"error": {"type": "billing_error"}})
    assert c("melious", 429, {"error": {"type": "billing_error", "message": "out of credits"}})
    assert c("melious", 429, {"error": {"code": "billing_error"}})
    assert not c("melious", 429, {"error": {"type": "rate_limit_error"}}) and not c("melious", 402, {})
    assert not c("mistral", 402, {}) and not c("mistral", 429, {"error": {"type": "billing_error"}})


@pytest.mark.parametrize("api, shape", [("chat", "openai"), ("responses", "openai"), ("messages", "anthropic")])
def test_the_credits_reply_names_the_provider_and_is_no_rate_limit(api, shape):
    rule = rt.LLM_CREDITS["openrouter"]
    reply, text = rt.llm_credits_reply("openrouter", rule, json.dumps(
        {"error": {"code": 402, "message": "Insufficient credits. Add more using https://openrouter.ai/settings/credits"}}
    ).encode(), api)
    head, _, body = reply.partition(b"\r\n\r\n")
    assert head.startswith(b"HTTP/1.1 402 ") and f"Content-Length: {len(body)}".encode() in head
    document = json.loads(body)
    message = document["error"]["message"]
    assert message == text and "credits at OpenRouter are used up" in message and "Insufficient credits" in message
    assert (document.get("type") == "error") == (shape == "anthropic")
    assert not re.search(r"rate.?limit|429|try again", message, re.I) and "was not repeated" in message
    assert rt.llm_credits_reply("melious", rt.LLM_CREDITS["melious"], b'{"error": {"type": "rate_limit"}}', api) is None
    assert rt.llm_credits_reply("melious", rt.LLM_CREDITS["melious"], b"<html>", api) is None


class Provider(http.server.BaseHTTPRequestHandler):
    """A cloud provider that answers every request with STATUS and DOCUMENT (class attributes)."""
    protocol_version = "HTTP/1.1"
    status, document, bodies = 402, {}, []

    def log_message(self, *args):
        pass

    def do_POST(self):
        Provider.bodies.append(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        data = json.dumps(Provider.document).encode()
        self.send_response(Provider.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def provider_server():
    Provider.bodies = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def chat():
    return {"model": "m", "messages": [{"role": "user", "content": "hi"}]}


@pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
@pytest.mark.parametrize("host, provider, status, document, told", [
    ("openrouter.ai", "openrouter", 402, {"error": {"code": 402, "message": "Insufficient credits"}}, "OpenRouter"),
    ("api.melious.ai", "melious", 429, {"error": {"type": "billing_error", "message": "no credits left"}}, "Melious")])
def test_e2e_the_proxy_tells_the_agent_that_the_credits_are_used_up(tmp_path, provider_server, host, provider, status,
                                                                     document, told):
    Provider.status, Provider.document = status, document
    relay = live.Relay(tmp_path, provider_server.server_address[1])
    try:
        relay.server.config["llm"][0]["host"] = host  # (the real provider's name; the fake sits behind the redirect)
        for api in ("chat", "messages"):
            answer = relay.post(live.PATHS[api], chat())
            head, _, body = answer.partition(b"\r\n\r\n")
            assert head.startswith(b"HTTP/1.1 402 "), head
            message = json.loads(body)["error"]["message"]
            assert f"credits at {told} are used up" in message
            assert "rate limit" not in message.lower()
        record = relay.records(2)[0]
        assert record["status"] == status and record["llm_credits"]["provider"] == provider
        assert record["llm_credits"]["status"] == status
        # (the provider's own words, for the notices of the app and the web interface: not the headline the agent got)
        assert record["llm_credits"]["text"] == document["error"]["message"]
    finally:
        relay.close()


@pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
@pytest.mark.parametrize("host, status, document", [
    ("api.melious.ai", 429, {"error": {"type": "rate_limit_error", "message": "slow down"}}),  # a rate limit
    ("openrouter.ai", 400, {"error": {"message": "bad request"}}),
    ("gpu.example.org", 402, {"error": {"message": "a server of your own says 402"}})])
def test_e2e_every_other_error_passes_as_it_came(tmp_path, provider_server, host, status, document):
    Provider.status, Provider.document = status, document
    relay = live.Relay(tmp_path, provider_server.server_address[1])
    try:
        relay.server.config["llm"][0]["host"] = host
        answer = relay.post(live.PATHS["chat"], chat())
        head, _, body = answer.partition(b"\r\n\r\n")
        assert head.startswith(b"HTTP/1.1 %d " % status) and json.loads(body) == document
        assert "llm_credits" not in relay.records(1)[0]
    finally:
        relay.close()


# --- what a start says ------------------------------------------------------------------------------------------------

def launch(provider, agent, model=None, **options):
    a = argparse.Namespace(llm=f"{provider}:{model or PROVIDER_MODEL[provider]}", agent=agent, no_provider_defaults=True,
                           offline=False, no_inspect=[], agent_args=[], local_config=False, env=[], secret_env=[],
                           allow_tcp=[], allow_host=[], allow_host_port=[], allow_http=[], no_proxy=False,
                           llm_addresses=[], **options)
    return a


def test_a_start_prints_the_provider_s_note_for_the_agent_and_says_the_translation_at_mistral(capsys):
    for provider in cp.PROVIDERS:
        secret(f"{provider.upper()}_API_KEY", KEY)
    added("openrouter")
    added("mistral")
    added("melious")
    ok = lambda *args, **kw: True  # noqa: E731
    llm.validate(launch("openrouter", "claude", "openai/gpt-5"), True, True, ok)
    assert "may not work with Claude Code" in capsys.readouterr().err
    llm.validate(launch("openrouter", "claude"), True, True, ok)
    assert "may not work with Claude Code" not in capsys.readouterr().err
    llm.validate(launch("openrouter", "codex", "openai/gpt-5"), True, True, ok)
    assert "Responses API" in capsys.readouterr().err
    llm.validate(launch("mistral", "codex"), True, True, ok)
    assert "mistral has no OpenAI Responses API of its own: the connection proxy translates" in capsys.readouterr().err
    llm.validate(launch("mistral", "opencode"), True, True, ok)
    assert "agent-sandbox: note: --llm mistral" not in capsys.readouterr().err
    llm.validate(launch("mistral", "claude"), True, True, ok)
    assert "mistral has no Anthropic Messages API of its own" in capsys.readouterr().err
    # translation off: said, and the start goes on (the user's rule; tests/test_llm_agent_matrix.py)
    llm.validate(launch("mistral", "claude", llm_translate="never"), True, True, ok)
    assert "WARNING: --llm mistral: Claude Code speaks only the Anthropic Messages API" in capsys.readouterr().err
    llm.validate(launch("melious", "claude"), True, True, ok)
    assert "translat" not in capsys.readouterr().err


def test_the_plan_names_the_api_style_each_agent_uses_at_a_provider():
    secret("MELIOUS_API_KEY", KEY)
    added("melious")
    assert llm.plan(launch("melious", "claude"))["api"].startswith("anthropic")
    assert llm.plan(launch("melious", "codex"))["api"] == "openai-responses"
    assert llm.plan(launch("melious", "goose"))["api"] == "openai-chat"



# --- review A (0.2.72): hostile answers, what BYOK costs -----------------------------------------------------------

def test_listing_numbers_too_large_for_a_float_are_left_out_not_a_crash():
    """A JSON integer of 400 digits is no float: the readers say "none" for it (never an OverflowError out of
    llm models, which the app and the web interface call too)."""
    huge = 10 ** 400
    odd = {"data": [{"id": "m", "created": huge, "context_length": huge,
                     "pricing": {"prompt": huge, "completion": "1e999"},
                     "top_provider": {"max_completion_tokens": huge}, "max_output_tokens": huge,
                     "meta": {"context_length": huge}}]}
    for provider in ("openrouter", "mistral", "melious"):
        models = llm.discover("openai-compatible", fetcher({"/v1/models": odd, "/v1/models?include_meta=true": odd})[0],
                              provider)
        assert [m["name"] for m in models] == ["m"]
        assert not {"context", "max_output", "price_in", "price_out"} & set(models[0])
        json.dumps(models)
        llm.model_table(models)


class KeyClient:
    def __init__(self, document):
        self.document = document

    def json(self, path):
        assert path == "/v1/key"
        return self.document


@pytest.mark.parametrize("document", [
    {"data": {"limit_remaining": 10 ** 400, "limit": 5}}, {"data": {"limit_remaining": 1.5, "limit": 10 ** 400}},
    {"data": {"usage": 10 ** 400}}, {"data": {"limit_remaining": float("nan")}},
    {"data": {"limit_remaining": float("inf"), "limit": float("inf")}}, {"data": {"limit_remaining": -1e400}},
    {"data": [1]}, {"data": None}, []])
def test_check_reads_a_hostile_key_answer_without_failing_or_making_a_limit_up(document):
    """OpenRouter's /key answer is data: a number that is none (huge, NaN, infinite) says nothing - no traceback,
    no claim that the limit is used up or that USD inf are left."""
    said = []
    endpoint = {"name": "o", "kind": "openai-compatible", "parsed": {"host": "openrouter.ai", "scheme": "https"}}
    llm.provider_checks(endpoint, KeyClient(document), [], None, None, lambda ok, text: said.append((ok, text)))
    assert not any("used up" in text or "inf" in text or "nan" in text.lower() for _, text in said), said


def test_a_byok_request_counts_what_the_upstream_provider_charged_too():
    """OpenRouter's usage.cost of a request on your own provider key (BYOK) is OpenRouter's fee; what the provider
    behind it charged is in cost_details.upstream_inference_cost (is_byok true): both are spent."""
    byok = scan({"model": "m", "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0.001, "is_byok": True,
                                         "cost_details": {"upstream_inference_cost": 0.02}}})
    assert byok["cost"] == pytest.approx(0.021)
    for odd in ("lots", -1, float("nan"), None, True):  # a number that is none: the fee alone
        again = scan({"model": "m", "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0.001,
                                              "is_byok": True, "cost_details": {"upstream_inference_cost": odd}}})
        assert again["cost"] == pytest.approx(0.001)
    # not BYOK: cost is the whole charge, whatever the details say
    plain = scan({"model": "m", "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0.001,
                                          "cost_details": {"upstream_inference_cost": 0.02}}})
    assert plain["cost"] == pytest.approx(0.001)
    # a stream repeats the usage: counted once
    chunk = {"model": "m", "usage": {"prompt_tokens": 1, "cost": 0.001, "is_byok": True,
                                     "cost_details": {"upstream_inference_cost": 0.02}}}
    assert scan(chunk, chunk, sse=True)["cost"] == pytest.approx(0.021)


def test_openrouters_402_for_a_request_too_large_for_the_credits_left_is_not_called_used_up_alone():
    """OpenRouter answers 402 also when the key has credits but this request (max_tokens) would cost more: the agent
    is told so, and the provider's words say how much; Melious' billing_error is plainly the credits."""
    document = json.dumps({"error": {"code": 402, "message": "This request requires more credits, or fewer "
                                                              "max_tokens. You requested up to 64000 tokens, but can "
                                                              "only afford 3250"}}).encode()
    _, text = rt.llm_credits_reply("openrouter", rt.LLM_CREDITS["openrouter"], document, "chat")
    assert "too low for this request" in text and "fewer tokens" in text and "can only afford 3250" in text
    _, text = rt.llm_credits_reply("melious", rt.LLM_CREDITS["melious"],
                                   b'{"error": {"type": "billing_error", "message": "no credits"}}', "chat")
    assert "too low" not in text and "are used up" in text


def test_a_server_that_lists_more_than_500_models_keeps_them_all():
    """Review A: the models kept per server were cut to 500; OpenRouter lists more, so --llm-models all missed some."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("llm_kept", Path(__file__).resolve().parents[1] / "sandbox/llm.py")
    llm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(llm)
    assert llm.MODELS_KEPT >= 1500 and llm.OFFER_LIMIT >= llm.MODELS_KEPT
    # ... and the record really keeps them (the constants alone do not say that remember_models uses them)
    assert run("add", "big", "--provider", "openrouter", "--model", "anthropic/claude-sonnet-4.5")[0] == 0
    llm.remember_models("big", [f"vendor/model-{index}" for index in range(1800)])
    assert len(llm.endpoint("big")["models"]) == 1800
