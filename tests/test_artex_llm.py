"""ARTEX and its LLM (--artex --llm; review round 3 of 0.2.84, "LLM + secrets"): ARTEX is told the model's context
window and answer limit (patch 0013 reads them), its model traffic carries a placeholder of its own that the proxy
honours only on inference paths and without the coding-agent loop guard, its connections get no Git login, no
--api-key and no key for a request without its placeholder, and a profile saved in its console is warned about."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("launcher_for_artex_llm", "sandbox/agent_sandbox.py")
artex = load("artex_llm", "sandbox/artex.py")
runtime = load("artex_runtime_llm", "sandbox/artex_runtime.py")
services = load("services_for_artex_llm", "sandbox/services.py")
llm = load("llm_for_artex_llm", "sandbox/llm.py")
rt = load("runtime_for_artex_llm", "sandbox/runtime.py")
artex._launcher = services._launcher = s
services._artex = artex
PATCHES = ROOT / "sandbox/artex-build/patches"
CONTAINERFILE = (ROOT / "sandbox/Containerfile.artex").read_text()
KEY = "sk-artex-r3-0123456789abcdef"


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data-home"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH", "1")
    (tmp_path / "runtime").mkdir()
    (tmp_path / "state" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "state" / "sandbox-ai" / "exposed.json").write_text("[]")
    monkeypatch.setattr(s, "load_artex_module", lambda: artex)
    monkeypatch.setattr(s, "load_services_module", lambda: services)
    monkeypatch.setattr(s, "load_llm_module", lambda: llm)
    monkeypatch.setattr(s, "on_machine", lambda a: False)
    return tmp_path


def endpoint(name="lab", url="http://192.168.1.20:1234", kind="lmstudio", contexts=None, params=None):
    """An endpoint in the store (no request to it: the window is the one remembered)."""
    store = llm.load_store()
    store["endpoints"][name] = {"kind": kind, "url": url, "api_key_secret": "K",
                                **({"contexts": contexts} if contexts else {}), **({"params": params} if params else {})}
    llm.save_store(store)


def start(llm_name="lab:qwen3", agent="claude", *options):
    a = argparse.Namespace(llm=llm_name, agent=agent, no_provider_defaults=True, offline=False, no_inspect=[],
                           agent_args=[], local_config=False, env=[], secret_env=[], allow_tcp=[], allow_host=[],
                           allow_host_port=[], allow_http=[], no_proxy=False, llm_addresses=[], llm_param=list(options),
                           vpn=None, artex_container={"name": "artex"}, dry_run=False)
    return a


# -- finding 1: ARTEX knows the model's context window and answer limit --

def test_artex_is_told_the_context_window_in_k_and_an_answer_limit(capsys):
    """Finding 1: ARTEX assumed 200K (agent/provider.go defaultWindowK) and never compacted for an 8K-32K local model.
    Its environment says the window (K tokens, ARTEX's unit: ContextWindowK x 1000 never above the real one) and the
    answer limit (a quarter of the window, as sandbox-ai tells Claude Code and OpenCode)."""
    endpoint(contexts={"qwen3": 32768})
    env = artex.llm_environment(start(), s.launcher_namespace())
    assert env["ARTEX_LLM_CONTEXT_K"] == "32" and env["ARTEX_LLM_MAX_TOKENS"] == "8192"
    assert int(env["ARTEX_LLM_CONTEXT_K"]) * 1000 <= 32768
    assert "WARNING" not in capsys.readouterr().err


def test_a_max_tokens_ceiling_lowers_the_answer_limit():
    endpoint(contexts={"qwen3": 131072})
    env = artex.llm_environment(start("lab:qwen3", "claude", "max_tokens=4096"), s.launcher_namespace())
    assert env["ARTEX_LLM_CONTEXT_K"] == "131" and env["ARTEX_LLM_MAX_TOKENS"] == "4096"


def test_num_ctx_of_the_start_is_the_window_artex_is_told():
    endpoint(contexts={"qwen3": 131072})
    env = artex.llm_environment(start("lab:qwen3", "claude", "num_ctx=16384"), s.launcher_namespace())
    assert env["ARTEX_LLM_CONTEXT_K"] == "16" and env["ARTEX_LLM_MAX_TOKENS"] == "4096"


def test_a_window_below_artex_s_floor_is_warned_about(capsys):
    """ARTEX compacts as if a window were at least 32K (provider.go minWindowK): below that its own prompts and tools
    leave too little - said at the start, errors first."""
    endpoint(contexts={"qwen3": 8192})
    env = artex.llm_environment(start(), s.launcher_namespace())
    assert env["ARTEX_LLM_CONTEXT_K"] == "8"
    err = capsys.readouterr().err
    assert "WARNING" in err and "8192" in err and "32768" in err


def test_an_unknown_window_says_nothing_and_leaves_artex_its_default():
    endpoint()
    env = artex.llm_environment(start(), s.launcher_namespace())
    assert "ARTEX_LLM_CONTEXT_K" not in env and "ARTEX_LLM_MAX_TOKENS" not in env


def test_the_runtime_admits_the_window_and_the_limit_and_nothing_else(tmp_path):
    path = tmp_path / "config.json"
    good = {"port": 8787, "proxy_port": 8788, "data": "/var/lib/artex",
            "llm": {"ARTEX_LLM_CONTEXT_K": "32", "ARTEX_LLM_MAX_TOKENS": "8192", "OPENAI_API_KEY": "p"}}
    path.write_text(json.dumps(good))
    assert runtime.load_config(path)["llm"]["ARTEX_LLM_CONTEXT_K"] == "32"
    assert runtime.environment(good, ca_dir=tmp_path / "none")["ARTEX_LLM_MAX_TOKENS"] == "8192"
    for bad in ({"ARTEX_LLM_CONTEXT_K": "32k"}, {"ARTEX_LLM_MAX_TOKENS": "-1"}, {"ARTEX_LLM_PROXY": "http://x"}):
        path.write_text(json.dumps({**good, "llm": bad}))
        with pytest.raises(ValueError):
            runtime.load_config(path)


def patch_text(name):
    return (PATCHES / name).read_text()


def added_lines(patch, path):
    found, inside = [], False
    for line in patch.splitlines():
        if line.startswith("+++ "):
            inside = line == f"+++ b/{path}"
        elif inside and line.startswith("+"):
            found.append(line[1:])
    return found


def test_patch_0013_reads_the_window_and_the_limit_from_the_environment():
    """ARTEX's FromEnv (agent/provider.go) takes ARTEX_LLM_CONTEXT_K and ARTEX_LLM_MAX_TOKENS; its Go test runs in the
    build (Containerfile.artex's -run list) and the build checks the patch is in."""
    patch = patch_text("0013-llm-context-from-env.patch")
    code = "\n".join(added_lines(patch, "agent/provider.go"))
    assert 'positiveEnv("ARTEX_LLM_CONTEXT_K")' in code and 'positiveEnv("ARTEX_LLM_MAX_TOKENS")' in code
    assert "ContextWindowK: positiveEnv" in code and "MaxTokens:      positiveEnv" in code
    assert "func TestFromEnvContextWindowAndMaxTokens" in "\n".join(
        added_lines(patch, "agent/provider_env_sandbox_test.go"))
    assert "TestFromEnvContextWindowAndMaxTokens" in CONTAINERFILE and "./agent" in CONTAINERFILE
    assert "ARTEX_LLM_CONTEXT_K" in CONTAINERFILE  # (the build's grep: the patch applied)


# -- findings 2 and 8: ARTEX's own placeholder; no loop guard of the coding agent's; no credential of the agent's --

def test_artex_sends_a_placeholder_of_its_own():
    """Finding 2: ARTEX's model traffic is told apart from the agent's by its placeholder (the agent's for Hermes at
    OpenRouter included): the proxy swaps it on ARTEX's inference calls only."""
    endpoint()
    assert artex.llm_environment(start(), s.launcher_namespace())["OPENAI_API_KEY"] == artex.ARTEX_PLACEHOLDER \
        == "sandbox-ai-artex-llm-key-placeholder"
    assert artex.ARTEX_PLACEHOLDER != llm.PLACEHOLDER and artex.ARTEX_PLACEHOLDER != llm.HERMES_OPENROUTER_PLACEHOLDER


def test_the_proxy_gets_artex_s_entry_beside_the_agent_s_and_artex_s_user():
    endpoint(contexts={"qwen3": 32768})
    a = start()
    entries = llm.proxy_entry(a, get=lambda name: KEY)
    both = artex.proxy_llm_entries(a, entries)
    assert both[:-1] == entries and len(both) == len(entries) + 1
    own = both[-1]
    assert own["artex"] is True and own["placeholder"] == artex.ARTEX_PLACEHOLDER and own["key"] == KEY
    assert own["loop"]["enabled"] is False and "title" not in own
    assert {k: v for k, v in own.items() if k not in ("artex", "placeholder", "loop", "title")} == \
        {k: v for k, v in entries[0].items() if k not in ("placeholder", "loop", "title")}
    assert artex.proxy_config(a) == {"uid": 1000}
    a.artex_container = None
    assert artex.proxy_llm_entries(a, entries) == entries and artex.proxy_config(a) is None


def test_the_launcher_s_proxy_json_carries_both(monkeypatch):
    endpoint()
    a = s.parse_args(["claude", "--artex", "--llm", "lab:qwen3"])
    a.vpn_profile, a.run_id, a.keep_home, a.services = None, "claude-1234abcd", False, []
    s.check_artex(a)
    monkeypatch.setattr(llm, "secret_values", lambda found, get=None: (KEY, []))
    config = s.proxy_config(a, {}, "l")
    assert [entry.get("artex", False) for entry in config["llm"]] == [False, True] and config["artex"] == {"uid": 1000}
    a.artex_container = None
    assert "artex" not in s.proxy_config(a, {}, "l")


def chat_history(times):
    messages = [{"role": "user", "content": "scan the target"}]
    for i in range(times):
        messages += [{"role": "assistant", "tool_calls": [{"id": f"c{i}", "type": "function", "function": {
            "name": "bash", "arguments": '{"command": "nmap -p 80 192.0.2.10"}'}}]},
                     {"role": "tool", "tool_call_id": f"c{i}", "content": "80/tcp open http"}]
    return {"model": "qwen3", "messages": messages, "tools": [{"type": "function", "function": {"name": "bash"}}]}


def test_artex_s_requests_get_no_note_of_the_coding_agent_s_loop_guard():
    """Finding 8: the loop guard (warn 3, block 6: "Stop calling tools now ... wait for the user") is for a coding
    agent a human watches; ARTEX's workers run on their own and repeat a scan on purpose. ARTEX's entry has it off:
    its request goes as it came; the agent's own entry still gets the note and the pause."""
    endpoint()
    a = start()
    agent, own = artex.proxy_llm_entries(a, llm.proxy_entry(a, get=lambda name: KEY))
    document = chat_history(6)
    before = json.dumps(document["messages"])
    done = rt.llm_request(own, "chat", document)
    assert json.dumps(document["messages"]) == before and not done.get("notes") and not done.get("stop") \
        and done["loop"] is None
    document = chat_history(6)
    done = rt.llm_request(agent, "chat", document)
    assert done.get("stop") and "[sandbox-ai loop guard]" in json.dumps(document["messages"])


# -- finding 3: a model profile saved in ARTEX's console wins over --llm in a kept session: said at the start --

import http.server  # noqa: E402
import threading  # noqa: E402

BASE = "http://192.168.1.20:1234/v1"


class Console(http.server.BaseHTTPRequestHandler):
    """ARTEX's API as far as the check asks it: the login, the saved profiles."""
    profiles = []
    logins = []

    def log_message(self, *args):
        pass

    def reply(self, status, document):
        body = json.dumps(document).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):  # noqa: N802
        sent = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        type(self).logins.append(sent.get("username"))
        if self.path == "/api/auth/login" and sent == {"username": "ARTEX", "password": "pw-0123456789"}:
            return self.reply(200, {"token": "tok-1"})
        return self.reply(401, {"error": "invalid_credentials"})

    def do_GET(self):  # noqa: N802
        if self.path == "/api/llm/profiles" and self.headers.get("Authorization") == "Bearer tok-1":
            return self.reply(200, {"profiles": type(self).profiles})
        return self.reply(401, {"error": "unauthorized"})


@pytest.fixture
def console():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Console)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Console.profiles, Console.logins = [], []
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def profile(**changes):
    return {"id": "1", "name": "default", "format": "openai", "base_url": BASE, "model": "qwen3",
            "api_key_hint": "…" + artex.ARTEX_PLACEHOLDER[-4:], "is_default": True, **changes}


