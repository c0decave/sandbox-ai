"""Review C of the cloud providers in the web interface (0.2.72): what POST /llm and GET /llm-providers do with a
provider next to the other fields, and what the page makes of a host's hostile answers."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
spec = importlib.util.spec_from_file_location("test_web_for_cloud_review_c", ROOT / "tests" / "test_web.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
w = T.w
from test_web import FAKE_DOM  # noqa: E402


@pytest.fixture
def logged_in(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setattr(w, "SCRYPT", T.FAST)
    secret = T.add_user()
    runner = T.FakeRunner({("llm", "add"): (0, "ok", "")})
    svc = T.service(runner)
    _, headers, body = T.login(svc, secret)
    ok = {**T.HEADERS, "Cookie": T.cookie_of(headers), "X-CSRF-Token": body["csrf"]}

    def call(method, path, data=None):
        status, _, out = svc.handle(method, path, ok, json.dumps(data).encode() if data is not None else b"",
                                    "192.0.2.1")
        return status, json.loads(out)
    call.runner = runner
    return call


def test_a_provider_with_plain_http_and_no_url_is_a_refusal_not_a_crash(logged_in):
    """insecure_http is for a URL named here; the preset's is https. Without a URL the request was a 500."""
    status, out = logged_in("POST", "/api/hosts/ct1/llm", {"name": "or", "provider": "openrouter",
                                                             "insecure_http": True, "confirm": True})
    assert status != 500, out
    assert status in (200, 400), out


@pytest.mark.parametrize("provider", ["OpenRouter", "../x", "-x", "a b", "x" * 40, 3, ["openrouter"], "open_router"])
def test_a_provider_that_is_not_an_id_never_reaches_a_host(logged_in, provider):
    calls = len(logged_in.runner.calls)
    status, _ = logged_in("POST", "/api/hosts/ct1/llm", {"name": "or", "provider": provider})
    assert status == 400 and len(logged_in.runner.calls) == calls


def test_a_host_older_than_the_providers_is_told_to_update_before_anything_runs(logged_in, monkeypatch):
    hosts = w.module("hosts")
    monkeypatch.setattr(hosts, "older_than", lambda host, since: "0.2.71" if since >= (0, 2, 72) else None)
    calls = len(logged_in.runner.calls)
    for method, path, body in (("POST", "/api/hosts/ct1/llm", {"name": "or", "provider": "openrouter"}),
                               ("POST", "/api/hosts/ct1/llm", {"name": "or", "provider": "mistral", "url": "https://x.example/v1"}),
                               ("GET", "/api/hosts/ct1/llm-providers", None)):
        status, out = logged_in(method, path, body)
        assert status == 409 and out["code"] == "host-too-old" and "0.2.72" in out["error"], (path, out)
    assert len(logged_in.runner.calls) == calls, "nothing ran on that host"
    status, _ = logged_in("POST", "/api/hosts/ct1/llm", {"name": "gpu", "kind": "vllm", "url": "http://100.100.1.5:8000"})
    assert status == 200, "a server of another kind is as before"


def test_a_provider_asks_for_a_replace_confirmation_like_any_server(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/llm", {"name": "or", "provider": "mistral", "replace": True})
    assert status == 400 and out["confirm"] == "llm-replace"


DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "llm"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  const HOSTILE = [{ id: "mistral", label: "Mistral", url: "https://api.mistral.ai/v1", anthropic: false, api_key_secret: "MISTRAL_API_KEY",
    example_model: "m", docs: "", data: "d", agents: { claude: { api: "constructor", status: "constructor", note: "x" }, codex: { api: "toString", status: "ok", note: "" },
    opencode: { api: "chat", status: "__proto__", note: "" } } }];
  answer = (method, path) => {
    if (method === "GET" && path.endsWith("/llm")) return [{ name: "x", kind: "openai-compatible", url: "https://a.example/v1", provider: "constructor" },
      { name: "y", kind: "openai-compatible", url: "https://b.example/v1", provider: "<img src=x onerror=1>" }];
    if (method === "GET" && path.endsWith("/llm-providers")) return HOSTILE;
    if (method === "GET" && path.endsWith("/llm/x/models")) return JSON.parse('[{"name": "huge", "price_in": 1e300, "price_out": 3, "capabilities": ["text"]}, {"name": "neg", "price_in": -5, "price_out": 1}, {"name": "inf", "price_in": 1e999, "price_out": 1}]');
    if (method === "GET") return [];
    return { output: "ok" };
  };
  await vm.runInContext("pages.llm(__main)", context); await settle();
  result.providerCells = main.all().filter(n => n.className === "llm-provider").map(n => n.textContent);
  const byId = (id) => body.all().find(n => n.id === id);
  for (const id of ["llm-name", "llm-url", "llm-model", "llm-key-secret", "llm-key-value", "llm-headers", "llm-ca", "llm-vpn", "llm-memory"]) byId(id).value = "";
  const provider = byId("llm-provider");
  provider.value = "mistral"; provider.fire("change"); await settle();
  const info = byId("llm-provider-info");
  result.agents = info.all().filter(n => n.tagName === "tr" && n.attributes["data-agent"]).map(n => [n.attributes["data-agent"], n.className, n.children[1].textContent, n.children[2].textContent]);
  const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
  const rowOf = (name) => main.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === name);
  buttonIn(rowOf("x"), "Models").fire("click"); await settle();
  const cells = (name) => main.all().find(n => n.tagName === "tr" && n.attributes["data-model"] === name);
  result.prices = Object.fromEntries(["huge", "neg", "inf"].map(n => [n, cells(n).children.map(c => c.textContent)]));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_hosts_odd_words_are_text_and_never_a_property_of_the_tables(tmp_path):
    driver = tmp_path / "hostile.js"
    driver.write_text(DRIVER)
    run = subprocess.run(["node", str(driver), str(ROOT / "sandbox/web/app.js")], capture_output=True, text=True,
                         timeout=60)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result["providerCells"] == ["constructor", "<img src=x onerror=1>"], "an id that is no provider: as text"
    # (a status the table does not know is not a row; an API it does not know is Chat Completions)
    assert [a[0] for a in result["agents"]] == ["codex"] and result["agents"][0][2] == "Chat Completions", result["agents"]
    for name, cells in result["prices"].items():
        assert all("e+" not in c and "Infinity" not in c and "e300" not in c for c in cells), (name, cells)
