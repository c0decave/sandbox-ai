"""API translation in the web interface (app.js in node; sandbox-ai 0.2.78): the LLM server form has the field (Add and
Edit, with its help; the choice goes to POST /llm as "translate", "auto" only where the server is replaced, so that it
takes an earlier "always" back), a server's body keeps it when the page replaces the server for another reason, and the
provider matrix says "via translation" (in German too) where the connection proxy makes an agent work. The server side
(webui.add_llm) turns it into `llm add --translate` and refuses anything else. Fakes only: no network."""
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

DRIVER = FAKE_DOM + r"""
const byId = (id) => body.all().find(n => n.id === id);
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const German = process.argv[3] === "de";
const PROVIDERS = [{ id: "mistral", label: "Mistral", url: "https://api.mistral.ai/v1", anthropic: false, api_key_secret: "MISTRAL_API_KEY",
  example_model: "m", docs: "", data: "", agents: {
    claude: { api: "messages", status: "ok", note: null, via: "translation" }, codex: { api: "responses", status: "note", note: "n", via: "translation" },
    opencode: { api: "chat", status: "ok", note: null, via: "native" }, goose: { api: "chat", status: "no", note: "no way", via: "native" } } }];
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "llm"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  if (German) vm.runInContext("setLanguage('de')", context);
  answer = (method, path) => {
    if (method === "GET" && path.endsWith("/llm")) return [{ name: "lm", kind: "lmstudio", url: "http://192.168.1.20:1234", provider: null, translate: "always" }];
    if (method === "GET" && path.endsWith("/llm/lm")) return { name: "lm", kind: "lmstudio", url: "http://192.168.1.20:1234", model: "m", translate: "always", models: ["m"] };
    if (method === "GET" && path.endsWith("/llm-providers")) return PROVIDERS;
    if (method === "GET") return [];
    return { output: "ok" };
  };
  await vm.runInContext("pages.llm(__main)", context); await settle();
  const blank = () => { for (const id of ["llm-name", "llm-url", "llm-model", "llm-key-secret", "llm-key-value", "llm-headers", "llm-ca", "llm-vpn", "llm-memory"]) byId(id).value = ""; };
  blank();
  const select = byId("llm-translate");
  result.options = select.children.map(o => [o.value, o.textContent]);
  result.help = byId("llm-translate-help").textContent;
  // a new server, "always"; the page draws its form anew after an add, so each one is filled from the fresh nodes
  const fill = (server, choice) => { blank(); byId("llm-name").value = server; byId("llm-kind").value = "openai-compatible"; byId("llm-url").value = "http://gw:4000"; byId("llm-translate").value = choice; };
  fill("gw", "always");
  calls.length = 0;
  buttonIn(main, German ? "Hinzufügen" : "Add").fire("click"); await settle();
  result.alwaysPost = posts().filter(p => p[0].endsWith("/llm")).map(p => p[1]);
  // a new server left on auto: nothing is said
  fill("gw2", "auto");
  calls.length = 0;
  buttonIn(main, German ? "Hinzufügen" : "Add").fire("click"); await settle();
  result.autoPost = posts().filter(p => p[0].endsWith("/llm")).map(p => p[1]);
  // Edit: the form opens with the server's choice; auto then is said (the server is replaced)
  const edit = main.all().find(n => n.tagName === "button" && n.textContent === (German ? "Bearbeiten…" : "Edit…"));
  edit.fire("click"); await settle();
  result.edited = byId("llm-translate").value;
  byId("llm-translate").value = "auto";
  calls.length = 0;
  buttonIn(main, German ? "Speichern" : "Save").fire("click"); await settle();
  const yes = main.all().find(n => n.tagName === "button" && n.textContent === (German ? "Ja, ersetzen" : "Yes, replace it"));
  if (yes) { yes.fire("click"); await settle(); }  // (a server is replaced after a question)
  result.editPost = posts().filter(p => p[0].endsWith("/llm")).map(p => p[1]);
  // the body of a server the page replaces for another reason keeps its choice
  result.bodyOf = vm.runInContext('llmBodyOf({ name: "a", kind: "vllm", url: "http://x", translate: "never" })', context);
  result.bodyAuto = vm.runInContext('llmBodyOf({ name: "a", kind: "vllm", url: "http://x", translate: "auto" })', context);
  // the provider matrix
  main.children = []; await vm.runInContext("pages.llm(__main)", context); await settle(); blank();
  const provider = byId("llm-provider"); provider.value = "mistral"; provider.fire("change"); await settle();
  const info = byId("llm-provider-info");
  result.matrix = Object.fromEntries(info.all().filter(n => n.tagName === "tr" && n.attributes["data-agent"]).map(n => [n.attributes["data-agent"], n.children[2].textContent]));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


def drive(tmp_path, language="en"):
    driver = tmp_path / f"translate_{language}.js"
    driver.write_text(DRIVER)
    run = subprocess.run(["node", str(driver), str(ROOT / "sandbox/web/app.js"), language], capture_output=True,
                         text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_form_has_the_field_with_its_help_and_sends_the_choice(tmp_path):
    result = drive(tmp_path)
    assert result["options"] == [["auto", "Automatic"], ["always", "Always"], ["never", "Never"]]
    assert "--llm-translate" in result["help"] and "Chat Completions" in result["help"]
    [added] = result["alwaysPost"]
    assert added["name"] == "gw" and added["translate"] == "always" and "replace" not in added
    [plain] = result["autoPost"]
    assert plain["name"] == "gw2" and "translate" not in plain, "a new server on auto: nothing is said"


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_an_edited_server_opens_with_its_choice_and_automatic_takes_it_back(tmp_path):
    result = drive(tmp_path)
    assert result["edited"] == "always"
    [saved] = result["editPost"]
    assert saved["translate"] == "auto" and saved["replace"] is True
    assert result["bodyOf"]["translate"] == "never" and "translate" not in result["bodyAuto"]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_matrix_says_via_translation_and_only_cannot_where_nothing_helps(tmp_path):
    result = drive(tmp_path)
    assert result["matrix"] == {"claude": "via translation", "codex": "note, via translation", "opencode": "ok",
                                "goose": "cannot"}
    german = drive(tmp_path, "de")
    assert german["matrix"]["claude"] == "über Übersetzung" and german["matrix"]["codex"] == "mit Hinweis, über Übersetzung"
    assert german["options"] == [["auto", "Automatisch"], ["always", "Immer"], ["never", "Nie"]]


def load_webui():
    spec = importlib.util.spec_from_file_location("webui_translate_tests", ROOT / "sandbox/webui.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["webui_translate_tests"] = module
    spec.loader.exec_module(module)
    return module


def test_the_server_turns_the_choice_into_the_option_and_refuses_anything_else():
    w = load_webui()
    sent = []

    class Handler:
        def done(self, host, args, timeout):
            sent.append(args)
            return {"output": "ok"}
    base = {"name": "gw", "kind": "vllm", "url": "http://gw:8000"}
    for choice in ("auto", "always", "never"):
        w.Api.add_llm(Handler(), {"host": "ct1"}, {**base, "translate": choice})
        assert f"--translate={choice}" in sent[-1]
    w.Api.add_llm(Handler(), {"host": "ct1"}, dict(base))
    assert not [word for word in sent[-1] if word.startswith("--translate")]
    for bad in ("sometimes", "--evil", 3, True):
        with pytest.raises(w.Refused, match="auto, always or never"):
            w.Api.add_llm(Handler(), {"host": "ct1"}, {**base, "translate": bad})
