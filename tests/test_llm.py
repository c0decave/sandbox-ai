"""LLM endpoints (sandbox-ai llm, --llm): the store and its checks, URLs and plain-http rules, the model listing of
each server kind against fake servers (keys, https with an endpoint's own CA, no redirects), `llm check`, and the
configuration each agent gets (golden files in tests/golden/llm; UPDATE_GOLDEN=1 rewrites them)."""
import argparse
import http.server
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import stat
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_llm_test", ROOT / "sandbox/llm.py")
llm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(llm)
RT_SPEC = importlib.util.spec_from_file_location("sandbox_runtime_llm_test", ROOT / "sandbox/runtime.py")
rt = importlib.util.module_from_spec(RT_SPEC)
RT_SPEC.loader.exec_module(rt)
GOLDEN = ROOT / "tests/golden/llm"
KEY = "sk-llm-fixture-0123456789abcdef"  # shaped like a key, valid nowhere


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")


def secret(name, value):
    llm.load_secret_store_module().FileStore().set(name, value)


def run(*argv):
    lines = []
    status = llm.main(list(argv), out=lines.append)
    return status, "\n".join(lines)


# --- URLs and the plain-http rule ----------------------------------------------------------------------------

@pytest.mark.parametrize("url, expected", [
    ("https://llm.example.org", ("https", "llm.example.org", 443, "", None, False, "https://llm.example.org")),
    ("https://LLM.example.org:8443/team/v1/", ("https", "llm.example.org", 8443, "/team", None, False,
                                                "https://llm.example.org:8443/team")),
    ("http://192.168.1.20:11434", ("http", "192.168.1.20", 11434, "", "192.168.1.20", False,
                                   "http://192.168.1.20:11434")),
    ("http://[fd7a:115c:a1e0::5]:8000", ("http", "fd7a:115c:a1e0::5", 8000, "", "fd7a:115c:a1e0::5", False,
                                         "http://[fd7a:115c:a1e0::5]:8000")),
    ("https://[2001:db8::5]", ("https", "2001:db8::5", 443, "", "2001:db8::5", False, "https://[2001:db8::5]")),
    ("http://localhost:1234", ("http", "localhost", 1234, "", None, True, "http://localhost:1234")),
    ("http://[::1]:8080", ("http", "::1", 8080, "", "::1", True, "http://[::1]:8080")),
    ("http://100.101.102.103:11434/gw", ("http", "100.101.102.103", 11434, "/gw", "100.101.102.103", False,
                                         "http://100.101.102.103:11434/gw")),
])
def test_parse_url(url, expected):
    parsed = llm.parse_url(url)
    assert (parsed["scheme"], parsed["host"], parsed["port"], parsed["prefix"], parsed["address"], parsed["loopback"],
            parsed["url"]) == expected


@pytest.mark.parametrize("url, match", [
    ("ftp://x.example", "expected http"), ("https://user:pw@x.example", "expected http"),
    ("https://x.example/?q=1", "expected http"), ("https://x.example/#f", "expected http"),
    ("https://x.example:0", "port out of range"), ("https://x.example:70000", "port out of range"),
    ("https://x.example/a/../b", "may not contain"), ("https://-x.example", "invalid host name"),
    ("https://[fe80::1%eth0]", "expected http"), ("https://[fe80::1]", "not an address"),
    ("http://127.0.0.2:80", "only 127.0.0.1"), ("http://0.0.0.0:80", "not an address"),
    ("https://999.1.1.1", "invalid IPv4"), ("https://[zz::1]", "expected http"), ("https://x.example\n", "expected"),
])
def test_parse_url_refusals(url, match):
    with pytest.raises(ValueError, match=match):
        llm.parse_url(url)


@pytest.mark.parametrize("url, addresses, refused", [
    ("http://10.0.0.5:8000", None, False), ("http://172.16.4.4", None, False), ("http://192.168.0.9", None, False),
    ("http://100.64.0.1", None, False), ("http://[fd00::5]", None, False), ("http://169.254.3.3", None, False),
    ("http://localhost:11434", None, False), ("https://203.0.113.5", None, False),
    ("http://203.0.113.5:8000", None, True), ("http://[2001:db8::5]", None, True), ("http://8.8.8.8", None, True),
    ("http://gpu.lan:8000", ["192.168.1.7"], False), ("http://gpu.lan:8000", ["192.168.1.7", "203.0.113.9"], True),
    ("http://gpu.example.org", [], False),  # not resolved yet: checked again at the start
])
def test_plain_http_problem(url, addresses, refused):
    assert bool(llm.plain_http_problem(llm.parse_url(url), addresses)) == refused


# --- the store -------------------------------------------------------------------------------------------------

def test_add_list_show_remove(tmp_path):
    secret("GPU_KEY", KEY)
    status, out = run("add", "gpu", "--kind", "ollama", "--url", "http://10.0.0.5:11434/v1", "--api-key-secret",
                      "GPU_KEY", "--model", "qwen2.5-coder:7b", "--header-secret", "X-Team=TEAM", "--vpn", "office")
    assert status == 0 and "trailing /v1 was dropped" in out and "no secret TEAM yet" in out
    assert "the key crosses your local network unencrypted" in out
    path = llm.store_path()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    stored = json.loads(path.read_text())["endpoints"]["gpu"]
    assert stored == {"kind": "ollama", "url": "http://10.0.0.5:11434", "api_key_secret": "GPU_KEY",
                      "headers": {"X-Team": "TEAM"}, "vpn": "office", "model": "qwen2.5-coder:7b"}
    assert KEY not in path.read_text()
    status, out = run("list", "--json")
    view = json.loads(out)[0]
    assert view["name"] == "gpu" and view["agents"] == ["claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose",
                                                                 "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode"] and KEY not in out
    status, out = run("show", "gpu")
    flat = " ".join(out.split())  # (its fields aligned)
    assert "key secret GPU_KEY" in flat and "header X-Team secret TEAM" in flat and "VPN profile office" in flat
    assert run("add", "gpu", "--kind", "vllm", "--url", "https://x.example")[0] == 1  # exists: needs --replace
    assert run("add", "gpu", "--kind", "vllm", "--url", "https://x.example", "--replace")[0] == 0
    assert run("remove", "gpu") == (0, "gpu removed") and run("remove", "gpu")[0] == 1
    assert run("list")[1].startswith("no LLM endpoints")


def test_list_json_is_pure_json_with_a_damaged_entry(capsys):
    """An unusable stored endpoint is noted on stderr with --json: stdout stays the JSON array the app and the web
    parse (the text listing keeps the note in its own lines)."""
    assert run("add", "gpu", "--kind", "ollama", "--url", "http://127.0.0.1:11434")[0] == 0
    store = json.loads(llm.store_path().read_text())
    store["endpoints"]["bad"] = {"kind": "nope", "url": 5}
    llm.save_store(store)
    capsys.readouterr()
    status, out = run("list", "--json")
    assert status == 0 and [e["name"] for e in json.loads(out)] == ["gpu"]
    assert "bad: unusable" in capsys.readouterr().err
    status, out = run("list")
    assert status == 0 and "bad: unusable" in out and out.splitlines()[2].split()[:2] == ["gpu", "ollama"]


