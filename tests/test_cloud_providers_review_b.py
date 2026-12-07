"""Review B of the cloud providers (0.2.72): what the relay and the agents' files give OpenRouter, Mistral and Melious
that a strict or differently-shaped API would refuse. Each test was written failing first (see the review's commits)."""
import argparse
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import test_llm_loop_live as live  # noqa: E402 - the real proxy's module

llm, rt = live.llm, live.rt
cp = llm.providers_module()
KEY = "sk-cloud-fixture-0123456789abcdef"  # shaped like a key, valid nowhere


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH", "1")


def secret(name, value):
    llm.load_secret_store_module().FileStore().set(name, value)


MODELS = {"openrouter": "anthropic/claude-sonnet-4.5", "mistral": "mistral-large-latest", "melious": "gpt-oss-120b"}


def added(provider, name=None):
    name = name or provider
    assert llm.main(["add", name, "--provider", provider, "--model", MODELS[provider]], out=lambda *_: None) == 0
    return llm.endpoint(name)


def start(provider, agent, model=None, **options):
    found = added(provider)
    a = argparse.Namespace(llm=f"{provider}:{model or MODELS[provider]}", agent=agent, no_provider_defaults=True,
                           llm_addresses=[], **options)
    return found, a


# --- the sampling fields a strict provider takes -----------------------------------------------------------------------

def relay_entry(**changes):
    found = {"name": "x", "kind": "openai-compatible", "provider": "mistral", "params": {}, "forced": {},
             "override": {}, "presets": {}, "loop": dict(llm.LOOP_DEFAULTS),
             "sent": {api: list(keys) for api, keys in llm.SENT["openai-compatible"].items()}}
    found.update(changes)
    return found


def test_mistral_gets_random_seed_and_max_tokens_not_the_openai_names():
    """Mistral's Chat Completions has random_seed (no seed) and max_tokens (no max_completion_tokens): `llm set --param
    seed=` and an agent that sends either OpenAI name reach it under Mistral's own."""
    document = {"model": "mistral-large-latest", "messages": []}
    rt.llm_request(relay_entry(params={"*": {"seed": 7}}), "chat", document)
    assert document["random_seed"] == 7 and "seed" not in document
    agent = {"model": "mistral-large-latest", "max_completion_tokens": 4096, "seed": 3, "messages": []}
    rt.llm_request(relay_entry(), "chat", agent)
    assert agent["max_tokens"] == 4096 and "max_completion_tokens" not in agent
    assert agent["random_seed"] == 3 and "seed" not in agent
    # a ceiling that lowers the agent's own value lowers it under Mistral's name
    capped = {"model": "m", "max_completion_tokens": 9000, "messages": []}
    rt.llm_request(relay_entry(params={"*": {"max_tokens": 4000}}), "chat", capped)
    assert capped["max_tokens"] == 4000 and "max_completion_tokens" not in capped


