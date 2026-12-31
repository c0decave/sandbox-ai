"""Every agent with every kind of LLM server (user request 2026-12-13: "sind alle agents die wir haben so mit configs und
setups erweitert, dass sie mit allen supporteten APIs/LLM-Servern funktionieren?"; rule 2026-12-12: what an agent
cannot do is said at the start, and the start runs - never a refusal).

The matrix agent x server kind is built from the code (llm.agent_matrix); docs/guide/llm.md and docs/guide/de/llm.md
carry it, and a test here keeps both tables the same as the code's. The fixes this round made have a regression test
each: the start that says and runs where an agent's API is not at the server and the translation is off, what the
start says of a model's missing tools or images for every agent (not only through the translation), the API paths of
a server whose base has no /v1 (Gemini's OpenAI-compatible endpoint), and the negative findings of `llm check` that
make a start translate for a server older than the one that introduced an API."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


llm = load("sandbox_llm_agent_matrix", "sandbox/llm.py")
rt = load("sandbox_runtime_agent_matrix", "sandbox/runtime.py")
KEY = "sk-matrix-fixture-0123456789abcdef"  # shaped like a key, valid nowhere
OK = lambda *args, **kw: True  # noqa: E731 - validate's within_ceiling


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH", "1")


def run(*argv):
    lines = []
    status = llm.main(list(argv), out=lines.append)
    return status, "\n".join(lines)


def add(name, *options, kind="openai-compatible", url="https://gw.example.org"):
    status, text = run("add", name, "--kind", kind, "--url", url, "--model", "m", *options)
    assert status == 0, text
    return llm.endpoint(name)


def launch(agent, name="gw", model="m", **options):
    return argparse.Namespace(llm=f"{name}:{model}", agent=agent, no_provider_defaults=True, offline=False,
                              no_inspect=[], agent_args=[], local_config=False, env=[], secret_env=[], allow_tcp=[],
                              allow_host=[], allow_host_port=[], allow_http=[], no_proxy=False, llm_addresses=[],
                              llm_param=[], vpn=None, **options)


# --- an agent's API is not at the server and nothing translates: said, never refused ------------------------------------

@pytest.mark.parametrize("agent,api", [("claude", "Anthropic Messages API"), ("codex", "OpenAI Responses API")])
def test_regression_a_start_with_translation_off_says_the_gap_and_runs(agent, api, capsys):
    """Claude Code (Messages) and Codex (Responses) at a server that has Chat Completions only, with the translation
    off (--translate never, --llm-translate never): the start printed a refusal for Claude Code (user rule: say it, let
    it run) and nothing at all for Codex, which then met 404s. Now both: one WARNING line with what works instead, and
    the start goes on."""
    add("gw", "--translate", "never")
    found, model = llm.validate(launch(agent), True, True, OK)
    assert (found["name"], model) == ("gw", "m")
    err = capsys.readouterr().err
    line = next(line for line in err.splitlines() if "WARNING" in line and api in line)
    assert "--llm gw" in line and "--translate never" in line and "the start goes on" in line
    assert "OpenCode" in line or "Ollama" in line, "what works instead"


def test_the_gap_is_said_for_the_start_s_own_switch_too(capsys):
    add("gw")
    llm.validate(launch("claude"), True, True, OK)
    assert "WARNING" not in capsys.readouterr().err  # (auto: translated, said as a note)
    llm.validate(launch("claude", llm_translate="never"), True, True, OK)
    assert "WARNING: --llm gw: Claude Code speaks only the Anthropic Messages API" in capsys.readouterr().err
    llm.validate(launch("opencode", llm_translate="never"), True, True, OK)
    assert "WARNING" not in capsys.readouterr().err  # (Chat Completions agents have nothing to translate)


def test_api_gap_is_none_where_the_server_has_the_api_or_the_agent_speaks_chat():
    for kind in ("ollama", "lmstudio", "llamacpp", "vllm"):
        found = add(kind, kind=kind, url="https://s.example.org")
        assert llm.api_gap(found, "claude", "never") is None and llm.api_gap(found, "codex", "never") is None
    plain = add("plain", "--translate", "never")
    assert llm.api_gap(plain, "claude") and llm.api_gap(plain, "codex")
    assert llm.api_gap(plain, "claude", "auto") is None and llm.api_gap(plain, "codex", "always") is None
    assert all(llm.api_gap(plain, agent) is None for agent in set(llm.AGENTS) - {"claude", "codex"})
    lite = add("lite", "--anthropic", "--translate", "never")
    assert llm.api_gap(lite, "claude") is None and llm.api_gap(lite, "codex") is not None


# --- what the model of the server cannot do is said for every agent, not only through the translation ---------------

def listing(a, found, caps):
    a._llm_server_models = (found["name"], (list(caps), {}, "server"))
    a._llm_server_caps = (found["name"], caps)
    return a


@pytest.mark.parametrize("agent", [agent for agent in llm.AGENTS if agent not in ("claude", "codex")])
def test_regression_a_chat_agent_is_told_that_the_model_has_no_tool_calls(agent, capsys):
    """The start said "no tool calls (the agent would only chat)" only for Claude Code and Codex on a translated
    server; OpenCode, Goose and the others on the same model started without a word, and the model only chatted
    (user request 2026-12-13: what the server cannot do is said at the start, the agent runs all the same)."""
    found = add("gw")
    a = listing(launch(agent), found, {"m": ["tools", "vision"], "plain": []})
    a.llm = "gw:plain"
    llm.validate(a, True, True, OK)
    err = capsys.readouterr().err
    line = next(line for line in err.splitlines() if "plain at this server has no tool calls" in line)
    assert "--llm gw" in line and "no images" in line and "still runs" in line
    assert "translates" not in err, "no translation for an agent of Chat Completions"


def test_the_note_is_one_line_per_start_and_only_what_the_listing_says(capsys):
    found = add("gw")
    a = listing(launch("opencode"), found, {"m": ["tools", "vision", "reasoning"], "plain": []})
    llm.validate(a, True, True, OK)  # the model with everything: no word
    assert "has no" not in capsys.readouterr().err
    a = listing(launch("opencode"), found, {"m": []})  # a listing that reports no ability at all says nothing
    llm.validate(a, True, True, OK)
    assert "has no" not in capsys.readouterr().err
    a = listing(launch("claude"), found, {"m": ["tools"], "plain": []})
    a.llm = "gw:plain"
    llm.validate(a, True, True, OK)
    err = capsys.readouterr().err
    assert err.count("plain at this server has no") == 1  # (translated: not said twice)


class Sock:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def version(self):
        return "TLSv1.3"


def checked(found, monkeypatch, models=(), answers=None, **options):
    """llm.check of FOUND against a server that does not exist: the listing MODELS, the probe of each API path ANSWERS
    ({path: "yes"|"no"|"auth"}; the others "yes"), the lines it printed."""
    answers = answers or {}
    monkeypatch.setattr(llm, "endpoint_models", lambda endpoint, client=None, get=None: list(models))
    monkeypatch.setattr(llm, "probe", lambda client, path: answers.get(path, "yes"))
    monkeypatch.setattr(llm, "resolve", lambda host, port: ["203.0.113.5"])
    monkeypatch.setattr(llm, "tls_context", lambda endpoint: type("C", (), {
        "wrap_socket": lambda self, sock, server_hostname=None: Sock()})())
    lines = []
    llm.check(found, out=lines.append, connect=lambda *a, **k: Sock(), client=object(), **options)
    return "\n".join(lines)


def test_llm_check_says_what_the_model_lacks_for_a_native_agent_too(monkeypatch):
    """llm check --agent opencode (Chat Completions, no translation) printed nothing of the listing's tool and image
    abilities; --agent claude on a translated server did."""
    found = add("gw")
    models = [{"name": "m", "capabilities": ["tools", "vision"]}, {"name": "plain", "capabilities": []}]
    text = checked(found, monkeypatch, models, agent="opencode", model="plain")
    assert "plain: no tool calls (the agent would only chat) (the listing says so); opencode still runs" in text
    assert "plain: no images (the listing says so); opencode still runs" in text and "the server's own error" in text


# --- a server older than the version that introduced an API: what `llm check` found is remembered, a start translates

@pytest.mark.parametrize("kind,agent,path,api", [
    ("ollama", "claude", "/v1/messages", "messages"),
    ("lmstudio", "claude", "/v1/messages", "messages"),
    ("llamacpp", "codex", "/v1/responses", "responses"),
    ("vllm", "codex", "/v1/responses", "responses")])
def test_regression_an_old_local_server_without_the_api_is_translated_after_a_check(kind, agent, path, api, monkeypatch):
    """Ollama before 0.14.0, LM Studio before 0.4.1 ... are taken to have the Anthropic Messages API for good by their
    kind (and the Responses API likewise): Claude Code and Codex then met 404s, and `llm check` said FAIL and
    remembered nothing (only an openai-compatible server's findings were kept). The negative finding is kept too, and
    the translation of auto applies from then on."""
    found = add("old", kind=kind, url="https://s.example.org")
    assert llm.translation(found) == {"messages": False, "responses": False}
    text = checked(found, monkeypatch, [{"name": "m"}], agent=agent, answers={path: "no"})
    assert "not at " + path in text and "translates between it and Chat Completions" in text
    kept = llm.endpoint("old")
    assert kept["native_not"] == [api] and api not in kept["native"]
    assert llm.translation(kept)[api] is True and llm.translation(kept)["messages" if api == "responses" else "responses"] is False
    assert "a check found none" in llm.translation_text(kept, agent)
    # the other kinds' policy words still win: never, and a later check that finds the API again
    assert llm.translation(dict(kept, translate="never"))[api] is False
    checked(kept, monkeypatch, [{"name": "m"}], agent=agent)
    again = llm.endpoint("old")
    assert again["native_not"] == [] and api in again["native"] and llm.translation(again)[api] is False


def test_an_endpoint_marked_anthropic_keeps_its_mark_whatever_one_check_found(monkeypatch):
    found = add("lite", "--anthropic")
    checked(found, monkeypatch, [{"name": "m"}], agent="claude", answers={"/v1/messages": "no"})
    kept = llm.endpoint("lite")
    assert kept["native_not"] == ["messages"] and llm.anthropic_api(kept) is True  # (your --anthropic is your word)


def test_native_not_is_checked_and_shown(monkeypatch):
    store = llm.load_store()
    with pytest.raises(ValueError, match="native_not"):
        llm.check_record("x", {"kind": "ollama", "url": "http://127.0.0.1:11434", "native_not": ["chat"]})
    found = add("old", kind="ollama", url="https://s.example.org")
    checked(found, monkeypatch, [{"name": "m"}], agent="claude", answers={"/v1/messages": "no"})
    kept = llm.endpoint("old")
    assert "APIs its last check did not find: Anthropic Messages" in "\n".join(llm.describe(kept))
    assert llm.public_view(kept)["native_not"] == ["messages"]
    assert store is not None


# --- a server whose OpenAI-compatible base has no /v1 (Gemini: .../v1beta/openai) ---------------------------------------

GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai"


def test_regression_every_agent_gets_the_base_as_it_is_where_the_server_has_no_v1():
    """The agents got the URL with /v1 added whatever the server's own base was: Gemini's OpenAI-compatible endpoint
    (.../v1beta/openai/chat/completions) was asked at .../v1beta/openai/v1/chat/completions, a 404 in every agent.
    `llm add --no-v1`: the URL is the OpenAI base itself, nothing is added."""
    status, text = run("add", "gem", "--kind", "openai-compatible", "--url", GEMINI, "--no-v1", "--model",
                       "gemini-2.5-pro", "--api-key-secret", "GEMINI_API_KEY")
    assert status == 0, text
    found = llm.endpoint("gem")
    assert found["no_v1"] is True and found["url"] == GEMINI and found["parsed"]["prefix"] == "/v1beta/openai"
    assert llm.agent_url(found) == GEMINI and llm.agent_url(found, "anthropic") == GEMINI
    for agent in llm.AGENTS:
        a = launch(agent, "gem", "gemini-2.5-pro")
        assert llm.plan(a)["agent_url"] == (GEMINI if agent != "claude" else GEMINI)
    assert f'base_url = "{GEMINI}"' in llm.codex_profile(found, "gemini-2.5-pro")
    config = llm.opencode_config(found, "gemini-2.5-pro")
    assert config["provider"]["llm-gem"]["options"]["baseURL"] == GEMINI
    assert llm.agent_environment(launch("goose", "gem", "gemini-2.5-pro"), windows=False)["OPENAI_BASE_URL"] == GEMINI
    assert llm.nanobot_config(launch("nanobot", "gem", "gemini-2.5-pro"))["providers"]["custom"]["apiBase"] == GEMINI
    assert "/v1" not in llm.hermes_config(launch("hermes", "gem", "gemini-2.5-pro"))["model"]["base_url"].split("openai")[-1]
    assert all(agent in llm.public_view(found)["agents"] for agent in llm.AGENTS)
    assert llm.public_view(found)["no_v1"] is True and "no /v1" in "\n".join(llm.describe(found))
    assert llm.record_of(found)["no_v1"] is True


def test_a_url_that_ends_in_v1_keeps_it_with_no_v1_and_the_flag_is_checked():
    add("kept", "--no-v1", url="https://api.example.org/openai/v1")
    kept = llm.endpoint("kept")
    assert kept["url"] == "https://api.example.org/openai/v1" and llm.agent_url(kept) == kept["url"]
    plain = add("plain", url="https://api.example.org/openai/v1")
    assert plain["url"] == "https://api.example.org/openai" and llm.agent_url(plain) == "https://api.example.org/openai/v1"
    assert "no_v1" not in llm.record_of(plain) and plain["no_v1"] is False
    with pytest.raises(ValueError, match="no_v1 is true or false"):
        llm.check_record("x", {"kind": "openai-compatible", "url": GEMINI, "no_v1": "yes"})


def test_the_client_asks_a_server_without_v1_at_its_own_paths(monkeypatch):
    """llm models / check read GET /v1/models and probe /v1/chat/completions: below a base with no /v1 they are
    /models and /chat/completions."""
    found = add("gem", "--no-v1", url=GEMINI)
    asked = []

    class Opener:
        def open(self, request, timeout=None):
            asked.append((request.get_method(), request.full_url))
            raise OSError("not a server")
    client = llm.Client(found, opener=Opener())
    for path in ("/v1/models", "/v1/chat/completions", "/v1/responses", "/v1/models?include_meta=true", "/v1/messages"):
        with pytest.raises(OSError):
            client.call(path, body=None if path.startswith("/v1/models") else {})
    assert [url for _, url in asked] == [GEMINI + "/models", GEMINI + "/chat/completions", GEMINI + "/responses",
                                         GEMINI + "/models?include_meta=true", GEMINI + "/v1/messages"]
    plain = llm.Client(add("plain"), opener=Opener())
    asked.clear()
    with pytest.raises(OSError):
        plain.call("/v1/models")
    assert asked == [("GET", "https://gw.example.org/v1/models")]


def test_check_probes_the_paths_of_a_server_without_v1(monkeypatch):
    found = add("gem", "--no-v1", url=GEMINI)
    seen = []
    monkeypatch.setattr(llm, "probe", lambda client, path: seen.append(path) or "yes")
    text = checked(found, monkeypatch, [{"name": "m"}], agent="opencode")
    assert "at /chat/completions" in text and "/v1/chat/completions" not in text
    assert "/v1beta/openai/chat/completions" not in text  # (the path as asked of the endpoint: below its URL)


def test_the_relay_translates_to_the_chat_completions_path_of_a_server_without_v1():
    entry = {"no_v1": True}
    assert rt.llm_xlate_path("/v1beta/openai/v1/messages?beta=true", entry) == "/v1beta/openai/chat/completions"
    assert rt.llm_xlate_path("/v1beta/openai/responses", entry) == "/v1beta/openai/chat/completions"
    assert rt.llm_xlate_path("/v1/messages", entry) == "/chat/completions"
    assert rt.llm_xlate_path("/v1/messages") == "/v1/chat/completions" == rt.llm_xlate_path("/v1/messages", {})
    assert rt.llm_xlate_path("/v1/responses", {"no_v1": False}) == "/v1/chat/completions"
    assert rt.llm_xlate_path("/v1beta/openai/v1/messages/count_tokens", entry) is None


def test_the_proxy_entry_carries_the_flag():
    add("gem", "--no-v1", url=GEMINI)
    assert llm.proxy_entry(launch("claude", "gem"))[0]["no_v1"] is True
    add("plain")
    assert "no_v1" not in llm.proxy_entry(launch("claude", "plain"))[0]


def test_e2e_claude_code_and_codex_through_the_proxy_to_a_server_without_v1(tmp_path):
    """The real proxy in front of a server whose base is /v1beta/openai: Claude Code's /v1/messages and its model list,
    Codex's /responses reach it at .../chat/completions and .../models."""
    sys.path.insert(0, str(ROOT / "tests"))
    import llm_chat_only as chat
    import test_llm_translate as tt
    reply = {"id": "chatcmpl-1", "model": "m", "choices": [{"index": 0, "finish_reason": "stop", "message": {
        "role": "assistant", "content": "Done."}}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}}
    server = chat.Server(lambda document: (200, json.dumps(reply).encode(), False))
    relay = chat.Relay(tmp_path, server.port, prefix="/v1beta/openai", no_v1=True)
    try:
        head, body = chat.dechunk(relay.post("/v1beta/openai/v1/messages", tt.claude_request(stream=False), headers=[
            ("anthropic-version", "2023-06-01"), ("Authorization", f"Bearer {llm.PLACEHOLDER}")]))
        assert b" 200 " in head.split(b"\r\n", 1)[0] and json.loads(body)["content"] == [{"type": "text", "text": "Done."}]
        head, body = chat.dechunk(relay.post("/v1beta/openai/responses", tt.codex_request(stream=False)))
        assert b" 200 " in head.split(b"\r\n", 1)[0]
        relay.request("GET", "/v1beta/openai/v1/models", headers=[("anthropic-version", "2023-06-01")])
        assert chat.ChatOnly.paths[:2] == ["/v1beta/openai/chat/completions"] * 2
        assert chat.ChatOnly.paths[2] == "/v1beta/openai/models"
    finally:
        relay.close()
        server.close()


# --- the matrix, cell by cell: what each agent is given for each kind of server ----------------------------------------

def agent_config(agent, found, model):
    """(base URL, key) as AGENT's configuration has them for the endpoint FOUND, read from the files and variables a start
    writes (the writer of each agent's own: llm.codex_profile, opencode_config, hermes_config ...)."""
    a = launch(agent, found["name"], model)
    pid = llm.provider_id(found)
    if agent == "claude":
        env = llm.claude_environment(found, model)
        return env["ANTHROPIC_BASE_URL"], env["ANTHROPIC_AUTH_TOKEN"]
    if agent == "codex":
        text = llm.codex_profile(found, model)
        return re.search(r'base_url = "([^"]+)"', text)[1], re.search(r'env_key = "([^"]+)"', text)[1]
    if agent in ("opencode", "opencode2"):
        options = llm.opencode_config(found, model)["provider"][pid]["options"]
        return options["baseURL"], options["apiKey"]
    if agent == "hermes":
        section = llm.hermes_config(a)["model"]
        return section["base_url"], section.get("api_key") or llm.agent_environment(a, windows=False)["OPENROUTER_API_KEY"]
    if agent == "dsh":
        return llm.dsh_config(a)["route"]["baseURL"], llm.agent_environment(a, windows=False)[llm.KEY_VARIABLE]
    if agent == "qwen":
        entry = llm.qwen_settings(a)["modelProviders"]["openai"][0]
        return entry["baseUrl"], llm.agent_environment(a, windows=False)["OPENAI_API_KEY"]
    if agent == "goose":
        env = llm.agent_environment(a, windows=False)
        return env["OPENAI_BASE_URL"], env["OPENAI_API_KEY"]
    if agent == "openhands":
        settings = llm.openhands_llm(a)
        return settings["base_url"], settings["api_key"]
    if agent == "nanobot":
        provider = llm.nanobot_config(a)["providers"]["custom"]
        return provider["apiBase"], provider["apiKey"]
    if agent == "letta":
        env = llm.letta_environment(a, found)
        return env[llm.LETTA_URL_VARIABLE], env[llm.LETTA_KEY_VARIABLE]
    if agent == "pi":
        provider = llm.pi_llm(a)["provider"]["config"]
        return provider["baseUrl"], provider["apiKey"]
    if agent == "omp":
        provider = llm.omp_llm(a)["models"]["providers"][llm.OMP_PROVIDER]
        return provider["baseUrl"], provider["apiKey"]
    if agent == "vibe":
        provider = llm.vibe_llm(a)
        return provider["providers"][0]["api_base"], provider["key"]
    if agent == "zcode":
        setup = llm.zcode_llm(a)
        return setup["url"], setup["key"]
    raise AssertionError(agent)


COLUMNS = [(name, label, found) for name, label, found in llm.matrix_servers()]


@pytest.mark.parametrize("agent", llm.AGENTS)
@pytest.mark.parametrize("name,label,column", COLUMNS, ids=[c[0] for c in COLUMNS])
@pytest.mark.parametrize("model", ["m1", "org/Model-7B:q4"])
def test_every_cell_of_the_matrix_has_its_configuration(agent, name, label, column, model, tmp_path):
    """Each agent with each kind of server (and a model id with a vendor and a tag): the URL its own configuration
    carries is the server's root with /v1 (Claude Code: the root), and the key it carries is the placeholder - the
    proxy's, never a key; the endpoint is stored and read back as a start reads it."""
    record = {"kind": column["kind"], "url": column["url"], **({"anthropic": True} if column["anthropic"] else {}),
              "api_key_secret": "K"}
    store = llm.load_store()
    store["endpoints"]["cell"] = record
    llm.save_store(store)
    found = llm.endpoint("cell")
    url, key = agent_config(agent, found, model)
    root = found["parsed"]["origin"] + found["parsed"]["prefix"]
    if found["parsed"]["loopback"] and found["parsed"]["scheme"] == "http":
        root = root.replace("localhost", "127.0.0.1")
    assert url == (root if agent == "claude" else root + "/v1")
    assert key in (llm.PLACEHOLDER, llm.KEY_VARIABLE, llm.HERMES_OPENROUTER_PLACEHOLDER)
    cell = next(row for row in llm.agent_matrix()["agents"] if row["id"] == agent)["cells"][name]
    api = llm.AGENT_API.get(agent)
    translated = bool(api) and llm.translation(found)[api]
    assert (cell["via"] == "translation") == translated
    assert (llm.plan(launch(agent, "cell", model))["translation"] is not None) == translated


# --- the key dimension: no key, an API key, header secrets - the same for every agent --------------------------------

def secret(name, value):
    llm.load_secret_store_module().FileStore().set(name, value)


@pytest.mark.parametrize("agent", llm.AGENTS)
@pytest.mark.parametrize("mode", ["none", "key", "headers", "both"])
def test_the_key_of_each_mode_is_put_on_the_wire_for_each_agent(agent, mode, monkeypatch):
    """What each agent sends (its placeholder as Authorization: Bearer, Claude Code's as ANTHROPIC_AUTH_TOKEN): the
    proxy swaps it for the key, drops it where there is no key, and adds the header secrets - the agent never has
    either (a test per agent: the placeholder is the one the agent's configuration carries)."""
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    secret("MATRIX_KEY", KEY)
    secret("MATRIX_CF", "cf-secret-value-0123")
    options = [*(["--api-key-secret", "MATRIX_KEY"] if mode in ("key", "both") else []),
               *(["--header-secret", "CF-Access-Client-Secret=MATRIX_CF"] if mode in ("headers", "both") else [])]
    add("gw", *options, url="https://gw.example.org/proxy")
    a = launch(agent)
    entry = llm.proxy_entry(a, get=lambda name: {"MATRIX_KEY": KEY, "MATRIX_CF": "cf-secret-value-0123"}.get(name))[0]
    placeholder = llm.placeholder_for(a, llm.endpoint("gw"))
    for path in ("/proxy/v1/chat/completions", "/proxy/v1/messages", "/proxy/v1/responses", "/proxy/v1/models"):
        head = (f"POST {path} HTTP/1.1\r\nHost: gw.example.org\r\nAuthorization: Bearer {placeholder}\r\n\r\n").encode()
        new, name = rt.llm_head([entry], "https", "gw.example.org", 443, path, head)
        assert name == "gw" and placeholder.encode() not in new
        assert (f"Authorization: Bearer {KEY}".encode() in new) == (mode in ("key", "both"))
        assert (b"Authorization:" in new) == (mode in ("key", "both"))  # (no key: the placeholder goes nowhere)
        assert (b"CF-Access-Client-Secret: cf-secret-value-0123" in new) == (mode in ("headers", "both"))
    # Claude Code with an x-api-key of its own (ANTHROPIC_API_KEY): swapped in place
    head = f"POST /proxy/v1/messages HTTP/1.1\r\nHost: gw.example.org\r\nx-api-key: {placeholder}\r\n\r\n".encode()
    new, _ = rt.llm_head([entry], "https", "gw.example.org", 443, "/proxy/v1/messages", head)
    assert placeholder.encode() not in new and (f"x-api-key: {KEY}".encode() in new) == (mode in ("key", "both"))


def test_show_and_the_json_say_the_gap_as_the_start_does():
    """llm show and llm list --json (what the app's LLM page and the web read) say what a start says: with the
    translation off, Claude Code and Codex meet the server's own refusal."""
    add("plain", "--translate", "never")
    shown = " ".join(" ".join(llm.describe(llm.endpoint("plain"))).split())  # (its fields aligned, values wrapped)
    assert "claude Anthropic Messages API not at the server and the translation is off" in shown
    assert "codex OpenAI Responses API not at the server" in shown and "a start says so and goes on" in shown
    view = llm.public_view(llm.endpoint("plain"))
    assert set(view["gaps"]) == {"claude", "codex"} and "--translate never" in view["gaps"]["claude"]
    add("fine")
    assert llm.public_view(llm.endpoint("fine"))["gaps"] == {}
    assert "translation is off" not in "\n".join(llm.describe(llm.endpoint("fine")))


# --- the guide carries the matrix the code has ------------------------------------------------------------------------

def guide_table(path):
    text = (ROOT / path).read_text()
    found = re.search(r"<!-- llm-matrix:start -->\n(.*?)<!-- llm-matrix:end -->", text, re.S)
    assert found, f"{path}: the matrix block (llm-matrix:start/end) is missing"
    return found[1]


@pytest.mark.parametrize("lang,path", [("en", "docs/guide/llm.md"), ("de", "docs/guide/de/llm.md")])
def test_the_guides_matrix_is_the_codes(lang, path):
    """docs/guide/llm.md and docs/guide/de/llm.md carry the table llm.matrix_markdown generates from the code (agent x
    kind of server: works / translated). A server, an agent or an API that changes in the code changes this table: paste
    the generated one between the markers."""
    assert guide_table(path) == llm.matrix_markdown(lang), (
        f"{path}: the matrix differs from the code's; this is what llm.matrix_markdown({lang!r}) generates:\n"
        + llm.matrix_markdown(lang))


def test_the_matrix_has_every_agent_and_every_server_the_code_knows():
    matrix = llm.agent_matrix()
    assert [row["id"] for row in matrix["agents"]] == list(llm.AGENTS)
    assert set(llm.AGENT_TITLES) == set(llm.AGENTS)
    cloud = list(llm.providers_module().PROVIDERS)
    assert [s["id"] for s in matrix["servers"]] == [name for name, _, _ in llm.MATRIX_KINDS] + cloud
    assert {kind for _, _, record in llm.MATRIX_KINDS for kind in [record["kind"]]} == set(llm.KINDS)
    for row in matrix["agents"]:
        assert row["api"] == {"claude": "messages", "codex": "responses"}.get(row["id"], "chat")
        assert set(row["cells"]) == {s["id"] for s in matrix["servers"]}
        if row["api"] == "chat":
            assert all(cell["via"] == "native" for cell in row["cells"].values())
    # the sentences of the guide the matrix stands on (translation is the default, the local servers have the APIs)
    claude = next(row for row in matrix["agents"] if row["id"] == "claude")["cells"]
    assert [claude[name]["via"] for name in ("ollama", "lmstudio", "llamacpp", "vllm")] == ["native"] * 4
    assert claude["mistral"]["via"] == "translation" and claude["openrouter"]["via"] == "native"
    assert claude["openai-compatible"]["via"] == "translation" and claude["anthropic-gateway"]["via"] == "native"


def test_every_note_of_the_matrix_is_in_both_languages_and_in_the_providers_table():
    module = llm.providers_module()
    for (provider, agent), note in llm.MATRIX_NOTE_IDS.items():
        assert module.agent_status(provider, agent)[0] == "note"
        assert all(note in llm.MATRIX_WORDS[lang]["notes"] for lang in ("en", "de"))
    for provider in module.PROVIDERS:
        for agent in llm.AGENTS:
            if module.agent_status(provider, agent)[0] == "note":
                assert (provider, agent) in llm.MATRIX_NOTE_IDS, "a provider's note without a note of the matrix"


def test_replace_without_the_flag_keeps_no_v1_of_the_same_url():
    """The app's and the web's form change an endpoint with `llm add NAME ... --replace` and know no --no-v1: the flag of
    the same address stays (else an edit of the model there would put /v1 back), a new address starts without it."""
    add("gem", "--no-v1", url=GEMINI)
    status, text = run("add", "gem", "--kind", "openai-compatible", "--url", GEMINI, "--model", "other", "--replace")
    assert status == 0, text
    assert llm.endpoint("gem")["no_v1"] is True and llm.endpoint("gem")["model"] == "other"
    status, text = run("add", "gem", "--kind", "openai-compatible", "--url", "https://gw.example.org/x", "--model", "m",
                       "--replace")
    assert status == 0 and llm.endpoint("gem")["no_v1"] is False


# --- OpenAI's own Chat Completions: max_completion_tokens (the o-series and gpt-5 refuse max_tokens) ---------------------

def test_regression_openai_gets_max_completion_tokens_where_an_agent_sends_max_tokens():
    """Agents of Chat Completions (OpenCode, Goose, Qwen Code ...) and the translation of Claude Code and Codex send
    max_tokens; api.openai.com answers 400 "'max_tokens' is not supported with this model. Use 'max_completion_tokens'"
    for its o-series and gpt-5. The relay renames it for OpenAI's host (as it does Mistral's seed), never for another
    server."""
    add("oa", url="https://api.openai.com/v1", kind="openai-compatible")
    add("other", url="https://gw.example.org")
    assert llm.proxy_entry(launch("opencode", "oa"))[0]["provider"] == "openai"
    assert "provider" not in llm.proxy_entry(launch("opencode", "other"))[0]
    entry = {"name": "oa", "kind": "openai-compatible", "provider": "openai", "params": {}, "forced": {}, "override": {},
             "presets": {}, "loop": dict(llm.LOOP_DEFAULTS),
             "sent": {api: list(keys) for api, keys in llm.SENT["openai-compatible"].items()}}
    document = {"model": "gpt-5", "max_tokens": 4096, "messages": []}
    rt.llm_request(entry, "chat", document)
    assert document["max_completion_tokens"] == 4096 and "max_tokens" not in document
    given = {"model": "gpt-5", "max_tokens": 10, "max_completion_tokens": 20, "messages": []}
    assert rt.llm_provider_fields(given, entry, "chat") == {} or given["max_completion_tokens"] == 20
    assert given["max_completion_tokens"] == 20 and "max_tokens" not in given
    plain = {"model": "m", "max_tokens": 4096, "messages": []}
    rt.llm_request(dict(entry, provider=None), "chat", plain)
    assert plain["max_tokens"] == 4096
    # a ceiling of the endpoint's own (llm set --param max_tokens=) goes under the name OpenAI takes
    capped = {"model": "gpt-5", "max_tokens": 9000, "messages": []}
    rt.llm_request(dict(entry, params={"*": {"max_tokens": 4000}}), "chat", capped)
    assert capped["max_completion_tokens"] == 4000 and "max_tokens" not in capped
    # the Responses API of the same host is no Chat Completions: untouched
    responses = {"model": "gpt-5", "max_output_tokens": 100, "input": []}
    assert rt.llm_provider_fields(responses, entry, "responses") == {} and responses["max_output_tokens"] == 100