@pytest.mark.parametrize("argv, match", [
    (["--url", "http://203.0.113.5:8000"], "plain http to 203.0.113.5"),
    (["--url", "https://x.example", "--insecure-http"], "for plain http URLs"),
    (["--url", "https://x.example", "--header-secret", "Host=X"], "cannot set Host"),
    (["--url", "https://x.example", "--header-secret", "nope"], "HEADER=SECRET"),
    (["--url", "https://x.example", "--api-key-secret", "K", "--header-secret", "Authorization=X"],
     "drop that header secret"),
    (["--url", "http://10.0.0.5", "--ca", "/nonexistent.pem"], "No such file"),
])
def test_add_refusals(argv, match, capsys):
    assert run("add", "e", "--kind", "vllm", *argv)[0] == 1
    assert match in capsys.readouterr().err
    assert not llm.store_path().exists()


def test_insecure_http_warns_and_is_kept():
    status, out = run("add", "far", "--kind", "openai-compatible", "--url", "http://203.0.113.5:8000",
                      "--insecure-http")
    assert status == 0 and "WARNING: plain http" in out
    assert llm.endpoint("far")["insecure_http"] is True


def test_store_is_checked_on_every_use(tmp_path):
    path = llm.store_path()
    path.parent.mkdir(mode=0o700, parents=True)

    def store(record):
        path.write_text(json.dumps({"version": 1, "endpoints": {"e": record}}))
        path.chmod(0o600)
    store({"kind": "vllm", "url": "http://203.0.113.5:8000"})  # edited by hand: public plain http
    with pytest.raises(ValueError, match="plain http to 203.0.113.5"):
        llm.endpoint("e")
    store({"kind": "vllm", "url": "https://x.example", "evil": 1})
    with pytest.raises(ValueError, match="unknown fields"):
        llm.endpoint("e")
    store({"kind": "vllm", "url": "https://x.example", "ca": "../../etc/passwd"})
    with pytest.raises(ValueError, match="ca is the name of a file"):
        llm.endpoint("e")
    store({"kind": "vllm", "url": "https://x.example"})
    path.chmod(0o620)
    with pytest.raises(ValueError, match="writable by you only"):
        llm.endpoint("e")
    path.chmod(0o600)
    link = tmp_path / "elsewhere.json"
    path.rename(link)
    path.symlink_to(link)
    with pytest.raises(ValueError, match="symlink"):
        llm.endpoint("e")
    path.unlink()
    with pytest.raises(ValueError, match="no LLM endpoint e"):
        llm.endpoint("e")


def test_selection_picks_the_model():
    run("add", "a", "--kind", "ollama", "--url", "http://10.0.0.5:11434", "--model", "m:1")
    run("add", "b", "--kind", "vllm", "--url", "https://b.example")
    ns = lambda value: argparse.Namespace(llm=value)  # noqa: E731
    assert llm.selection(ns("a"))[1] == "m:1" and llm.selection(ns("a:other:7b"))[1] == "other:7b"
    with pytest.raises(ValueError, match="name a model"):
        llm.selection(ns("b"))
    llm.remember_models("b", ["only-one"])
    assert llm.selection(ns("b"))[1] == "only-one"  # the one model it lists
    with pytest.raises(ValueError, match="NAME\\[:MODEL"):
        llm.parse_choice("a:bad model")


# --- servers: fake ones, one per kind --------------------------------------------------------------------------

ROUTES = {
    "ollama": {"/api/tags": {"models": [{"name": "qwen2.5-coder:7b", "size": 4683087332,
                                         "details": {"parameter_size": "7.6B", "quantization_level": "Q4_K_M"}},
                                        {"name": "llama3.2:3b", "size": 2019393189, "details": {}}]},
               "/api/ps": {"models": [{"name": "llama3.2:3b"}]}},
    "lmstudio": {"/api/v0/models": {"data": [{"id": "qwen3-8b", "type": "llm", "state": "loaded"},
                                             {"id": "nomic-embed", "type": "embeddings", "state": "not-loaded"}]}},
    "llamacpp": {"/v1/models": {"object": "list", "data": [{"id": "Qwen3-Coder-30B-A3B-Q4_K_M.gguf",
                                                            "meta": {"n_ctx_train": 262144, "size": 18556689568}}]}},
    "vllm": {"/v1/models": {"data": [{"id": "Qwen/Qwen3-Coder-30B", "max_model_len": 65536}]}},
    "openai-compatible": {"/v1/models": {"data": [{"id": "gpt-oss-20b"}, {"id": "bad model\u001b[2J"}]}},
}
# Which APIs each fake has (POST {} gets 400 there, 404 elsewhere; LM Studio answers 200 "Unexpected endpoint").
APIS = {"ollama": {"/v1/messages", "/v1/responses", "/v1/chat/completions"},
        "lmstudio": {"/v1/messages", "/v1/responses", "/v1/chat/completions"},
        "llamacpp": {"/v1/messages", "/v1/responses", "/v1/chat/completions"},
        "vllm": {"/v1/messages", "/v1/responses", "/v1/chat/completions"},
        "openai-compatible": {"/v1/chat/completions"}}


def fake_server(kind, key=None, context=None, prefix=""):
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def answer(self, status, document):
            body = json.dumps(document).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def authorized(self):
            seen.append((self.command, self.path, self.headers.get("Authorization"), self.headers.get("X-Team")))
            if key and self.headers.get("Authorization") != f"Bearer {key}":
                self.answer(401, {"error": "unauthorized"})
                return False
            return True

        def do_GET(self):
            path = self.path[len(prefix):] if self.path.startswith(prefix) else None
            if self.authorized():
                routes = ROUTES[kind]
                self.answer(200, routes[path]) if path in routes else self.answer(404, {"error": "not found"})

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            path = self.path[len(prefix):] if self.path.startswith(prefix) else None
            if not self.authorized():
                return
            if path in APIS[kind]:
                self.answer(400, {"error": "model is required"})
            elif kind == "lmstudio":
                self.answer(200, {"error": f"Unexpected endpoint or method. (POST {self.path})"})
            else:
                self.answer(404, {"detail": "Not Found"})

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    if context:
        server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


@pytest.mark.parametrize("kind, names", [
    ("ollama", [("llama3.2:3b", True), ("qwen2.5-coder:7b", False)]),
    ("lmstudio", [("qwen3-8b", True)]),
    ("llamacpp", [("Qwen3-Coder-30B-A3B-Q4_K_M.gguf", True)]),
    ("vllm", [("Qwen/Qwen3-Coder-30B", True)]),
    ("openai-compatible", [("gpt-oss-20b", None)]),  # the name with escape codes is dropped
])
def test_models_per_kind_with_the_key(kind, names):
    secret("K", KEY)
    secret("TEAM", "blue team")
    server, seen = fake_server(kind, key=KEY)
    try:
        port = server.server_address[1]
        assert run("add", "e", "--kind", kind, "--url", f"http://localhost:{port}", "--api-key-secret", "K",
                   "--header-secret", "X-Team=TEAM")[0] == 0
        status, out = run("models", "e", "--json")
        assert status == 0
        models = json.loads(out)
        assert [(m["name"], m["loaded"]) for m in models] == names
        assert all(auth == f"Bearer {KEY}" and team == "blue team" for _, _, auth, team in seen)
        assert sorted(llm.endpoint("e")["models"]) == sorted(n for n, _ in names)  # remembered for later starts
        assert KEY not in out and KEY not in llm.store_path().read_text()
    finally:
        server.shutdown()


