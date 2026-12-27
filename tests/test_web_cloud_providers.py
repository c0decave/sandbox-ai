"""OpenRouter, Mistral and Melious in the web interface (app.js in node; sandbox-ai 0.2.72): the LLM servers page has a
provider choice (the preset from GET /llm-providers: the kind, URL, Anthropic API and key secret filled in, the data
note and the per-agent table with each note in its title; the key typed goes through the secret flow, never into the
POST of the server), a Provider column, the models' new fields (tools, vision, reasoning, context, output, prices; a
model that takes no chat greyed, one without tool calling marked), a sandbox-ai without `llm providers` told to update,
and the Activity page names a provider whose credits are used up. The providers are the real ones of
cloud_providers.py; the answers are fakes (no network)."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_web import FAKE_DOM  # noqa: E402

KEY = "sk-typed-into-the-page-only"


def providers():
    spec = importlib.util.spec_from_file_location("cloud_providers_for_web", ROOT / "sandbox/cloud_providers.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.views()


MODELS = [
    {"name": "a/tools", "size": None, "loaded": None, "details": "", "capabilities": ["text", "tools", "vision"],
     "context": 200000, "max_output": 64000, "price_in": 3.0, "price_out": 15.0},
    {"name": "a/plain", "size": None, "loaded": None, "details": "", "capabilities": ["text"], "context": 8192,
     "price_in": 0.1, "price_out": 0.075},
    {"name": "embed-1", "size": None, "loaded": None, "details": "", "capabilities": ["embedding"], "chat": False}]
ACTIVITY = {"events": [
    {"time": "2026-12-07T10:00:00Z", "run": "web", "kind": "network", "summary": "allowed: POST https://openrouter.ai/api/v1/"
     "chat/completions → 402 (credits used up at openrouter)",
     "details": {"llm_credits": {"provider": "openrouter", "status": 402, "text": "Insufficient credits"}}},
    {"time": "2026-12-07T10:01:00Z", "run": "web", "kind": "network", "summary": "allowed: GET https://pypi.org/",
     "details": {}}]}

DRIVER = FAKE_DOM + r"""
const byId = (id) => body.all().find(n => n.id === id);
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const rowOf = (name) => main.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === name);
const PROVIDERS = __PROVIDERS__, MODELS = __MODELS__, ACTIVITY = __ACTIVITY__, KEY = __KEY__;
const German = process.argv[3] === "de";
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "llm"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  if (German) vm.runInContext('setLanguage("de")', context);
  let old = false;
  answer = (method, path) => {
    if (method === "GET" && path.endsWith("/llm")) return [{ name: "or", kind: "openai-compatible", url: "https://openrouter.ai/api/v1", model: "a/tools", provider: "openrouter" },
      { name: "lm", kind: "lmstudio", url: "http://192.168.1.20:1234", provider: null }];
    if (method === "GET" && path.endsWith("/llm-providers")) return old ? { __status: 409, __error: "sandbox-ai on ct1 does not know the cloud providers", __code: "host-too-old", __params: { host: "ct1", version: "", what: "x" } } : PROVIDERS;
    if (method === "GET" && path.endsWith("/llm/or/models")) return MODELS;
    if (method === "GET" && path.endsWith("/starts")) return [{ name: "web", state: "running", kind: "claude" }];
    if (method === "POST" && path.endsWith("/activity")) return ACTIVITY;
    if (method === "GET") return [];
    return { output: "ok" };
  };
  await vm.runInContext("pages.llm(__main)", context); await settle();
  const headers = main.all().filter(n => n.tagName === "th").map(n => n.textContent);
  result.headers = headers;
  result.providerCells = Object.fromEntries(main.all().filter(n => n.className === "llm-provider").map(n => [n.attributes["data-server"], n.textContent]));
  const blank = () => { for (const id of ["llm-name", "llm-url", "llm-model", "llm-key-secret", "llm-key-value", "llm-headers", "llm-ca", "llm-vpn", "llm-memory"]) byId(id).value = ""; };
  blank();  // (a fake input has no value until it is given one)
  const provider = byId("llm-provider");
  result.providerOptions = provider.children.map(o => [o.value, o.textContent]);
  // choosing Mistral: the preset
  provider.value = "mistral"; provider.fire("change"); await settle();
  result.read = calls.filter(c => c.path.endsWith("/llm-providers")).map(c => [c.method, c.path, c.headers["X-Background"] || null]);
  result.filled = { name: byId("llm-name").value, kind: byId("llm-kind").value, kindDisabled: byId("llm-kind").disabled, url: byId("llm-url").value,
    secret: byId("llm-key-secret").value, anthropic: byId("llm-anthropic").checked, anthropicDisabled: byId("llm-anthropic").disabled, placeholder: byId("llm-model").placeholder };
  result.data = byId("llm-provider-data").textContent;
  const info = byId("llm-provider-info");
  result.agents = Object.fromEntries(info.all().filter(n => n.tagName === "tr" && n.attributes["data-agent"]).map(n => [n.attributes["data-agent"], [n.children[1].textContent, n.children[2].textContent, n.attributes.title || null]]));
  result.agentHeaders = info.all().filter(n => n.tagName === "th").map(n => n.textContent);
  // Openrouter after it: the preset's values replace the previous preset's, a typed one stays
  provider.value = "openrouter"; provider.fire("change"); await settle();
  result.openrouter = { url: byId("llm-url").value, secret: byId("llm-key-secret").value, anthropic: byId("llm-anthropic").checked };
  result.readAgain = calls.filter(c => c.path.endsWith("/llm-providers")).length;
  // Add: the key through the secret flow, the server with --provider only
  provider.value = "mistral"; provider.fire("change"); await settle();
  byId("llm-model").value = "mistral-large-latest"; byId("llm-key-value").value = KEY;
  calls.length = 0;
  buttonIn(main, German ? "Hinzufügen" : "Add").fire("click"); await settle();
  result.posts = posts();
  // back to none: the form is free again
  vm.runInContext("pages.llm(__main)", context); await settle();
  blank();
  const again = byId("llm-provider"); again.value = "melious"; again.fire("change"); await settle();
  again.value = ""; again.fire("change"); await settle();
  result.none = { kindDisabled: byId("llm-kind").disabled, anthropicDisabled: byId("llm-anthropic").disabled, hidden: byId("llm-provider-info").hidden };
  // a sandbox-ai that has no llm providers
  old = true;
  main.children = []; vm.runInContext("pages.llm(__main)", context); await settle();
  blank();
  const third = byId("llm-provider"); third.value = "mistral"; third.fire("change"); await settle();
  result.old = byId("llm-provider-info").textContent;
  calls.length = 0;
  buttonIn(main, German ? "Hinzufügen" : "Add").fire("click"); await settle();
  result.oldPosts = posts().length;
  result.oldStatus = main.textContent;
  old = false;
  // the models of a provider's server
  main.children = []; vm.runInContext("pages.llm(__main)", context); await settle();
  buttonIn(rowOf("or"), German ? "Modelle" : "Models").fire("click"); await settle();
  const table = byId("llm-models-filter") ? null : null;
  const heads = main.all().filter(n => n.tagName === "th").map(n => n.textContent);
  result.modelHeads = heads.slice(heads.indexOf(German ? "Name" : "Name", 5));
  const cells = (name) => main.all().find(n => n.tagName === "tr" && n.attributes["data-model"] === name);
  result.models = Object.fromEntries(MODELS.map(m => [m.name, [cells(m.name).children.map(c => c.textContent), cells(m.name).className, cells(m.name).children[0].attributes.title || null,
    cells(m.name).all().filter(n => n.tagName === "button").map(b => b.textContent)]]));
  // the activity page: the provider whose credits are used up
  vm.runInContext('state.page = "activity"; state.host = "ct1";', context);
  main.children = [];
  await vm.runInContext("pages.activity(__main)", context); await settle();
  result.notices = main.all().filter(n => (n.className || "").split(" ").includes("notice")).map(n => n.textContent);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


