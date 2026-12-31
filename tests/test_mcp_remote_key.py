"""Remote MCP servers that take an API key instead of OAuth (dead-end round R30): a hosted server that wants a login
but publishes no OAuth login ended `mcp login NAME` with "a login of the MCP authorization spec is not possible there"
- and no other way to use it. Now its key is asked right there (never shown) and kept in your secrets; `mcp add NAME
--url URL --api-key [--api-key-header NAME]` adds one outright; the relay sends the key to that server alone, as the
Bearer token or in the header it names, never to its client; starts without it are refused with `mcp login` as the
fix; --host keeps it on that host. Against the fake provider in its "key" mode (tests/fake_oauth_mcp.py)."""
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

import fake_oauth_mcp as F
import test_mcp as tm
from test_mcp import isolated  # noqa: F401  (fixture)

m = tm.m
R = m.remote_module()
O = R.oauth_module()
ROOT = Path(__file__).resolve().parents[1]
KEY = "key-0123456789-secretkey"


@pytest.fixture
def secrets_here(tmp_path, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir(exist_ok=True)


def keyed(header=None):
    def fixture(tmp_path_factory, secrets_here, monkeypatch):
        fake = F.FakeProvider(tmp_path_factory.mktemp("cert"), mode="key", key_header=header)
        for key, value in fake.env({}).items():
            monkeypatch.setenv(key, value)
        for key in ("no_proxy", "NO_PROXY", "all_proxy", "ALL_PROXY"):
            monkeypatch.delenv(key, raising=False)
        yield fake
        fake.close()
    return pytest.fixture(fixture)


bearer = keyed()
x_api_key = keyed("X-API-Key")


def login_args(name="hosted", host=None, plan=False, import_=False):
    return SimpleNamespace(name=name, host=host, paste=False, scope=None, client_id=None, plan=plan, import_=import_)


def answers(*said):
    given = list(said)
    asked = []
    return asked, (lambda prompt: asked.append(prompt) or given.pop(0))


def test_a_login_at_a_server_without_oauth_asks_for_its_key_and_keeps_it(bearer):
    m.add_remote("hosted", F.MCP_URL, out=[].append)
    with pytest.raises(ValueError, match="no OAuth resource metadata") as refused:
        R.login_main(login_args(), m.definitions(), m.write_definition, out=[].append, read=lambda prompt: "")
    assert getattr(refused.value, "code", None) == O.KEY_NEEDED, "nobody gave a key: the refusal, nothing changed"
    assert m.definitions()["hosted"]["remote"]["login"] == "oauth"
    asked, read = answers(KEY, "")
    said = []
    assert R.login_main(login_args(), m.definitions(), m.write_definition, out=said.append, read=read) == 0
    assert "API key" in asked[0] and "never shown" in asked[0] and "header" in asked[1]
    assert m.definitions()["hosted"]["remote"] == {"url": F.MCP_URL, "transport": "http", "login": "key"}
    assert R.key_value("hosted") == KEY and KEY not in json.dumps(m.definitions())
    assert "takes an API key" in said[-1]
    (entry,) = [e for e in m.server_list() if e["name"] == "hosted"]
    assert entry["login"] == {"logged_in": True, "needed": True, "kind": "key"}
    assert "API key (Bearer)" in entry["command"]
    # (a key login again: only its key asked)
    asked, read = answers("key-new-one")
    assert R.login_main(login_args(), m.definitions(), m.write_definition, out=[].append, read=read) == 0
    assert len(asked) == 1 and R.key_value("hosted") == "key-new-one"
    R.logout_main(login_args(), m.definitions(), out=said.append)
    assert R.key_value("hosted") is None and "API key is deleted" in said[-1]


def test_a_start_without_the_key_has_its_login_as_the_fix(secrets_here, monkeypatch):
    m.add_remote("hosted", "https://mcp.example.org/mcp", key=True, out=[].append)
    monkeypatch.setattr(m.launcher(), "on_machine", lambda a: False)
    a = m.launcher().parse_args(["claude", "--mcp", "hosted"])
    a.mode = "medium"
    fixes = []
    problems, _found, _notes = m.start_problems(a, ["hosted"], m.definitions(), present=lambda image: False,
                                                fixes=fixes)
    assert problems == ["MCP server hosted needs its API key: sandbox-ai mcp login hosted"]
    (fix,) = fixes
    assert fix["commands"] == [["sandbox-ai", "mcp", "login", "hosted"]] and fix["terminal"]
    assert "never shown" in fix["title"]
    R.save_key("hosted", KEY)
    assert m.start_problems(a, ["hosted"], m.definitions(), present=lambda image: False)[0] == []


def relay(fake, *messages, server="hosted", extra=None):
    env = fake.env()
    env.update({"SANDBOX_AI_MCP_HTTP_KEY": server, "SANDBOX_AI_MCP_NAME": server, **(extra or {})})
    lines = "".join(json.dumps(message) + "\n" for message in messages)
    done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "mcp_http.py"), "--remote", F.MCP_URL],
                          input=lines, capture_output=True, text=True, env=env, timeout=60)
    return {answer["id"]: answer for answer in map(json.loads, done.stdout.splitlines())}, done


INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}


def call(request_id, text):
    return {"jsonrpc": "2.0", "id": request_id, "method": "tools/call",
            "params": {"name": "echo", "arguments": {"text": text}}}


def test_the_relay_sends_the_key_as_the_bearer_token_and_never_to_its_client(bearer):
    R.save_key("hosted", KEY)
    found, done = relay(bearer, INIT, call(2, "hello"), call(3, "quote my token"))
    assert found[1]["result"]["serverInfo"]["name"] == "fake-provider", done.stderr
    assert found[2]["result"]["content"][0]["text"] == "hello"
    assert found[3]["result"]["content"][0]["text"] == "Bearer [token]"
    assert KEY not in done.stdout + done.stderr
    R.save_key("hosted", "key-wrong-one")
    found, done = relay(bearer, INIT)
    assert "refused its API key" in json.dumps(found[1]) and "sandbox-ai mcp login hosted" in json.dumps(found[1])


def test_the_relay_sends_the_key_in_the_header_it_names(x_api_key):
    R.save_key("hosted", KEY)
    found, done = relay(x_api_key, INIT, call(2, "hi"), extra={"SANDBOX_AI_MCP_HTTP_HEADER": "X-API-Key"})
    assert found[2]["result"]["content"][0]["text"] == "hi", done.stderr
    found, done = relay(x_api_key, INIT)
    assert "error" in found[1], "as the Bearer token it is refused there"
    with pytest.raises(ValueError, match="field name of its own"):
        m.add_remote("other", F.MCP_URL, key=True, header="Content-Length", out=[].append)


def test_the_relay_of_a_keyed_server_gets_its_name_never_its_key(tmp_path, secrets_here, monkeypatch):
    m.add_remote("hosted", "https://mcp.example.org/mcp", key=True, header="X-API-Key", out=[].append)
    R.save_key("hosted", KEY)
    started = []
    monkeypatch.setattr(m, "start_logged", lambda cmd, directory, **options: started.append((cmd, options)) or
                        SimpleNamespace(pid=os.getpid()))
    monkeypatch.setattr(m, "wait_for_socket", lambda *args, **kwargs: None)
    monkeypatch.setattr(m.launcher(), "on_machine", lambda a: False)
    monkeypatch.setattr(m.launcher(), "mcp_gateway", lambda *args, **kwargs: None)
    a = SimpleNamespace(mcp=["hosted"], backend="podman", podman_url=None, vpn=None, mcp_limits=[], mcp_mount=[],
                        mcp_env=[], workspace=str(tmp_path), project_document=None, rules=[], mode="medium",
                        start_key=None, run_id=None)
    assert m.ensure_running_locked("hosted", a) == "started"
    (cmd, options), = started
    assert options["env"]["SANDBOX_AI_MCP_HTTP_KEY"] == "hosted"
    assert options["env"]["SANDBOX_AI_MCP_HTTP_HEADER"] == "X-API-Key"
    assert "SANDBOX_AI_MCP_HTTP_OAUTH" not in options["env"]
    assert KEY not in json.dumps([cmd, options["env"], m.definitions(), m.load_state("hosted")])