def test_models_refused_key_and_unreachable(capsys):
    secret("K", "wrong-key-0123456789")
    server, _ = fake_server("vllm", key=KEY)
    try:
        run("add", "e", "--kind", "vllm", "--url", f"http://localhost:{server.server_address[1]}", "--api-key-secret", "K")
        assert run("models", "e")[0] == 1
        assert "refused the key (HTTP 401)" in capsys.readouterr().err
    finally:
        server.shutdown()
    assert run("models", "e")[0] == 1  # nobody listens any more
    assert "sandbox-ai llm:" in capsys.readouterr().err
    run("add", "nokey", "--kind", "vllm", "--url", "http://10.0.0.5:8000", "--api-key-secret", "MISSING")
    assert run("models", "nokey")[0] == 1 and "no secret MISSING" in capsys.readouterr().err


def test_redirects_are_not_followed(capsys):
    """A redirect would carry the key to wherever the server points."""
    secret("K", KEY)
    other, other_seen = fake_server("vllm")

    class Redirect(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{other.server_address[1]}/v1/models")
            self.send_header("Content-Length", "0")
            self.end_headers()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Redirect)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        run("add", "e", "--kind", "vllm", "--url", f"http://localhost:{server.server_address[1]}", "--api-key-secret", "K")
        assert run("models", "e")[0] == 1
        assert "not followed" in capsys.readouterr().err and other_seen == []
    finally:
        server.shutdown()
        other.shutdown()


@pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
def test_https_with_the_endpoints_own_ca(tmp_path, capsys):
    """An internal server with its own CA: verified against that CA (copied at add), with the key; refused without."""
    run_dir = tmp_path / "server-ca"
    rt.create_ca(run_dir, tmp_path / "ca-out", bundles=())
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(str(rt.server_certificate(run_dir, "127.0.0.1")), str(run_dir / "leaf.key"))
    secret("K", KEY)
    server, seen = fake_server("vllm", key=KEY, context=context)
    try:
        url = f"https://127.0.0.1:{server.server_address[1]}"
        assert run("add", "plain", "--kind", "vllm", "--url", url, "--api-key-secret", "K")[0] == 0
        assert run("models", "plain")[0] == 1 and "CERTIFICATE_VERIFY_FAILED" in capsys.readouterr().err
        assert run("add", "own", "--kind", "vllm", "--url", url, "--api-key-secret", "K", "--ca",
                   str(run_dir / "ca.pem"))[0] == 0
        copy = llm.ca_dir() / "own.pem"
        assert stat.S_IMODE(copy.stat().st_mode) == 0o600 and copy.read_text() == (run_dir / "ca.pem").read_text()
        (run_dir / "ca.pem").unlink()  # the copy counts, not the original
        assert run("models", "own")[0] == 0 and seen[-1][2] == f"Bearer {KEY}"
        lines = []
        assert llm.check(llm.endpoint("own"), "codex", out=lines.append)
        assert any("certificate verified for 127.0.0.1 with the endpoint's own CA" in line for line in lines)
        run("remove", "own")
        assert not copy.exists()
    finally:
        server.shutdown()
    bad = tmp_path / "bad.pem"
    bad.write_text("not a certificate")
    assert run("add", "x", "--kind", "vllm", "--url", "https://x.example", "--ca", str(bad))[0] == 1
    assert "no PEM certificate" in capsys.readouterr().err


@pytest.mark.parametrize("kind, agent, ok, text", [
    ("ollama", "claude", True, "the Anthropic Messages API (Claude Code) at /v1/messages"),
    ("lmstudio", "codex", True, "the OpenAI Responses API (Codex) at /v1/responses"),
    # (no such API at the server: the relay translates - the check says so, and passes)
    ("openai-compatible", "claude", True, "the Anthropic Messages API (Claude Code) is not at /v1/messages; "
                                         "e has no Anthropic Messages API of its own: the connection proxy translates"),
    ("openai-compatible", "codex", True, "the OpenAI Responses API (Codex) is not at /v1/responses; e has no OpenAI "
                                         "Responses API of its own: the connection proxy translates"),
    ("openai-compatible", "opencode", True, "the OpenAI Chat Completions API (OpenCode)"),
    ("openai-compatible", None, True, "the Anthropic Messages API (Claude Code) is not at /v1/messages"),
])
def test_check(kind, agent, ok, text):
    server, _ = fake_server(kind)
    try:
        run("add", "e", "--kind", kind, "--url", f"http://127.0.0.1:{server.server_address[1]}")
        lines = []
        assert llm.check(llm.endpoint("e"), agent, out=lines.append) is ok
        assert any(text in line for line in lines), lines
        assert any("model(s) listed" in line for line in lines)
    finally:
        server.shutdown()


def test_check_failures():
    lines = []
    run("add", "gone", "--kind", "vllm", "--url", "http://127.0.0.1:9", "--model", "m")
    assert llm.check(llm.endpoint("gone"), out=lines.append) is False and "FAIL" in lines[-1]
    server, _ = fake_server("vllm", key=KEY)
    try:
        secret("K", "wrong-key-0123456789")
        run("add", "e", "--kind", "vllm", "--url", f"http://127.0.0.1:{server.server_address[1]}", "--api-key-secret",
            "K", "--model", "not-there")
        lines = []
        assert llm.check(llm.endpoint("e"), out=lines.append) is False
        assert any("refused the key (HTTP 401)" in line for line in lines)
        secret("K", KEY)
        lines = []
        assert llm.check(llm.endpoint("e"), out=lines.append) is False
        assert any("FAIL  model not-there is not listed" in line for line in lines)
    finally:
        server.shutdown()


def test_claude_refusal_names_the_alternatives():
    run("add", "gw", "--kind", "openai-compatible", "--url", "https://gw.example")
    assert llm.agent_problem(llm.endpoint("gw"), "claude") is None  # (the relay translates Messages to Chat Completions)
    run("add", "gw", "--kind", "openai-compatible", "--url", "https://gw.example", "--translate", "never", "--replace")
    problem = llm.agent_problem(llm.endpoint("gw"), "claude")
    assert "use OpenCode" in problem and "Ollama (0.14.0" in problem and "--anthropic" in problem
    assert "--translate never" in problem and llm.agent_problem(llm.endpoint("gw"), "claude", "auto") is None
    run("add", "lite", "--kind", "openai-compatible", "--url", "https://lite.example", "--anthropic")
    assert llm.agent_problem(llm.endpoint("lite"), "claude") is None
    for kind in ("ollama", "lmstudio", "llamacpp", "vllm"):
        run("add", kind, "--kind", kind, "--url", "https://s.example", "--replace")
        assert llm.agent_problem(llm.endpoint(kind), "claude") is None