def test_a_saved_profile_that_is_not_llm_s_is_warned_about(console):
    """Finding 3: ARTEX takes a profile saved in its console over --llm (server/server.go: the database first) - in a
    kept session it stays so. The start asks ARTEX's API once its console is up and says so in one line."""
    llm_env = {"ARTEX_LLM_BASE_URL": BASE, "ARTEX_LLM_MODEL": "qwen3"}
    Console.profiles = [profile(name="mine", model="gpt-4o", base_url="https://api.example/v1",
                                api_key_hint="…abcd")]
    text = artex.saved_profile_warning(console, "pw-0123456789", llm_env)
    assert text.startswith("WARNING: artex: ARTEX uses the model profile \"mine\" saved in its console")
    assert "gpt-4o" in text and "not --llm" in text and "\n" not in text and "abcd" not in text
    Console.profiles = [profile(is_default=False, model="gpt-4o"), profile(id="2", name="other", is_default=False)]
    assert artex.saved_profile_warning(console, "pw-0123456789", llm_env) is None  # none active: --llm holds


def test_llm_s_own_profile_and_a_console_that_does_not_answer_say_nothing(console):
    llm_env = {"ARTEX_LLM_BASE_URL": BASE, "ARTEX_LLM_MODEL": "qwen3"}
    Console.profiles = [profile(base_url=BASE + "/")]  # (saved again through the console: the same)
    assert artex.saved_profile_warning(console, "pw-0123456789", llm_env) is None
    assert artex.saved_profile_warning(console, "wrong-password", llm_env) is None
    assert artex.saved_profile_warning("http://127.0.0.1:9", "pw-0123456789", llm_env, tries=1) is None
    assert artex.saved_profile_warning(console, "pw-0123456789", {}) is None  # no --llm: a profile is the only model