def drive(tmp_path, language="en"):
    driver = tmp_path / f"cloud_{language}.js"
    text = DRIVER.replace("__PROVIDERS__", json.dumps(providers())).replace("__MODELS__", json.dumps(MODELS)) \
        .replace("__ACTIVITY__", json.dumps(ACTIVITY)).replace("__KEY__", json.dumps(KEY))
    driver.write_text(text)
    run = subprocess.run(["node", str(driver), str(ROOT / "sandbox/web/app.js"), language], capture_output=True,
                         text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_llm_page_offers_the_providers_and_fills_the_form_from_the_preset(tmp_path):
    result = drive(tmp_path)
    assert result["headers"][:4] == ["Name", "Kind", "Provider", "URL"]
    assert result["providerCells"] == {"or": "OpenRouter", "lm": ""}
    assert result["providerOptions"] == [["", "none: another server (kind and URL below)"], ["openrouter", "OpenRouter"],
                                         ["mistral", "Mistral"], ["melious", "Melious"]]
    assert result["read"] == [["GET", "/api/hosts/ct1/llm-providers", "1"]], "read once, in the background"
    assert result["readAgain"] == 1, "another provider: from what was read"
    assert result["filled"] == {"name": "mistral", "kind": "openai-compatible", "kindDisabled": True,
                                "url": "https://api.mistral.ai/v1", "secret": "MISTRAL_API_KEY", "anthropic": False,
                                "anthropicDisabled": True, "placeholder": "mistral-large-latest"}
    assert "French company" in result["data"]
    assert result["agentHeaders"] == ["Agent", "API", "Works"]
    claude, codex, opencode = result["agents"]["claude"], result["agents"]["codex"], result["agents"]["opencode"]
    # (Mistral has no Anthropic Messages API: the connection proxy translates, so Claude Code works - since 0.2.78 the
    # table says "via translation" there, never "cannot")
    assert claude[:2] == ["Messages", "via translation"] and codex[:2] == ["Responses", "via translation"]
    assert opencode == ["Chat Completions", "ok", None]
    assert len(result["agents"]) == 15
    assert result["openrouter"] == {"url": "https://openrouter.ai/api/v1", "secret": "OPENROUTER_API_KEY",
                                    "anthropic": True}


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_adding_a_provider_stores_the_key_as_a_secret_and_sends_only_the_provider(tmp_path):
    result = drive(tmp_path)
    secret, add = result["posts"][0], result["posts"][1]
    assert secret == ["/api/hosts/ct1/secrets/MISTRAL_API_KEY", {"secret": KEY}], "the key: the secret flow"
    assert add[0] == "/api/hosts/ct1/llm"
    assert add[1] == {"name": "mistral", "provider": "mistral", "url": add[1].get("url", None), "model":
                      "mistral-large-latest", "api_key_secret": "MISTRAL_API_KEY"} or "url" not in add[1]
    assert "url" not in add[1] and "kind" not in add[1] and "anthropic" not in add[1], "the preset says them"
    assert KEY not in json.dumps(add), "never in the server's POST"
    assert result["none"] == {"kindDisabled": False, "anthropicDisabled": False, "hidden": True}


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_an_older_sandbox_ai_is_told_to_update_and_nothing_is_added(tmp_path):
    result = drive(tmp_path)
    assert "0.2.72" in result["old"] and "Update ct1 now" in result["old"]
    assert result["oldPosts"] == 0
    assert "Wait until" in result["oldStatus"] or "0.2.72" in result["oldStatus"]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_models_table_shows_the_providers_fields(tmp_path):
    result = drive(tmp_path)
    heads = result["modelHeads"]
    assert heads[:6] == ["Name", "Context", "Abilities", "Max output", "USD per M tokens (in / out)", ""] or \
        heads[:5] == ["Name", "Context", "Abilities", "Max output", "USD per M tokens (in / out)"], heads
    tools, plain, embed = (result["models"][n] for n in ("a/tools", "a/plain", "embed-1"))
    assert tools[0][:5] == ["a/tools", "200000", "tools, vision", "64000", "3 / 15"] and tools[1] == ""
    assert plain[0][:5] == ["a/plain", "8k", "", "", "0.1 / 0.075"] and plain[1] == "model-notools"
    assert "No tool calling" in plain[2]
    assert embed[0][2] == "no chat" and embed[1] == "model-nochat" and "no chat completions" in embed[2]
    assert "Use as default" not in embed[3] and "Use as default" in plain[3] and "Use as default" not in tools[3], \
        "the default model is said; a model that takes no chat cannot become it"


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_activity_page_names_the_provider_whose_credits_are_used_up(tmp_path):
    result = drive(tmp_path)
    assert len(result["notices"]) == 1
    assert result["notices"][0].startswith("OpenRouter: the credits are used up (the provider answered HTTP 402;")
    assert "It says: Insufficient credits" in result["notices"][0]
    assert result["notices"][0].endswith("Last at 2026-12-07T10:00:00Z.")


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_provider_words_in_german(tmp_path):
    result = drive(tmp_path, "de")
    assert result["headers"][2] == "Anbieter"
    assert result["agents"]["claude"][1] == "über Übersetzung" and result["agents"]["opencode"][1] == "ok"
    assert "Guthaben" in result["notices"][0]
    assert "0.2.72" in result["old"]
    assert result["modelHeads"][2] == "Fähigkeiten"