# --- what the agents get ---------------------------------------------------------------------------------------

def golden(name, text):
    path = GOLDEN / name
    if os.environ.get("UPDATE_GOLDEN"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    assert text == path.read_text(), f"{name} differs from its golden file (UPDATE_GOLDEN=1 rewrites it)"


@pytest.fixture
def team():
    run("add", "team", "--kind", "vllm", "--url", "https://llm.example.org:8443/gw", "--api-key-secret", "TEAM_KEY",
        "--model", "qwen3-coder-30b")
    llm.remember_models("team", ["qwen3-coder-30b", "llama-3.1-8b"])
    return llm.endpoint("team")


def test_golden_opencode(team):
    golden("opencode.json", json.dumps(llm.opencode_config(team, "qwen3-coder-30b", only=True), indent=2) + "\n")


def test_golden_codex(team):
    text = llm.codex_profile(team, "qwen3-coder-30b")
    golden("codex.config.toml", text)
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.9 and 3.10
        import tomli as tomllib
    config = tomllib.loads(text)
    provider = config["model_providers"]["llm-team"]
    assert config["model_provider"] == "llm-team" and config["model"] == "qwen3-coder-30b"
    assert provider == {"name": "team (vLLM)", "base_url": "https://llm.example.org:8443/gw/v1",
                        "env_key": "SANDBOX_AI_LLM_KEY", "wire_api": "responses"}
    assert config["analytics"] == {"enabled": False} and config["features"] == {"plugins": False}


def test_golden_claude(team):
    golden("claude.env.json", json.dumps(llm.claude_environment(team, "qwen3-coder-30b"), indent=2) + "\n")


def test_golden_vibe(team):
    """Mistral Vibe's variables for --llm (its provider, its only model, the waits: JSON in the environment layer, no
    file) and what its start sets beside them: the placeholder key, never the server's own."""
    secret("TEAM_KEY", KEY)
    a = namespace("team", agent="vibe")
    setup = llm.vibe_llm(a)
    assert KEY not in json.dumps(setup) and setup["key"] == llm.placeholder_for(a, team)
    spec = importlib.util.spec_from_file_location("sandbox_ai_vibe_golden", ROOT / "sandbox/vibe.py")
    vibe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vibe)
    a.vibe_enable = []
    env = {**vibe.environment(a, None, setup), **llm.agent_environment(a, windows=False)}
    golden("vibe.env.json", json.dumps(env, indent=2) + "\n")
    [provider] = json.loads(env["VIBE_PROVIDERS"])
    assert provider["api_base"] == "https://llm.example.org:8443/gw/v1"
    assert env["SANDBOX_AI_LLM_KEY"] == llm.placeholder_for(a, team)
    assert provider["api_key_env_var"] == "SANDBOX_AI_LLM_KEY" and KEY not in json.dumps(env)


def test_golden_zcode(team):
    """ZCode's provider file for --llm (its provider, its model with the real window, the placeholder as key: the file holds
    keys as plain text, so it must never hold the server's own) is the document zcode.provider_file builds, and nothing is
    set in the environment but the telemetry switch's pin."""
    secret("TEAM_KEY", KEY)
    a = namespace("team", agent="zcode")
    setup = llm.zcode_llm(a)
    assert KEY not in json.dumps(setup) and setup["key"] == llm.placeholder_for(a, team)
    spec = importlib.util.spec_from_file_location("sandbox_ai_zcode_golden", ROOT / "sandbox/zcode.py")
    zcode = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(zcode)
    text = llm.zcode_provider_text(setup)
    assert text == zcode.provider_file(setup), "llm.py's copy and zcode.py's builder write one document"
    assert KEY not in text and llm.zcode_ours(text) and not llm.zcode_ours("{}")
    golden("zcode.provider.json", text)
    document = json.loads(text)
    [provider] = document["config"]["providerConfigRules"]["providerRules"]
    assert provider["config"]["api"] == {"type": "openai-chat-completions", "baseUrl": "https://llm.example.org:8443/gw/v1"}
    assert llm.agent_environment(a, windows=False).get("ZCODE_MODEL_TELEMETRY_ENABLED", "false") == "false"


def test_golden_omp(team):
    """oh-my-pi's models.yml for --llm (a JSON document under the generated-file mark) and the settings of its
    read-only layer that name the model: the placeholder key, never the server's own."""
    secret("TEAM_KEY", KEY)
    a = namespace("team", agent="omp")
    setup = llm.omp_llm(a)
    assert KEY not in json.dumps(setup)
    golden("omp.models.yml", llm.omp_models_text(setup))
    spec = importlib.util.spec_from_file_location("sandbox_ai_omp_golden", ROOT / "sandbox/omp.py")
    omp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(omp)
    a.omp_enable = []
    golden("omp.layer.json", json.dumps(omp.settings_layer(a, setup["roles"], setup["settings"]), indent=2) + "\n")
    provider = setup["models"]["providers"]["sandbox-ai"]
    assert provider["apiKey"] == llm.placeholder_for(a, team) and provider["api"] == "openai-completions"
    assert provider["baseUrl"] == "https://llm.example.org:8443/gw/v1"


def test_loopback_is_reached_at_127_0_0_1():
    run("add", "here", "--kind", "ollama", "--url", "http://localhost:11434")
    run("add", "v6", "--kind", "ollama", "--url", "http://[fd00::5]:11434/ollama")
    assert llm.agent_url(llm.endpoint("here")) == "http://127.0.0.1:11434/v1"
    assert llm.agent_url(llm.endpoint("here"), "anthropic") == "http://127.0.0.1:11434"
    assert llm.agent_url(llm.endpoint("v6")) == "http://[fd00::5]:11434/ollama/v1"


def namespace(value, **options):
    defaults = {"llm": value, "allow_tcp": [], "allow_host": [], "allow_host_port": [], "allow_http": [],
                "no_proxy": False, "offline": False}
    return argparse.Namespace(**{**defaults, **options})


def test_network_options_and_resolution():
    run("add", "ip", "--kind", "vllm", "--url", "http://[fd00::5]:8000", "--model", "m")
    run("add", "name", "--kind", "vllm", "--url", "https://llm.example.org:8443/gw", "--model", "m")
    run("add", "web", "--kind", "vllm", "--url", "https://llm.example.org", "--model", "m")
    run("add", "lan", "--kind", "vllm", "--url", "http://gpu.lan:8000", "--model", "m")
    run("add", "here", "--kind", "vllm", "--url", "http://localhost:8000", "--model", "m")
    a = namespace("ip")
    llm.network_options(a, True)
    assert a.allow_tcp == ["[fd00::5]:8000"] and a.allow_host == []
    a = namespace("web")
    llm.network_options(a, True)
    assert a.allow_host == ["llm.example.org"] and a.allow_tcp == []
    assert llm.resolved_network(a, {"llm.example.org": ["192.0.2.4"]}, None) == {} and a.allow_tcp == []
    a = namespace("name")
    llm.network_options(a, True)
    assert a.allow_host == [] and a.allow_http == ["llm.example.org * /gw/**"]
    pins = llm.resolved_network(a, {}, lambda names: {n: ["192.0.2.4", "2001:db8::4"] for n in names})
    assert pins == {"llm.example.org": ["192.0.2.4", "2001:db8::4"]}
    assert a.allow_tcp == ["192.0.2.4:8443", "[2001:db8::4]:8443"] and a.llm_addresses == ["192.0.2.4", "2001:db8::4"]
    a = namespace("name", no_proxy=True)
    llm.network_options(a, True)
    assert a.allow_http == []  # the prefix rule needs the proxy
    a = namespace("lan")
    with pytest.raises(ValueError, match="plain http to 203.0.113.7"):
        llm.resolved_network(a, {}, lambda names: {n: ["203.0.113.7"] for n in names})
    assert llm.resolved_network(namespace("lan"), {}, lambda names: {n: ["192.168.1.7"] for n in names})
    a = namespace("here")
    llm.network_options(a, True)
    assert a.allow_host_port == ["8000"]
    a = namespace("here")
    llm.network_options(a, False)
    assert a.allow_host_port == []  # validate() refuses it