def test_the_forward_asks_once_the_console_is_up(config, monkeypatch):
    a = s.parse_args(["claude", "--artex"])
    a.vpn_profile, a.run_id, a.keep_home, a.services = None, "claude-1234abcd", False, []
    s.check_artex(a)
    a.control_dir = config / "runs" / "claude-1234abcd"
    a.control_dir.mkdir(parents=True)
    artex.prepare_folders(a, s.launcher_namespace(), token=lambda n: "q" * n)
    (a.control_dir / s.RUNTIME.SERVICES_STARTED).write_text(json.dumps({"ok": True, "services": ["artex"]}))
    (a.control_dir / s.RUNTIME.SERVICES_READY).write_text(json.dumps({"ready": ["artex"]}))
    a.artex_port, a.llm = 0, "lab:qwen3"
    a._artex_llm = {"ARTEX_LLM_BASE_URL": BASE, "ARTEX_LLM_MODEL": "qwen3"}
    asked, said = threading.Event(), []
    monkeypatch.setattr(artex, "saved_profile_warning", lambda url, password, env, **k: asked.set() or "WARNING: x")
    threading.Thread(target=artex.forward, args=(a, "pod", lambda: not asked.is_set() or not said[1:],
                                                   s.launcher_namespace()), kwargs={"out": said.append},
                     daemon=True).start()
    assert asked.wait(5)
    for _ in range(100):
        if "WARNING: x" in said:
            break
        threading.Event().wait(0.02)
    assert said[0].startswith("artex: the console is at") and "WARNING: x" in said