def test_add_with_api_key_end_to_end_through_sandbox_ai(tmp_path, x_api_key):
    sys.path.insert(0, str(ROOT / "tests"))
    from live_fakes import Host
    host = Host(tmp_path / "h")
    env = {**x_api_key.env({}), "SANDBOX_AI_SECRETS": "file", "SANDBOX_AI_SECRETS_PLAIN": "1"}
    added = host.run("mcp", "add", "hosted", "--url", F.MCP_URL, "--api-key", "--api-key-header", "X-API-Key",
                     env=env)
    assert added.returncode == 0, added.stderr
    assert "sandbox-ai mcp login hosted" in added.stdout and "API key (X-API-Key)" in added.stdout
    done = subprocess.run(host.command("mcp", "login", "hosted"), cwd=host.workspace, env={**host.env, **env},
                          input=KEY + "\n", capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and "API key of hosted is kept" in done.stdout, done.stdout + done.stderr
    shown = host.run("mcp", "show", "hosted", env=env)
    assert "\n  login    an API key, kept\n" in shown.stdout, shown.stdout
    for path in host.home.rglob("*"):
        if path.is_file() and "secrets" not in str(path):
            assert KEY not in path.read_text(errors="replace"), path
    refused = host.run("mcp", "add", "plain", "--url", F.MCP_URL, "--api-key", "--no-login", env=env)
    assert refused.returncode != 0 and "--api-key is the server's login" in refused.stderr


def test_a_key_typed_here_is_kept_on_another_host(secrets_here, bearer, tmp_path):
    """Remote parity: `mcp login NAME --host HOST` of a server there without OAuth: the key asked here, the server
    there made a key server (mcp add --api-key) and the key kept there (--import on standard input), none here."""
    sys.path.insert(0, str(ROOT / "tests"))
    from live_fakes import Host
    host = Host(tmp_path / "h")
    env = {**bearer.env({}), "SANDBOX_AI_SECRETS": "file", "SANDBOX_AI_SECRETS_PLAIN": "1"}
    assert host.run("mcp", "add", "hosted", "--url", F.MCP_URL, env=env).returncode == 0
    ran = []

    class Hosts:
        def run(self, name, args, input=None, timeout=60):
            ran.append(list(args))
            done = subprocess.run(host.command(*args), cwd=host.workspace, env={**host.env, **env},
                                  input=input or "", capture_output=True, text=True, timeout=timeout)
            return done.returncode, done.stdout, done.stderr
    asked, read = answers(KEY, "")
    said = []
    assert R.login_main(login_args(host="nas"), {}, None, out=said.append, read=read, hosts=Hosts()) == 0
    assert [args[:3] + args[-1:] for args in ran] == [["mcp", "login", "hosted", "--plan"],
                                                      ["mcp", "add", "hosted", "--api-key"],
                                                      ["mcp", "login", "hosted", "--import"]]
    assert "kept on nas" in said[-1] and R.key_value("hosted") is None
    (entry,) = [e for e in json.loads(host.run("mcp", "list", "--json", env=env).stdout) if e["name"] == "hosted"]
    assert entry["login"] == {"logged_in": True, "needed": True, "kind": "key"}
    # (and once it is a key server there: only the key asked here)
    ran.clear()
    asked, read = answers("key-other")
    assert R.login_main(login_args(host="nas"), {}, None, out=said.append, read=read, hosts=Hosts()) == 0
    assert [args[-1] for args in ran] == ["--plan", "--import"] and len(asked) == 1


def test_the_secret_guard_knows_the_key(secrets_here, monkeypatch):
    m.add_remote("hosted", "https://mcp.example.org/mcp", key=True, out=[].append)
    R.save_key("hosted", KEY)
    L = m.launcher()
    monkeypatch.setattr(L, "load_mcp_module", lambda: m)
    entries, notes = L.secret_guard_values(L.parse_args(["claude", "--mcp", "hosted"]))
    assert not notes, notes
    assert any(e.get("id") == "mcp:hosted:api_key" for e in entries)


def test_the_relays_secret_name_is_the_logins(secrets_here):
    H = O.http_module()
    R.save_key("my-hosted.1", KEY)
    assert H.remote_key("my-hosted.1") == KEY and R.key_secret("my-hosted.1") == "MCP_KEY_MY_HOSTED_1"
    with pytest.raises(ValueError, match="sandbox-ai mcp login other"):
        H.remote_key("other")



def test_a_server_added_without_a_login_that_wants_one_gets_it_from_mcp_login(bearer, tmp_path_factory, monkeypatch):
    """`mcp login NAME` of a server added with --no-login said "needs no login" and nothing else, while its relay told
    the agent "it wants a token": now the login is tried as for any - its API key asked here (an OAuth provider: its
    login, kept as oauth from then on) - and the relay's 401 names the login."""
    m.add_remote("hosted", F.MCP_URL, login=False, out=[].append)
    found, done = relay(bearer, INIT, extra={"SANDBOX_AI_MCP_HTTP_KEY": ""})
    assert "wants a login (HTTP 401)" in json.dumps(found[1]) and "sandbox-ai mcp login hosted" in json.dumps(found[1])
    asked, read = answers(KEY, "")
    assert R.login_main(login_args(), m.definitions(), m.write_definition, out=[].append, read=read) == 0
    assert m.definitions()["hosted"]["remote"]["login"] == "key" and R.key_value("hosted") == KEY


def test_a_server_added_without_a_login_logs_in_with_oauth_where_it_offers_it(secrets_here, tmp_path_factory,
                                                                             monkeypatch):
    from test_mcp_remote_oauth import free_port
    provider = F.FakeProvider(tmp_path_factory.mktemp("cert"), mode="dcr")
    try:
        for key, value in provider.env({}).items():
            monkeypatch.setenv(key, value)
        for key in ("no_proxy", "NO_PROXY", "all_proxy", "ALL_PROXY"):
            monkeypatch.delenv(key, raising=False)
        monkeypatch.setattr(O, "CALLBACK_PORT", free_port())
        m.add_remote("hosted", F.MCP_URL, login=False, out=[].append)
        said = []
        assert R.login_main(login_args(), m.definitions(), m.write_definition, out=said.append,
                            opener=provider.browser) == 0
        assert m.definitions()["hosted"]["remote"]["login"] == "oauth" and O.load("hosted") is not None
        assert "hosted logged in" in said[-1]
    finally:
        provider.close()