def test_proxy_entry_and_plan_keep_secrets_apart(team):
    secret("TEAM_KEY", KEY)
    a = namespace("team", agent="codex")
    a.llm_addresses = ["192.0.2.4"]
    entry = llm.proxy_entry(a)[0]
    assert entry["key"] == KEY and entry["addresses"] == ["192.0.2.4"] and entry["prefix"] == "/gw"
    assert entry["host"] == "llm.example.org" and entry["port"] == 8443 and entry["scheme"] == "https"
    plan = llm.plan(a)
    assert KEY not in json.dumps(plan) and plan["key_secret"] == "TEAM_KEY"
    assert plan["opens"] == "llm.example.org:8443 (pinned at the start)" and plan["api"] == "openai-responses"
    assert KEY not in json.dumps(llm.agent_environment(a)) and KEY not in llm.codex_profile(team, "m")
    secret("TEAM_KEY", "two words")
    with pytest.raises(ValueError, match="does not look like an API key") as error:
        llm.proxy_entry(a)
    assert "two words" not in str(error.value)


def test_the_endpoints_vpn_becomes_the_starts_vpn(capsys):
    run("add", "office", "--kind", "vllm", "--url", "https://llm.corp.example", "--vpn", "corp", "--model", "m")
    run("add", "lan", "--kind", "vllm", "--url", "http://[fd00::5]:8000", "--model", "m")
    a = namespace("office", vpn=None)
    note = llm.apply_vpn(a)
    assert a.vpn == "corp" and a.vpn_origin == "--llm office"
    assert note == "--llm office is reached through the VPN profile corp: the sandbox starts behind it (--vpn corp)"
    a = namespace("office", vpn="corp")  # the same --vpn given as well: nothing to add, no note
    assert llm.apply_vpn(a) is None and a.vpn == "corp" and not hasattr(a, "vpn_origin")
    with pytest.raises(ValueError, match="this start has --vpn home; a sandbox has one VPN: drop --vpn home"):
        llm.apply_vpn(namespace("office", vpn="home"))
    a = namespace("lan", vpn=None)
    assert llm.apply_vpn(a) is None and a.vpn is None  # an endpoint without a VPN leaves --vpn alone
    assert llm.apply_vpn(namespace("missing", vpn=None)) is None  # validate() reports it
    # The name is resolved by the start (through the tunnel with --vpn); an address is not.
    assert llm.pinned_names(namespace("office")) == ["llm.corp.example"] and llm.pinned_names(namespace("lan")) == []
    # Profile names as sandbox-ai vpn takes them.
    capsys.readouterr()
    assert run("add", "dotted", "--kind", "vllm", "--url", "https://x.example", "--vpn", "a.b")[0] == 1
    assert "vpn names a VPN profile" in capsys.readouterr().err


def test_sandbox_ai_dispatches_llm():
    main = importlib.util.spec_from_file_location("sandbox_main_llm_test", ROOT / "sandbox/main.py")
    module = importlib.util.module_from_spec(main)
    main.loader.exec_module(module)
    assert module.PYTHON_COMMANDS["llm"] == ("llm.py",) and "\n  llm " in module.help_text()


def test_the_models_carry_what_their_server_says_they_can_do():
    """For the app's model picker (tags and filters): Ollama's families (clip: a vision model), LM Studio's vlm type,
    OpenRouter's modalities, llama.cpp's parameter count - checked, only known words kept."""
    ollama = {"/api/tags": {"models": [{"name": "llava:13b", "details": {"family": "llama", "families": ["llama", "clip"],
                                                                         "parameter_size": "13B"}},
                                       {"name": "qwen3:8b", "details": {"families": "not a list"}}]},
              "/api/ps": {"models": []}}
    found = llm.discover("ollama", lambda path: ollama[path])
    assert found[0]["families"] == ["llama", "clip"] and found[0]["parameters"] == "13B"
    assert "families" not in found[1]
    lmstudio = {"/api/v1/models": {"models": []},
                "/api/v0/models": {"data": [{"id": "qwen2.5-vl-7b", "type": "vlm", "state": "loaded"},
                                            {"id": "qwen3-8b", "type": "llm", "state": "not-loaded"}]}}
    found = {m["name"]: m for m in llm.discover("lmstudio", lambda path: lmstudio[path])}
    assert found["qwen2.5-vl-7b"]["capabilities"] == ["vision"] and "capabilities" not in found["qwen3-8b"]
    listing = {"/v1/models": {"data": [
        {"id": "openai/gpt-4o", "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
         "context_length": 128000},
        {"id": "flux/schnell", "architecture": {"modality": "text->image"}},
        {"id": "odd", "architecture": {"input_modalities": ["telepathy"], "output_modalities": "x"}}]}}
    found = {m["name"]: m for m in llm.discover("openai-compatible", lambda path: listing[path])}
    assert found["openai/gpt-4o"]["capabilities"] == ["vision", "text"] and found["openai/gpt-4o"]["context"] == 128000
    assert found["flux/schnell"]["capabilities"] == ["image"] and "capabilities" not in found["odd"]
    llamacpp = {"/v1/models": {"data": [{"id": "model.gguf", "meta": {"n_params": 7241732096, "size": 4368439584}}]}}
    assert llm.discover("llamacpp", lambda path: llamacpp[path])[0]["parameters"] == "7.2B"
    assert llm.clean_models([{"name": "m", "capabilities": ["vision", "<script>", 7]}])[0]["capabilities"] == ["vision"]


def test_the_models_carry_the_date_their_server_gives():
    """The version of a model as the server knows it: Ollama's modified_at, the OpenAI listing's created."""
    ollama = {"/api/tags": {"models": [{"name": "qwen3:8b", "modified_at": "2026-05-04T10:00:00.1+02:00",
                                        "details": {"parameter_size": "8.2B", "quantization_level": "Q4_K_M"}}]},
              "/api/ps": {"models": []}}
    assert llm.discover("ollama", lambda path: ollama[path])[0]["details"] == "8.2B Q4_K_M, 2026-05-04"
    listing = {"/v1/models": {"data": [{"id": "gpt-oss-20b", "created": 1767225600}, {"id": "x", "created": "soon"}]}}
    found = llm.discover("openai-compatible", lambda path: listing[path])
    assert [m["details"] for m in found] == ["2026-01-01", ""]
    assert llm.model_date(True) == "" and llm.model_date(-5) == ""