# -- finding 4: upstream's Go tests that patch 0012's cookie name broke are fixed and run in the build --

def run_list(package):
    """The tests Containerfile.artex's build runs in one Go package."""
    found = re.findall(r"go test -count=1 -run '([^']+)' (\./\S+)", CONTAINERFILE)
    return [name for names, pkg in found if pkg == package for name in names.split("|")]


def test_patch_0012_fixes_upstream_s_cookie_tests_and_the_build_runs_them():
    """Upstream's tests sent the cookie artex_token; patch 0012 names it per console (artex_token_<port>)."""
    patch = patch_text("0012-auth-cookie-per-console.patch")
    assert '"artex_token_80"' in "\n".join(added_lines(patch, "server/task_files_test.go"))
    health = "\n".join(added_lines(patch, "server/health_test.go"))
    assert '"artex_token_8787"' in health and "127.0.0.1:8787/api/version" in health
    assert '"artex_token_80"' in "\n".join(added_lines(patch, "server/basic_auth_test.go"))
    assert {"TestTaskFilesAuthAndHead", "TestVersionRequiresAuthentication"} <= set(run_list("./server"))


# -- findings 5 and 6: no token in a URL; the cookie only on the console's own page's requests --

def test_patch_0014_takes_no_url_token_and_the_cookie_only_from_the_console_s_page():
    patch = patch_text("0014-auth-no-url-token-own-page.patch")
    auth = "\n".join(added_lines(patch, "server/auth.go"))
    assert "func cookieFetchAllowed" in auth and 'r.Header.Get("Sec-Fetch-Site")' in auth
    assert 'case "", "same-origin", "none":' in auth and "cookieFetchAllowed(r)" in auth
    removed = [line for line in patch.split("+++ b/server/auth.go", 1)[1].split("\ndiff --git", 1)[0].splitlines()
               if line.startswith("-")]
    assert any('Query().Get("token")' in line for line in removed) and 'Query().Get("token")' not in auth
    api = "\n".join(added_lines(patch, "web/src/lib/api.ts"))
    assert "return `${base}${path}`;" in api and "encodeURIComponent(token)" not in api
    tests = "\n".join(added_lines(patch, "server/auth_cookie_only_test.go")
                      + added_lines(patch, "server/sandbox_origin_test.go"))
    for name in ("TestExtractTokenNeverTakesAURLToken", "TestEventStreamAuthenticatesWithTheCookieAlone",
                 "TestCookieFetchSiteOnlyTheConsolesOwnPage"):
        assert f"func {name}(" in tests
    run = run_list("./server")
    assert "TestExtractToken" in run and "TestEventStreamAuthenticatesWithTheCookieAlone" in run
    assert "TestCookieFetchSite" in run
    # the build's greps: the patch applied
    assert "! grep -q 'Query().Get(\"token\")' server/auth.go" in CONTAINERFILE
    assert "grep -q 'func cookieFetchAllowed' server/auth.go" in CONTAINERFILE
    assert "! grep -q 'token=${encodeURIComponent(token)}' web/src/lib/api.ts" in CONTAINERFILE
