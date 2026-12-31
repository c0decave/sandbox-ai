"""Remote MCP servers in sandbox-ai: `mcp add NAME --url URL` and the preset `mcp add elevenlabs`, `mcp login` (the
human's browser; --paste; --host: the login here, the tokens there), `mcp logout`, `mcp list`/`show` with the login's
state, and the start: the relay runs `mcp_http.py --remote URL` on this host with the server's NAME for its login -
never a token in a command line, an environment, a definition or anything of the agent's sandbox; a start without a
login is refused with the login offered as its fix. End to end through ./sandbox-ai against the fake provider."""
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import time
from types import SimpleNamespace
import urllib.request

import pytest

import fake_oauth_mcp as F
import test_mcp as tm
from test_mcp import isolated  # noqa: F401  (fixture)

m = tm.m
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def secrets_here(tmp_path, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir(exist_ok=True)


@pytest.fixture
def fake(tmp_path_factory):
    provider = F.FakeProvider(tmp_path_factory.mktemp("cert"), mode="dcr")
    yield provider
    provider.close()


def test_the_preset_elevenlabs_is_its_hosted_server_with_an_oauth_login(secrets_here):
    definition = m.add_remote("elevenlabs", out=[].append)
    assert definition["remote"] == {"url": "https://api.elevenlabs.io/v1/mcp", "transport": "http", "login": "oauth",
                                    "preset": "elevenlabs", "scope": "text_to_speech voice_generation user_read"}
    # (its speech tools' few scopes, not the 17 its metadata lists - ElevenLabs refuses its workspace scopes to a
    # client; --scope names more, and is kept)
    R = m.remote_module()
    assert R.login_options(definition) == {"scope": "text_to_speech voice_generation user_read"}
    wider = SimpleNamespace(client_id=None, scope="text_to_speech  voice_generation user_read convai_read")
    assert R.login_options(definition, wider)["scope"] == "text_to_speech voice_generation user_read convai_read"
    assert definition["endpoint"] == "https://api.elevenlabs.io/v1/mcp" and definition["network"] == "none"
    assert "image" not in definition and m.definitions()["elevenlabs"] == definition
    (entry,) = [e for e in m.server_list() if e["name"] == "elevenlabs"]
    assert entry["kind"] == "remote" and entry["endpoint"] is True and entry["catalog"] == "remote, preset elevenlabs"
    assert entry["login"] == {"logged_in": False, "needed": True}
    assert entry["network"].startswith("none of its own (the relay reaches exactly api.elevenlabs.io:443")


def test_a_remote_definition_takes_nothing_of_a_container(secrets_here):
    m.add_remote("hosted", "https://mcp.example.org/mcp", out=[].append)
    for changes in ({"network": "full"}, {"allow_hosts": ["a.example.org:443"]}, {"allow_tcp": ["10.0.0.1:22"]}):
        with pytest.raises(ValueError, match="reached at its endpoint|runs no container|no network of its own"):
            m.set_definition("hosted", changes)
    for bad in ({"image": "x"}, {"mounts": []}, {"network": "full"}, {"endpoint": "https://other.example.org/"}):
        with pytest.raises(ValueError):
            m.validated({"hosted": {**m.definitions()["hosted"], **bad}}, "test")
    for url in ("http://mcp.example.org/mcp", "https://127.0.0.1/mcp", "https://nas.local/mcp"):
        with pytest.raises(ValueError):
            m.add_remote("other", url, out=[].append)
    with pytest.raises(ValueError, match="no preset"):
        m.add_remote("unknown-preset", out=[].append)


def start_args(tmp_path, names):
    return SimpleNamespace(mcp=names, backend="podman", podman_url=None, vpn=None, mcp_limits=[], mcp_mount=[],
                           mcp_env=[], workspace=str(tmp_path), project_document=None, rules=[], mode="medium",
                           start_key=None, run_id=None)


def test_a_start_without_a_login_is_refused_with_the_login_as_its_fix(tmp_path, secrets_here, monkeypatch):
    m.add_remote("hosted", "https://mcp.example.org/mcp", out=[].append)
    monkeypatch.setattr(m.launcher(), "on_machine", lambda a: False)
    a = m.launcher().parse_args(["claude", "--mcp", "hosted"])
    a.mode = "medium"
    fixes = []
    problems, _found, _notes = m.start_problems(a, ["hosted"], m.definitions(), present=lambda image: False,
                                                fixes=fixes)
    assert problems == ["MCP server hosted needs your login at its provider: sandbox-ai mcp login hosted"]
    (fix,) = fixes
    assert fix["kind"] == "login" and fix["commands"] == [["sandbox-ai", "mcp", "login", "hosted"]] and fix["terminal"]
    record = {"v": 1, "server": "hosted", "url": "https://mcp.example.org/mcp", "resource": "https://mcp.example.org/mcp",
              "issuer": F.ISSUER, "token_endpoint": F.ISSUER + "/token", "client_id": "c", "auth": "none",
              "access_token": "at-secret-value", "refresh_token": "rt-secret-value", "expires_at": None}
    m.remote_module().oauth_module().save("hosted", record)
    problems, _found, _notes = m.start_problems(a, ["hosted"], m.definitions(), present=lambda image: False)
    assert problems == [], "logged in: nothing missing, no image needed"


def test_the_relay_runs_mcp_http_remote_with_the_servers_name_never_a_token(tmp_path, secrets_here, monkeypatch):
    m.add_remote("hosted", "https://mcp.example.org/mcp", out=[].append)
    record = {"v": 1, "server": "hosted", "url": "https://mcp.example.org/mcp", "resource": "https://mcp.example.org/mcp",
              "issuer": F.ISSUER, "token_endpoint": F.ISSUER + "/token", "client_id": "c", "auth": "none",
              "access_token": "at-secret-value", "refresh_token": "rt-secret-value", "expires_at": None}
    m.remote_module().oauth_module().save("hosted", record)
    started = []
    monkeypatch.setattr(m, "start_logged", lambda cmd, directory, **options: started.append((cmd, options)) or
                        SimpleNamespace(pid=os.getpid()))
    monkeypatch.setattr(m, "wait_for_socket", lambda *args, **kwargs: None)
    monkeypatch.setattr(m.launcher(), "on_machine", lambda a: False)
    monkeypatch.setattr(m.launcher(), "mcp_gateway", lambda *args, **kwargs: None)
    assert m.ensure_running_locked("hosted", start_args(tmp_path, ["hosted"])) == "started"
    (cmd, options), = started
    relay = cmd.index("--internal-mcp-serve")
    assert cmd[cmd.index("--", relay) + 1:] == [sys.executable, "-I", str(ROOT / "sandbox" / "mcp_http.py"),
                                                "--remote", "https://mcp.example.org/mcp"]
    assert options["env"]["SANDBOX_AI_MCP_HTTP_OAUTH"] == "hosted" and "SANDBOX_AI_MCP_HTTP_TOKEN" not in options["env"]
    assert m.load_state("hosted")["backend"] == "host"
    everything = json.dumps([cmd, options["env"], m.definitions(), m.load_state("hosted")])
    assert "secret-value" not in everything
    config = Path(os.environ["XDG_CONFIG_HOME"]) / "sandbox-ai"
    assert not any("secret-value" in path.read_text(errors="replace")
                   for path in config.rglob("*") if path.is_file())


def test_login_on_another_host_runs_here_and_keeps_the_tokens_there(secrets_here, fake, monkeypatch):
    for key, value in fake.env({}).items():
        monkeypatch.setenv(key, value)
    calls = []

    class Hosts:
        @staticmethod
        def run(name, args, input=None, timeout=120):
            calls.append((name, args, input))
            if "--plan" in args:
                return 0, json.dumps({"url": F.MCP_URL, "options": {}}), ""
            return 0, "kept", ""
    a = SimpleNamespace(name="hosted", host="box", paste=False, scope=None, client_id=None, plan=False, import_=False)
    said = []
    assert m.remote_module().login_main(a, {}, m.write_definition, out=said.append, opener=fake.browser,
                                        hosts=Hosts) == 0
    (_, plan, _), (_, keep, sent) = calls
    assert plan == ["mcp", "login", "hosted", "--plan"] and keep == ["mcp", "login", "hosted", "--import"]
    record = json.loads(sent)
    assert record["server"] == "hosted" and record["access_token"].startswith("at-")
    assert m.remote_module().oauth_module().load("hosted") is None, "nothing of it kept here"
    assert any("logged in on box" in line for line in said)


def browse(fake, process, deadline=60):
    """The human: reads the login's address from what `mcp login` prints, logs in, comes back to its catcher."""
    end = time.monotonic() + deadline
    buffered = ""
    descriptor = process.stdout.fileno()
    while time.monotonic() < end:
        ready, _, _ = select.select([descriptor], [], [], 1)
        if ready:
            chunk = os.read(descriptor, 65536).decode()
            buffered += chunk
            found = re.search(re.escape(F.ISSUER) + r"/authorize\S+", buffered)
            if found:
                back = fake.approve(found.group(0))
                with urllib.request.urlopen(back, timeout=10) as page:
                    assert b"login is done" in page.read()
                return buffered
            if not chunk:
                break
        if process.poll() is not None:
            break
    raise AssertionError(f"no login address: {buffered} {process.stderr.read() if process.poll() is not None else ''}")


def test_add_login_list_and_logout_end_to_end_through_sandbox_ai(tmp_path, fake):
    sys.path.insert(0, str(ROOT / "tests"))
    from live_fakes import Host
    host = Host(tmp_path / "h")
    env = {**fake.env({}), "SANDBOX_AI_SECRETS": "file", "SANDBOX_AI_SECRETS_PLAIN": "1"}
    added = host.run("mcp", "add", "provider", "--url", F.MCP_URL, env=env)
    assert added.returncode == 0, added.stderr
    assert "sandbox-ai mcp login provider" in added.stdout
    listed = host.run("mcp", "list", env=env)
    assert re.search(r"provider\s+stopped \(needs login\)", listed.stdout), listed.stdout
    login = host.popen("mcp", "login", "provider", env={**env, "DISPLAY": ""})
    try:
        said = browse(fake, login)
        login.wait(60)
        out, err = said + os.read(login.stdout.fileno(), 65536).decode(), login.stderr.read()
    finally:
        login.kill()
    assert login.returncode == 0, said + out + err
    assert "provider logged in" in out and "renewed by itself" in out
    (form,) = [form for form in fake.token_forms if form["grant_type"] == "authorization_code"]
    assert form["code_verifier"] and form["resource"] == F.MCP_URL
    shown = host.run("mcp", "show", "provider", env=env)
    assert "login: at https://auth.fake-provider.net" in shown.stdout, shown.stdout
    (entry,) = [e for e in json.loads(host.run("mcp", "list", "--json", env=env).stdout) if e["name"] == "provider"]
    assert entry["login"]["logged_in"] is True and "access_token" not in json.dumps(entry)
    tokens = [token for token in fake.access_tokens] + [token for token in fake.refresh_tokens]
    for path in (host.home / ".config").rglob("*"):
        if path.is_file():
            assert not any(token in path.read_text(errors="replace") for token in tokens), path
    out = host.run("mcp", "logout", "provider", env=env)
    assert out.returncode == 0 and "logged out" in out.stdout and "revoked" in out.stdout, out.stdout + out.stderr
    assert re.search(r"provider\s+stopped \(needs login\)", host.run("mcp", "list", env=env).stdout)


def test_options_of_a_remote_server_are_refused_for_a_catalog_one(tmp_path):
    with pytest.raises(ValueError, match="for a remote server"):
        m.cli(["add", "duckduckgo", "--sse"])


def test_the_secret_guard_knows_its_tokens(secrets_here, monkeypatch):
    """A token that turns up in the sandbox anyway (an agent's output, a file it writes) is held as any secret is."""
    m.add_remote("elevenlabs", out=[].append)
    O = m.remote_module().oauth_module()
    O.save("elevenlabs", {"v": O.RECORD_VERSION, "server": "elevenlabs", "url": "https://api.elevenlabs.io/v1/mcp",
                          "access_token": "at-" + "a" * 30, "refresh_token": "rt-" + "r" * 30, "expires_at": 9e9})
    L = m.launcher()
    monkeypatch.setattr(L, "load_mcp_module", lambda: m)
    a = L.parse_args(["claude", "--mcp", "elevenlabs"])
    entries, notes = L.secret_guard_values(a)
    assert not notes, notes
    assert {"mcp:elevenlabs:access_token", "mcp:elevenlabs:refresh_token"} <= {e.get("id") for e in entries}
    a = L.parse_args(["claude", "--mcp", "elevenlabs"])
    named, _notes = L.secret_guard_values(a, read=False)
    assert {"mcp:elevenlabs:access_token", "mcp:elevenlabs:refresh_token"} <= {e["id"] for e in named}
    assert all("value" not in e for e in named)


def test_a_mac_logs_in_for_a_linux_hosts_server_and_the_tokens_are_kept_there(tmp_path, fake, monkeypatch,
                                                                               secrets_here):
    """Remote parity: `mcp login NAME --host HOST` on a Mac (this side: darwin) for a server of a Linux host - the
    host's plan read there, the browser login here, the record kept in that host's secrets and nothing of it here.
    (The other way - a Mac as the host - runs the same `--plan` and `--import` there: tested live on the Mac.)"""
    sys.path.insert(0, str(ROOT / "tests"))
    from live_fakes import Host
    from test_mcp_remote_oauth import free_port
    host = Host(tmp_path / "h")
    env = {**fake.env({}), "SANDBOX_AI_SECRETS": "file", "SANDBOX_AI_SECRETS_PLAIN": "1"}
    assert host.run("mcp", "add", "provider", "--url", F.MCP_URL, env=env).returncode == 0
    ran = []

    class Hosts:
        def run(self, name, args, input=None, timeout=60):
            ran.append((name, list(args)))
            done = subprocess.run(host.command(*args), cwd=host.workspace, env={**host.env, **env}, input=input or "",
                                  capture_output=True, text=True, timeout=timeout)
            return done.returncode, done.stdout, done.stderr
    R = m.remote_module()
    O = R.oauth_module()
    monkeypatch.setattr(O.sys, "platform", "darwin")
    for key, value in fake.env({}).items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(O, "CALLBACK_PORT", free_port())
    a = SimpleNamespace(name="provider", host="linux", paste=False, client_id=None, scope=None, plan=False,
                        import_=False)
    said = []
    assert R.login_main(a, {}, None, out=said.append, opener=fake.browser, hosts=Hosts()) == 0
    assert [args[-1] for _name, args in ran] == ["--plan", "--import"] and {n for n, _ in ran} == {"linux"}
    assert "provider logged in on linux" in said[-1]
    (entry,) = [e for e in json.loads(host.run("mcp", "list", "--json", env=env).stdout) if e["name"] == "provider"]
    assert entry["login"]["logged_in"] is True
    assert O.load("provider") is None, "nothing of it kept on the Mac"


def test_without_registration_the_client_id_is_asked_right_there_and_kept(secrets_here, tmp_path_factory,
                                                                          monkeypatch):
    """Dead-end round R01: a provider that takes neither client documents nor registrations ended the login with
    "give its id: sandbox-ai mcp set NAME --oauth-client-id ID" - a command that does not exist. On a terminal (the
    app's and the web page's Log in… run it in one) the client id is asked right there, the login goes on, and the id
    is kept for the next login; without an answer the refusal names the real command."""
    from test_mcp_remote_oauth import free_port
    provider = F.FakeProvider(tmp_path_factory.mktemp("cert"), mode="none")
    try:
        for key, value in provider.env({}).items():
            monkeypatch.setenv(key, value)
        for key in ("no_proxy", "NO_PROXY", "all_proxy", "ALL_PROXY"):
            monkeypatch.delenv(key, raising=False)
        R = m.remote_module()
        monkeypatch.setattr(R.oauth_module(), "CALLBACK_PORT", free_port())
        m.add_remote("hosted", F.MCP_URL, out=[].append)
        a = SimpleNamespace(name="hosted", host=None, paste=False, scope=None, client_id=None, plan=False,
                            import_=False)
        with pytest.raises(ValueError) as refused:
            R.login_main(a, m.definitions(), m.write_definition, out=[].append, opener=provider.browser,
                         read=lambda prompt: "")
        assert "sandbox-ai mcp login hosted --client-id ID" in str(refused.value)
        assert "mcp set" not in str(refused.value)
        asked, said = [], []
        assert R.login_main(a, m.definitions(), m.write_definition, out=said.append, opener=provider.browser,
                            read=lambda prompt: asked.append(prompt) or "my-registered-client") == 0
        assert len(asked) == 1 and "client id" in asked[0]
        assert m.definitions()["hosted"]["remote"]["client_id"] == "my-registered-client"
        assert R.oauth_module().load("hosted")["client_id"] == "my-registered-client"
    finally:
        provider.close()