def test_discover_url_lists_a_server_that_is_not_registered():
    """The "test connection" of the app and the web: the models of a server by its whole URL (a path prefix and
    https included), nothing stored, no key sent."""
    asked = []

    class FakeClient:
        def __init__(self, endpoint):
            self.endpoint = endpoint

        def json(self, path):
            asked.append((self.endpoint["url"] + path, self.endpoint["api_key_secret"]))
            return {"data": [{"id": "m1"}, {"id": "m2"}]}
    found = llm.discover_url("openai-compatible", "https://gpu.example:8443/v1x",
                             client=FakeClient({"url": "https://gpu.example:8443/v1x", "api_key_secret": None}))
    assert [m["name"] for m in found] == ["m1", "m2"]
    assert asked[0] == ("https://gpu.example:8443/v1x/v1/models", None), "no key is sent"
    with pytest.raises(ValueError, match="Unknown server type"):
        llm.discover_url("nope", "http://127.0.0.1:1234")
    with pytest.raises(ValueError, match="expected http"):
        llm.discover_url("lmstudio", "127.0.0.1:1234")


def test_discover_url_takes_the_text_of_a_stored_ca(monkeypatch):
    """wizard models --ca-of NAME (review 5 M7): the CA a registered server keeps goes with the test as its text."""
    carried = []

    class FakeClient:
        def __init__(self, endpoint):
            carried.append(endpoint["ca_text"])

        def json(self, path):
            return {"data": []}
    monkeypatch.setattr(llm, "Client", lambda endpoint, get=None: FakeClient(endpoint))
    llm.discover_url("openai-compatible", "https://gpu.example", ca_text="-----BEGIN CERTIFICATE-----")
    llm.discover_url("openai-compatible", "https://gpu.example")
    assert carried == ["-----BEGIN CERTIFICATE-----", None]


def test_test_connection_sends_no_key_over_plain_http_to_a_public_address(monkeypatch):
    """Review 5 M3 (PoC llm_plain_http.py): "Test connection" (wizard models --url, the web's and the app's) sent
    the API key over plain http to a public address, which `llm add` refuses: now refused the same way, before
    anything is sent, unless --insecure-http; local addresses and names that resolve to them are fine, and
    without a key there is nothing to keep."""
    sent = []

    class FakeClient:
        def __init__(self, endpoint):
            self.endpoint = endpoint

        def json(self, path):
            sent.append((self.endpoint["url"] + path, self.endpoint.get("api_key_secret")))
            return {"models": []}
    monkeypatch.setattr(llm, "Client", lambda endpoint, get=None: FakeClient(endpoint))
    public = "http://93.184.216.34:11434"
    with pytest.raises(ValueError, match="would cross networks you do not control.*the API key would go with it"):
        llm.discover_url("ollama", public, api_key_secret="GITHUB_TOKEN")
    with pytest.raises(ValueError, match="cross networks"):
        llm.discover_url("ollama", "http://gpu.example.org:11434", api_key_secret="K",
                         resolver=lambda host, port: ["93.184.216.34"])
    assert sent == []
    llm.discover_url("ollama", public, api_key_secret="K", insecure_http=True)
    llm.discover_url("ollama", public)  # no key: nothing to keep
    llm.discover_url("ollama", "http://192.168.1.9:11434", api_key_secret="K")
    llm.discover_url("ollama", "http://gpu.lan:11434", api_key_secret="K", resolver=lambda host, port: ["10.0.0.5"])
    assert {url.split("/api/")[0] for url, _ in sent} == {"http://93.184.216.34:11434", "http://192.168.1.9:11434",
                                                           "http://gpu.lan:11434"}
    with pytest.raises(ValueError, match="for plain http"):
        llm.discover_url("ollama", "https://gpu.example.org", api_key_secret="K", insecure_http=True)


def test_review6_check_and_models_send_no_key_over_plain_http_to_a_public_address(monkeypatch):
    """Review 6, L-4 (PoC llm_check_plain_http.py): `llm check` said FAIL for a registered http endpoint whose name now
    resolves to a public address, then sent the key anyway; `llm models` (the web, the app, the wizard) never looked.
    Every keyed plain http request is checked when it is made, and goes to the address checked."""
    seen, connected = [], []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.headers.get("Host"), self.headers.get("Authorization")))
            body = b'{"models": [{"name": "m1"}]}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        secret("GPU_KEY", KEY)
        parsed = llm.parse_url(f"http://gpu-box.lan:{server.server_port}")
        endpoint = {"name": "gpu", "kind": "ollama", "url": parsed["url"], "parsed": parsed, "api_key_secret": "GPU_KEY",
                    "headers": {}, "ca": None, "vpn": None, "model": None, "anthropic": False, "insecure_http": False,
                    "models": [], "checked": None}
        monkeypatch.setattr(llm, "remember_models", lambda *a: None)
        monkeypatch.setattr(llm, "resolve", lambda host, port: ["93.184.216.34"])  # another network's DNS answers
        with pytest.raises(ValueError, match="cross networks you do not control.*nothing was sent"):
            llm.endpoint_models(endpoint)
        lines = []
        assert llm.check(endpoint, out=lines.append, connect=lambda *a, **k: pytest.fail("connected")) is False
        assert any("FAIL" in line and "the key is not sent" in line for line in lines)
        assert seen == []
        # A local address: the key goes, to the address that was checked (the name is not resolved again).
        real = socket.create_connection

        def to_test_server(address, *args, **kwargs):
            connected.append(address)
            return real(("127.0.0.1", address[1]), *args, **kwargs)
        monkeypatch.setattr(llm, "resolve", lambda host, port: ["10.0.0.5"])
        monkeypatch.setattr(socket, "create_connection", to_test_server)
        assert [m["name"] for m in llm.endpoint_models(endpoint)] == ["m1"]
        assert connected and set(connected) == {("10.0.0.5", server.server_port)}
        assert seen and set(seen) == {(f"gpu-box.lan:{server.server_port}", f"Bearer {KEY}")}
        # Added with --insecure-http: the user accepted it.
        monkeypatch.setattr(llm, "resolve", lambda host, port: ["93.184.216.34"])
        client = llm.Client({**endpoint, "insecure_http": True})
        assert client.checked_opener() is client.opener
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
def test_replace_keeps_the_ca_unless_no_ca_is_given(tmp_path):
    """A front end can only send the CA's file once: --replace without --ca keeps the stored copy, --no-ca drops it."""
    run_dir = tmp_path / "server-ca"
    rt.create_ca(run_dir, tmp_path / "ca-out", bundles=())
    assert run("add", "gpu", "--kind", "openai-compatible", "--url", "https://gpu.example",
               "--ca", str(run_dir / "ca.pem"))[0] == 0
    kept = llm.ca_dir() / "gpu.pem"
    assert kept.is_file()
    assert run("add", "gpu", "--kind", "openai-compatible", "--url", "https://gpu.example", "--model", "m1",
               "--replace")[0] == 0
    assert llm.load_store()["endpoints"]["gpu"].get("ca") == "gpu.pem" and kept.is_file(), "the CA stays"
    assert run("add", "gpu", "--kind", "openai-compatible", "--url", "http://127.0.0.1:1234", "--replace",
               "--no-ca")[0] == 0
    assert not llm.load_store()["endpoints"]["gpu"].get("ca") and not kept.exists()