def test_mistral_gets_tool_call_ids_of_nine_letters_and_digits():
    """Mistral's API refuses a tool call id that is not 9 letters and digits ("Tool call id was call_x but must be
    a-z, A-Z, 0-9, with a length of 9"): the ids of a session that began at another model, a compaction or a harness
    that makes its own (call_..., toolu_...) are mapped, the same id to the same new one in every request, in the
    assistant's call and the tool's answer alike; Mistral's own stay."""
    own = "aB3dE5gH9"
    document = {"model": "m", "messages": [
        {"role": "user", "content": "go"},
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call_8f7a6b5c4d3e2f1", "type": "function", "function": {"name": "bash", "arguments": "{}"}},
            {"id": own, "type": "function", "function": {"name": "read", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "call_8f7a6b5c4d3e2f1", "content": "ok"},
        {"role": "tool", "tool_call_id": own, "content": "ok"}]}
    again = json.loads(json.dumps(document))
    rt.llm_request(relay_entry(), "chat", document)
    rt.llm_request(relay_entry(), "chat", again)
    calls = document["messages"][1]["tool_calls"]
    new = calls[0]["id"]
    assert len(new) == 9 and new.isalnum() and new.isascii() and new != "call_8f7a6b5c4d3e2f1"
    assert calls[1]["id"] == own and document["messages"][3]["tool_call_id"] == own
    assert document["messages"][2]["tool_call_id"] == new
    assert again["messages"][1]["tool_calls"][0]["id"] == new  # the same in the next request
    other = json.loads(json.dumps(again))
    other["messages"][1]["tool_calls"][0]["id"] = other["messages"][2]["tool_call_id"] = "call_other"
    rt.llm_request(relay_entry(provider="openrouter"), "chat", other)
    assert other["messages"][1]["tool_calls"][0]["id"] == "call_other"  # only Mistral is that strict


def test_other_providers_keep_the_openai_names():
    for provider in ("openrouter", "melious", None):
        document = {"model": "m", "max_completion_tokens": 4096, "seed": 3, "messages": []}
        rt.llm_request(relay_entry(provider=provider), "chat", document)
        assert document["seed"] == 3 and document["max_completion_tokens"] == 4096
        assert "random_seed" not in document and "max_tokens" not in document


def test_a_cloud_model_gets_the_profiles_sampling_but_not_its_local_speed_ceiling():
    """The model profiles come from the local-model research: their max_tokens (8192, 16384) keeps a slow local server
    from generating for ten minutes. At OpenRouter, Mistral or Melious it would only cut a long file in two, so the
    profile's sampling applies there and its answer ceiling does not; a local server keeps both."""
    secret("OPENROUTER_API_KEY", KEY)
    found, a = start("openrouter", "opencode", "openai/gpt-oss-120b")
    a.no_llm_profile = False
    found, model = llm.selection(a)
    values = llm.effective_params(found, model, {})[0]
    assert values["temperature"] == 1.0 and "max_tokens" not in values
    assert "max_tokens" not in llm.proxy_params(a, found, model)["presets"].get(model, {})
    local = dict(found, kind="lmstudio", url="http://127.0.0.1:1234",
                 parsed={**found["parsed"], "scheme": "http", "host": "127.0.0.1", "loopback": True})
    assert llm.effective_params(local, model, {})[0]["max_tokens"] == 16384


def test_the_proxy_entry_names_the_provider():
    secret("MISTRAL_API_KEY", KEY)
    found, a = start("mistral", "opencode")
    assert llm.proxy_params(a, found, MODELS["mistral"])["provider"] == "mistral"
    secret("OPENROUTER_API_KEY", KEY)
    found, a = start("openrouter", "opencode")
    assert llm.proxy_params(a, found, MODELS["openrouter"])["provider"] == "openrouter"
    assert "provider" not in llm.proxy_params(*(lambda e, b: (b, {**e, "parsed": {**e["parsed"], "host": "x.test"}},
                                                              "m"))(found, a))


def test_claude_code_is_told_the_window_of_an_openrouter_claude_id():
    """OpenRouter's Anthropic ids are vendor/name with dots (anthropic/claude-sonnet-4.5): no ID that starts with
    claude-, which is all Claude Code knows (llm.claude_window_environment), so it assumes a window of its own and
    compacts too late for a 200k model. The listing's window is told it; a plain claude- ID keeps its own."""
    secret("OPENROUTER_API_KEY", KEY)
    found = added("openrouter")
    for model in ("anthropic/claude-3.5-haiku", "anthropic/claude-sonnet-4.5"):
        assert llm.main(["set", "openrouter", "--model", model, "--param", "num_ctx=200000"],
                        out=lambda *_: None) == 0
        a = argparse.Namespace(llm=f"openrouter:{model}", agent="claude", no_provider_defaults=True, llm_addresses=[])
        env = llm.agent_environment(a)
        assert env["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] == "200000", model
        assert env["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] == "200000" and env["ANTHROPIC_MODEL"] == model
    assert llm.main(["set", "openrouter", "--model", "claude-sonnet-4-5", "--param", "num_ctx=200000"],
                    out=lambda *_: None) == 0
    a = argparse.Namespace(llm="openrouter:claude-sonnet-4-5", agent="claude", no_provider_defaults=True,
                           llm_addresses=[])
    assert "CLAUDE_CODE_MAX_CONTEXT_TOKENS" not in llm.agent_environment(a)
    assert found["name"] == "openrouter"


LISTED = [{"name": "anthropic/claude-3.5-haiku", "context": 200000, "max_output": 8192, "capabilities": ["tools"]},
          {"name": "vendor/big-output", "context": 1000000, "max_output": 128000, "capabilities": ["tools"]},
          {"name": "vendor/unsaid", "context": 65536, "capabilities": ["tools"]}]


def listed_start(monkeypatch, agent="opencode", model="anthropic/claude-3.5-haiku", **options):
    """A start of OpenRouter whose listing (what GET /models said) is LISTED."""
    secret("OPENROUTER_API_KEY", KEY)
    found = added("openrouter")
    monkeypatch.delenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH")
    monkeypatch.setattr(llm, "endpoint_models", lambda *args, **kw: [dict(m) for m in LISTED])
    a = argparse.Namespace(llm=f"openrouter:{model}", agent=agent, no_provider_defaults=True, llm_addresses=[],
                           vpn=None, dry_run=False, llm_models=None, **options)
    return found, a, model


def test_a_models_listed_output_limit_is_the_ceiling_the_agents_are_held_to(monkeypatch):
    """OpenRouter says how many tokens one answer of a model may have (top_provider.max_completion_tokens: 8192 for
    claude-3.5-haiku). OpenCode asks for up to 32768 by default and Claude Code for 32000 of a model it does not know:
    the relay holds every request to the listed limit, and OpenCode's limit.output says it."""
    found, a, model = listed_start(monkeypatch)
    presets = llm.proxy_params(a, found, model)["presets"]
    assert presets[model]["max_tokens"] == 8192
    assert presets["vendor/big-output"]["max_tokens"] == 128000
    assert "max_tokens" not in presets.get("vendor/unsaid", {})
    entry = llm.proxy_params(a, found, model)
    document = {"model": model, "max_tokens": 32000, "messages": []}
    rt.llm_request(entry, "chat", document)
    assert document["max_tokens"] == 8192
    config = llm.opencode_layer(a, found, model)[0]
    models = config["provider"][llm.provider_id(found)]["models"]
    assert models[model]["limit"] == {"context": 200000, "output": 8192}
    assert models["vendor/big-output"]["limit"]["output"] == 32768  # (OpenCode's own most: OUTPUT_LIMIT)


def test_the_first_start_of_a_new_endpoint_tells_the_agent_the_listed_window_of_its_own_model(monkeypatch):
    """`llm add --provider` lists nothing, so the record has no window yet and a cloud provider has no per-model call:
    the start that reads the listing now told the agent none for its own model (the other models got theirs)."""
    found, a, model = listed_start(monkeypatch, agent="goose")
    assert not found.get("contexts")
    assert llm.agent_environment(a)["GOOSE_CONTEXT_LIMIT"] == "200000"
    a.agent = "nanobot"
    assert llm.nanobot_config(a)["agents"]["defaults"]["contextWindowTokens"] == 200000


def test_all_models_of_a_big_listing_offer_the_tool_capable_ones_first_and_no_image_generators(monkeypatch):
    """--llm-models all at OpenRouter: hundreds of models, a third without tool calling (no use to a coding agent) and
    image generators (no chat). The Codex profiles are cut at CODEX_PROFILES, the pickers are long: the ones that can
    work come first, the image generators are not offered at all."""
    secret("OPENROUTER_API_KEY", KEY)
    added("openrouter")
    monkeypatch.delenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH")
    listing = [{"name": f"v/plain-{i}", "context": 8192, "capabilities": ["text"]} for i in range(150)]
    listing += [{"name": f"v/tools-{i}", "context": 65536, "capabilities": ["text", "tools"]} for i in range(30)]
    listing += [{"name": "v/flux", "context": 4096, "capabilities": ["image"]}]
    monkeypatch.setattr(llm, "endpoint_models", lambda *args, **kw: [dict(m) for m in listing])
    a = argparse.Namespace(llm="openrouter:v/tools-3", agent="codex", no_provider_defaults=True, llm_addresses=[],
                           vpn=None, dry_run=False, llm_models=None)
    names = llm.offered_models(a)[0]
    assert names[0] == "v/tools-3" and "v/flux" not in names and len(names) == 180
    assert set(names[:30]) == {f"v/tools-{i}" for i in range(30)}
    profiles = llm.codex_profiles(names[1:llm.CODEX_PROFILES + 1])
    assert all(f"v/tools-{i}" in profiles for i in range(30) if i != 3)  # (3: the start's own, its main profile)
    # a server of your own lists no such judgement: its order and models stay
    found = llm.endpoint("openrouter")
    assert llm.offer_names({**found, "url": "http://127.0.0.1:1", "parsed": {**found["parsed"], "host": "127.0.0.1"}},
                           listing)[:3] == ["v/plain-0", "v/plain-1", "v/plain-2"]


def test_your_own_max_tokens_wins_over_the_listings(monkeypatch):
    found, a, model = listed_start(monkeypatch)
    assert llm.main(["set", "openrouter", "--param", "max_tokens=20000"], out=lambda *_: None) == 0
    entry = llm.proxy_params(a, llm.endpoint("openrouter"), model)
    document = {"model": model, "max_tokens": 32000, "messages": []}
    rt.llm_request(entry, "chat", document)
    assert document["max_tokens"] == 20000


def test_a_body_that_only_needs_the_rename_is_rewritten():
    """llm_body sends the body again only when something changed: the rename is a change."""
    body = json.dumps({"model": "mistral-large-latest", "seed": 5, "messages": []}).encode()
    head = b"POST /v1/chat/completions HTTP/1.1\r\nHost: api.mistral.ai\r\nContent-Type: application/json\r\n" \
           b"Content-Length: %d\r\n\r\n" % len(body)
    headers = [("Host", "api.mistral.ai"), ("Content-Type", "application/json"),
               ("Content-Length", str(len(body)))]
    new_head, parts, done = rt.llm_body(head, iter([(body, body)]), headers, relay_entry(), "chat")
    sent = json.loads(b"".join(payload for _, payload in parts))
    assert sent == {"model": "mistral-large-latest", "random_seed": 5, "messages": []}
    assert done["renamed"] == {"seed": "random_seed"} and f"Content-Length: {len(json.dumps(sent, separators=(',', ':')))}".encode() in new_head