def test_the_name_refusal_names_the_character_that_is_wrong():
    """What a front end shows when a name is refused: the offending character and a name that would work."""
    assert "'.'" in llm.name_refusal("lm.studio") and "'lm-studio'" in llm.name_refusal("lm.studio")
    assert "starts with a letter or a digit" in llm.name_refusal("-gpu")
    assert "at most 32 characters" in llm.name_refusal("g" * 33)
    assert llm.name_refusal("192-168-1-20") and llm.name_refusal("")
    assert "'gpu-1'" not in llm.name_refusal("gpu 1") or "' '" in llm.name_refusal("gpu 1")
    lines = []
    assert llm.main(["add", "lm.studio", "--kind", "lmstudio", "--url", "http://127.0.0.1:1234"],
                    out=lines.append) == 1  # the CLI uses the same words


# --- several models: OpenCode offers exactly these -------------------------------------------------------------

def test_several_models_and_the_opencode_allow_list(team):
    assert llm.parse_models("team:qwen3-coder-30b,llama3:8b,qwen3-coder-30b") == ("team", ["qwen3-coder-30b",
                                                                                         "llama3:8b"])
    assert llm.parse_choice("team:qwen2.5-coder:7b,b") == ("team", "qwen2.5-coder:7b") and llm.parse_models("team") == \
        ("team", [])
    for bad in ("team:a,,b", "team:a,bad model", "team:" + ",".join(["m"] * 51)):
        with pytest.raises(ValueError, match="NAME\\[:MODEL\\[,MODEL...\\]\\]"):
            llm.parse_models(bad)
    a = argparse.Namespace(llm="team:llama-3.1-8b,qwen3-coder-30b", agent="opencode", no_provider_defaults=True)
    assert llm.selection(a)[1] == "llama-3.1-8b" and llm.selected_models(a) == ["llama-3.1-8b", "qwen3-coder-30b"]
    llm.remember_models("team", ["qwen3-coder-30b", "llama-3.1-8b", "mistral-7b"])
    config = llm.opencode_config(llm.endpoint("team"), "llama-3.1-8b", only=True, allowed=llm.selected_models(a))
    assert list(config["provider"]["llm-team"]["models"]) == ["llama-3.1-8b", "qwen3-coder-30b"]  # not mistral-7b
    assert config["model"] == "llm-team/llama-3.1-8b" and config["enabled_providers"] == ["llm-team"]
    # Without a list, the endpoint's models as before (the golden file).
    assert "mistral-7b" in llm.opencode_config(llm.endpoint("team"), "llama-3.1-8b")["provider"]["llm-team"]["models"]
    written = {}
    llm.prepare_home(a, Path("/h"), lambda data, home, relative: written.update(
        {relative: json.loads(data) if relative.endswith(".json") else data.decode()}), None, None)
    assert list(written[llm.OPENCODE_CONFIG]["provider"]["llm-team"]["models"]) == ["llama-3.1-8b", "qwen3-coder-30b"]
    # The loop guard's OpenCode layers (on by default for --llm): steps, compaction, the instruction file.
    config = written[llm.OPENCODE_CONFIG]
    assert config["agent"]["build"]["steps"] == 150 and config["agent"]["plan"]["steps"] == 67
    assert config["compaction"]["auto"] is True and config["tool_output"] == {"max_lines": 1000, "max_bytes": 50000}
    assert config["instructions"] == ["/root/" + llm.LOOP_INSTRUCTIONS]
    assert "[sandbox-ai loop guard]" in written[llm.LOOP_INSTRUCTIONS]


# --- the context window: what each server reports --------------------------------------------------------------

CONTEXT_ROUTES = {
    "vllm": {"/v1/models": {"data": [{"id": "other", "max_model_len": 4096},
                                     {"id": "qwen", "max_model_len": 65536}]}},
    # A slot's context in /props (the trained one, n_ctx_train, is not what it serves).
    "llamacpp": {"/v1/models": {"data": [{"id": "qwen", "meta": {"n_ctx_train": 262144}}]},
                 "/props": {"default_generation_settings": {"n_ctx": 32768}, "total_slots": 1}},
    # A loaded instance's context before the model's maximum.
    "lmstudio": {"/api/v1/models": {"models": [{"key": "qwen", "type": "llm", "max_context_length": 131072,
                                                "loaded_instances": [{"id": "qwen", "config": {"context_length": 16384}}]}]}},
    # Not loaded: num_ctx of /api/show's parameters before the model's own context_length.
    "ollama": {"/api/ps": {"models": []},
               "POST /api/show": {"parameters": "temperature 0.2\nnum_ctx 24576\n",
                                  "model_info": {"qwen2.context_length": 32768}}},
}


def context_server(routes):
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def answer(self, key):
            seen.append(key)
            body = json.dumps(routes[key]).encode() if key in routes else b'{"error": "not found"}'
            self.send_response(200 if key in routes else 404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.answer(self.path)

        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0))))
            self.answer(f"POST {self.path}")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


@pytest.mark.parametrize("kind, context", [("vllm", 65536), ("llamacpp", 32768), ("lmstudio", 16384),
                                           ("ollama", 24576)])
def test_the_context_window_the_server_reports_reaches_codex_and_opencode(kind, context, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH", raising=False)
    server, seen = context_server(CONTEXT_ROUTES[kind])
    try:
        run("add", "e", "--kind", kind, "--url", f"http://localhost:{server.server_address[1]}", "--model", "qwen")
        found = llm.endpoint("e")
        assert llm.context_window(found, "qwen") == context
        if kind == "ollama":
            assert {"model": "qwen"} in seen  # /api/show is asked for the model in use
        for agent in ("codex", "opencode"):
            written = {}
            a = argparse.Namespace(llm="e", agent=agent, no_provider_defaults=True)
            llm.prepare_home(a, Path("/h"), lambda data, home, relative: written.update({relative: data.decode()}),
                             None, None)
            if agent == "codex":
                assert f"\nmodel_context_window = {context}\n" in written[f".codex/{llm.CODEX_PROFILE}.config.toml"]
            else:
                model = json.loads(written[llm.OPENCODE_CONFIG])["provider"]["llm-e"]["models"]["qwen"]
                assert model["limit"] == {"context": context, "output": min(context // 4, llm.OUTPUT_LIMIT)}
    finally:
        server.shutdown()


def test_the_context_window_is_remembered_checked_and_never_fatal(monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH", raising=False)
    server, seen = context_server(CONTEXT_ROUTES["vllm"])
    try:
        run("add", "v", "--kind", "vllm", "--url", f"http://localhost:{server.server_address[1]}")
        assert run("models", "v")[0] == 0
        assert llm.endpoint("v")["contexts"] == {"other": 4096, "qwen": 65536}  # from the listing, for later starts
        seen.clear()
        assert llm.context_window(llm.endpoint("v"), "qwen") == 65536 and seen == []  # nothing asked again
    finally:
        server.shutdown()
    # Gone, or answering nonsense: no window, nothing raised; the agents' own guess stays.
    assert llm.context_window(llm.endpoint("v"), "unlisted") is None
    for bad in (0, -5, True, "65536", 1 << 30, 3.5):
        assert llm.context_value(bad) is None
        assert llm.model_context("vllm", lambda path: {"data": [{"id": "m", "max_model_len": bad}]}, "m") is None
    assert "model_context_window" not in llm.codex_profile(llm.endpoint("v"), "qwen", None)
    store = json.loads(llm.store_path().read_text())
    store["endpoints"]["v"]["contexts"] = {"qwen": "big"}  # edited by hand: refused as any other field
    llm.save_store(store)
    with pytest.raises(ValueError, match="contexts maps model names"):
        llm.endpoint("v")
    # Behind its VPN the host does not reach the server: nothing is asked.
    assert llm.context_window({"kind": "vllm", "vpn": "office", "contexts": {}}, "qwen") is None


# --- finding servers: fake ones on this host's loopback, at ports of the test's own -----------------------------

def free_port():
    import socket
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_detect_finds_the_fake_servers_and_asks_only_for_model_lists():
    ollama, ollama_seen = fake_server("ollama")
    vllm, vllm_seen = fake_server("vllm")
    try:
        ports = (("ollama", ollama.server_address[1]), ("vllm", vllm.server_address[1]), ("lmstudio", free_port()))
        found = llm.detect(["127.0.0.1"], ports=ports)
        assert [(e["kind"], e["port"]) for e in found] == [("ollama", ports[0][1]), ("vllm", ports[1][1])]
        assert found[0]["url"] == f"http://127.0.0.1:{ports[0][1]}"
        assert [(m["name"], m["loaded"]) for m in found[0]["models"]] == [("qwen2.5-coder:7b", False),
                                                                           ("llama3.2:3b", True)]
        # Read-only: GETs of the model listings, nothing else.
        assert {(method, path) for method, path, *_ in ollama_seen + vllm_seen} <= {
            ("GET", "/api/tags"), ("GET", "/api/ps"), ("GET", "/v1/models")}
        # A server on a port of its own is told by what it answers.
        assert llm.identify("127.0.0.1", ports[0][1])[0] == "ollama"
        with pytest.raises(ValueError, match="no LLM server answers"):
            llm.identify("127.0.0.1", ports[2][1])
    finally:
        ollama.shutdown()
        vllm.shutdown()
    with pytest.raises(ValueError, match="IP addresses only"):
        llm.detect(["llm.example.org"], ports=ports)
    assert llm.detect_addresses() == ["127.0.0.1"]  # never this host's LAN address unless named
    assert llm.detect_addresses(["10.0.0.5", "127.0.0.1"]) == ["127.0.0.1", "10.0.0.5"]
    assert llm.suggested_name("ollama", "127.0.0.1") == "ollama"
    assert llm.suggested_name("vllm", "192.168.1.20", {"vllm-20"}) == "vllm-20-2"


def test_llm_detect_command_and_register(monkeypatch):
    server, _ = fake_server("ollama")
    try:
        monkeypatch.setattr(llm, "DETECT_PORTS", (("ollama", server.server_address[1]),))
        status, text = run("detect")
        lines = text.splitlines()
        assert status == 0 and lines[0].split() == ["SERVER", "URL", "MODELS", "LOADED"]
        assert lines[1].split() == ["ollama", f"http://127.0.0.1:{server.server_address[1]}", "2", "1"]
        status, text = run("detect", "--json")
        assert json.loads(text)[0]["kind"] == "ollama"
        found = llm.register("local", "ollama", f"http://127.0.0.1:{server.server_address[1]}", out=lambda l: None,
                             models=json.loads(text)[0]["models"])
        assert found["models"] == ["qwen2.5-coder:7b", "llama3.2:3b"] and llm.endpoint("local")["kind"] == "ollama"
    finally:
        server.shutdown()
    monkeypatch.setattr(llm, "DETECT_PORTS", (("ollama", free_port()),))
    assert "no LLM server found (looked at 127.0.0.1" in run("detect")[1]
    assert run("detect", "--address", "not-an-ip")[0] == 1


@pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
def test_a_refused_replace_leaves_the_stored_ca_alone(tmp_path):
    """Review round 2: llm add --replace changed the endpoint's CA copy (removed it with --no-ca, overwrote it with
    --ca) before a refused --param stopped it, so the record that stayed pointed at a CA that was gone or another
    one. Nothing is changed now until every value is checked."""
    run_dir, other = tmp_path / "server-ca", tmp_path / "other-ca"
    rt.create_ca(run_dir, tmp_path / "ca-out", bundles=())
    rt.create_ca(other, tmp_path / "ca-out2", bundles=())
    assert run("add", "gpu", "--kind", "openai-compatible", "--url", "https://gpu.example",
               "--ca", str(run_dir / "ca.pem"))[0] == 0
    kept = llm.ca_dir() / "gpu.pem"
    before = kept.read_bytes()
    assert run("add", "gpu", "--kind", "openai-compatible", "--url", "https://gpu.example", "--replace",
               "--no-ca", "--param", "temperature=99")[0] != 0
    assert kept.read_bytes() == before, "the CA of the endpoint that stays is still there"
    assert run("add", "gpu", "--kind", "openai-compatible", "--url", "https://gpu.example", "--replace",
               "--ca", str(other / "ca.pem"), "--param", "temperature=99")[0] != 0
    assert kept.read_bytes() == before, "and still the one it was added with"
    assert llm.load_store()["endpoints"]["gpu"]["ca"] == "gpu.pem"


@pytest.mark.parametrize("value", ["inf", "1e400", "nan", "-inf", "100000"])
def test_class_review_r2c9_watch_takes_only_a_finite_pause_of_up_to_a_day(tmp_path, value):
    """Class review R2C-9: `llm status --watch inf` (or 1e400) ended in OverflowError (time.sleep(inf)); nan passed
    the "at least" check. Refused by its parser, as any other wrong value: exit 2 with the usage."""
    import subprocess
    import sys
    env = {key: val for key, val in os.environ.items() if not key.startswith(("SANDBOX_AI_", "XDG_"))}
    for name, folder in (("HOME", "h"), ("XDG_CONFIG_HOME", "c"), ("XDG_STATE_HOME", "s"), ("XDG_DATA_HOME", "d"),
                         ("XDG_CACHE_HOME", "k"), ("XDG_RUNTIME_DIR", "r")):
        (tmp_path / folder).mkdir(mode=0o700, exist_ok=True)
        env[name] = str(tmp_path / folder)
    done = subprocess.run([sys.executable, str(ROOT / "sandbox/main.py"), "llm", "status", "--watch", value],
                          capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=60)
    assert done.returncode == 2 and "Traceback" not in done.stderr, done.stderr[-1500:]
    assert "usage" in done.stderr.lower() and "--watch" in done.stderr
