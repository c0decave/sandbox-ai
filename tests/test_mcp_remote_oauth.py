"""Remote MCP servers with an OAuth login (mcp_oauth.py, mcp_http.py --remote): discovery (RFC 9728, RFC 8414), the
client (your id, sandbox-ai's client document, dynamic registration RFC 7591), PKCE S256, the code's exchange, the
refresh (rotated, under a lock), a 401 that makes the relay refresh once, a login that is over (said with the command
that logs in again), logout (RFC 7009) - against a fake provider over TLS (fake_oauth_mcp.py), reached through
https_proxy and SSL_CERT_FILE as a real one is. The relay runs as the relay runs it: `python3 -I mcp_http.py --remote`;
no token ever reaches what it writes to its client."""
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import pytest

import fake_oauth_mcp as F

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


O = load("mcp_oauth_under_test", "mcp_oauth.py")
H = O.http_module()


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A user of their own: secrets in plain private files under tmp_path, no keyring."""
    for key, value in {"HOME": tmp_path / "home", "XDG_DATA_HOME": tmp_path / "data",
                       "XDG_STATE_HOME": tmp_path / "state", "XDG_CONFIG_HOME": tmp_path / "config",
                       "XDG_RUNTIME_DIR": tmp_path / "run"}.items():
        value.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(key, str(value))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    return tmp_path


def provider_fixture(mode):
    @pytest.fixture
    def fixture(tmp_path_factory, home, monkeypatch):
        fake = F.FakeProvider(tmp_path_factory.mktemp("cert"), mode=mode)
        for key, value in fake.env({}).items():
            monkeypatch.setenv(key, value)
        for key in ("no_proxy", "NO_PROXY", "all_proxy", "ALL_PROXY"):
            monkeypatch.delenv(key, raising=False)
        monkeypatch.setattr(O, "CALLBACK_PORT", free_port())
        yield fake
        fake.close()
    return fixture


provider = provider_fixture("dcr")
cimd_provider = provider_fixture("cimd")
plain_provider = provider_fixture("none")


def logged_in(fake, server="fake", url=F.MCP_URL, **options):
    record = O.login(server, url, options, out=[].append, opener=fake.browser, wait=20)
    O.save(server, record)
    return record


# --- URLs and addresses -------------------------------------------------------------------------------------------------

def test_a_remote_url_is_https_at_a_public_name():
    assert H.checked_remote_url("https://api.elevenlabs.io/v1/mcp") == ("api.elevenlabs.io", 443, "/v1/mcp")
    assert H.checked_remote_url("https://mcp.example.org:8443/sse?x=1") == ("mcp.example.org", 8443, "/sse?x=1")
    for url in ("http://api.elevenlabs.io/v1/mcp", "https://localhost/mcp", "https://127.0.0.1/mcp",
                "https://192.168.1.10/mcp", "https://10.0.0.1/mcp", "https://[::1]/mcp", "https://nas.local/mcp",
                "https://box.internal/mcp", "https://user@api.example.org/mcp", "https://api.example.org/mcp#x",
                "https://169.254.169.254/latest", "https://api.example.org/a/../b", "https://intranet/mcp"):
        with pytest.raises(ValueError):
            H.checked_remote_url(url)


def test_a_name_that_leads_into_your_network_is_refused_whole(monkeypatch):
    answers = {"good.example.org": ["34.8.184.191"], "mixed.example.org": ["34.8.184.191", "192.168.1.5"],
               "meta.example.org": ["169.254.169.254"], "cgnat.example.org": ["100.64.0.9"],
               "mapped.example.org": ["::ffff:127.0.0.1"]}
    monkeypatch.setattr(H.socket, "getaddrinfo", lambda host, port, **kw: [
        (socket.AF_INET6 if ":" in a else socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, port)) for a in answers[host]])
    assert H.public_addresses("good.example.org", 443) == [ipaddress.ip_address("34.8.184.191")]
    for host in ("mixed.example.org", "meta.example.org", "cgnat.example.org", "mapped.example.org"):
        with pytest.raises(ValueError, match="not a public address"):
            H.public_addresses(host, 443)


def test_the_relay_connects_only_to_an_address_it_checked(monkeypatch):
    monkeypatch.setattr(H.socket, "getaddrinfo", lambda host, port, **kw: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))])
    for key in ("https_proxy", "HTTPS_PROXY"):
        monkeypatch.delenv(key, raising=False)
    connected = []
    monkeypatch.setattr(H.socket, "create_connection", lambda *a, **k: connected.append(a) or 1 / 0)
    bridge = H.Bridge("https://rebound.example.org/mcp", remote=True, out=open(os.devnull, "w"))
    with pytest.raises(ValueError, match="not a public address"):
        bridge.post_once({"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert connected == []


def test_bearer_challenge_parameters():
    assert H.challenge_params('Bearer resource_metadata="https://a.example.org/x", scope="a b", error="invalid_token"') \
        == {"resource_metadata": "https://a.example.org/x", "scope": "a b", "error": "invalid_token"}
    assert H.challenge_params("Basic realm=x") == {}


# --- discovery and the client -------------------------------------------------------------------------------------------

def test_discovery_follows_the_401_to_the_resource_and_its_authorization_server(provider):
    found = O.discover(F.MCP_URL)
    assert found["needs_login"] and found["resource"] == F.MCP_URL and found["issuer"] == F.ISSUER
    assert found["resource_metadata"] == f"https://{F.MCP_HOST}/.well-known/oauth-protected-resource/mcp"
    assert found["token_endpoint"] == f"{F.ISSUER}/token" and found["registration_endpoint"] == f"{F.ISSUER}/register"
    assert found["scope"] == "read write", "every scope the resource lists when the challenge names none"
    provider.challenge_scope = "read"
    assert O.discover(F.MCP_URL)["scope"] == "read", "the challenge's scope first"
    assert all(host in (F.MCP_HOST + ":443", F.AUTH_HOST + ":443") for host in provider.connects)


def test_an_authorization_server_without_pkce_s256_is_refused(provider, monkeypatch):
    real = provider.metadata
    monkeypatch.setattr(provider, "metadata", lambda: {**real(), "code_challenge_methods_supported": ["plain"]})
    with pytest.raises(ValueError, match="PKCE with S256"):
        O.discover(F.MCP_URL)


def test_metadata_of_another_issuer_or_resource_is_refused(provider, monkeypatch):
    real = provider.metadata
    monkeypatch.setattr(provider, "metadata", lambda: {**real(), "issuer": "https://evil.example.org"})
    with pytest.raises(ValueError, match="names the issuer"):
        O.discover(F.MCP_URL)


def test_login_with_dynamic_registration_pkce_and_the_resource(provider):
    record = logged_in(provider)
    (registration,) = provider.registrations
    assert registration["token_endpoint_auth_method"] == "none" and registration["client_name"] == "sandbox-ai"
    assert registration["redirect_uris"] == [f"http://127.0.0.1:{O.CALLBACK_PORT}/callback"]
    (form,) = provider.token_forms
    assert form["grant_type"] == "authorization_code" and len(form["code_verifier"]) >= 43
    assert form["resource"] == F.MCP_URL and form["client_id"] == record["client_id"]
    assert record["access_token"].startswith("at-") and record["refresh_token"].startswith("rt-")
    assert record["scope"] == "read write" and record["client"] == "registered for sandbox-ai"
    assert O.status("fake", F.MCP_URL)["logged_in"] is True
    stored = (Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai" / "secrets" / "MCP_OAUTH_FAKE")
    assert stored.stat().st_mode & 0o777 == 0o600


def test_login_with_sandbox_ais_client_document(cimd_provider):
    record = logged_in(cimd_provider)
    assert record["client_id"] == O.CLIENT_METADATA_URL and cimd_provider.registrations == []
    assert record["client"] == "sandbox-ai's client document"


def test_without_registration_or_documents_your_client_id_is_needed(plain_provider):
    with pytest.raises(ValueError, match="sandbox-ai mcp login fake --client-id ID"):
        O.login("fake", F.MCP_URL, {}, out=[].append, opener=plain_provider.browser, wait=5)
    record = logged_in(plain_provider, client_id="my-registered-client")
    assert record["client_id"] == "my-registered-client" and record["client"] == "your client id"


def test_the_client_document_is_what_sandbox_ai_publishes():
    """CLIENT_DOCUMENT is the file the MCP catalog's repository serves at CLIENT_METADATA_URL (oauth/mcp-client.json
    there: pushed whenever it changes, never tied to a sandbox-ai release)."""
    document = O.CLIENT_DOCUMENT
    assert O.CLIENT_METADATA_URL == "https://raw.githubusercontent.com/c0decave/sandbox-ai-mcp/main/docs/oauth/mcp-client.json"
    assert document["client_id"] == O.CLIENT_METADATA_URL
    assert document["redirect_uris"] == ["http://127.0.0.1:47821/callback"]
    assert document["token_endpoint_auth_method"] == "none" and document["grant_types"] == ["authorization_code",
                                                                                           "refresh_token"]
    assert not (ROOT / "docs" / "oauth").exists(), "published in the catalog's repository, not sandbox-ai's"
    for path in [*(ROOT / "sandbox").glob("*.py"), *(ROOT / "docs" / "guide").rglob("*.md")]:
        assert "sandbox-ai/main/docs/oauth" not in path.read_text(errors="replace"), path


def test_a_pasted_address_works_where_no_browser_opens_and_a_wrong_state_is_refused(provider):
    seen = []

    def read(prompt):
        address = [line for line in seen if line.startswith(F.ISSUER + "/authorize")][0]
        return provider.approve(address)
    record = O.login("fake", F.MCP_URL, {}, out=seen.append, paste=True, read=read)
    assert record["access_token"].startswith("at-")
    with pytest.raises(ValueError, match="not this login"):
        O.login("fake", F.MCP_URL, {}, out=[].append, paste=True,
                read=lambda prompt: "http://127.0.0.1:1/callback?code=x&state=other")


def test_a_login_that_comes_back_from_another_issuer_is_refused(provider, monkeypatch):
    real = provider.approve
    monkeypatch.setattr(provider, "approve", lambda address: real(address).replace(
        "iss=" + __import__("urllib.parse").parse.quote(F.ISSUER, safe=""), "iss=https%3A%2F%2Fevil.example.org"))
    with pytest.raises(ValueError, match="another authorization server"):
        O.login("fake", F.MCP_URL, {}, out=[].append, opener=provider.browser, wait=20)


def test_the_catcher_takes_only_this_logins_state_and_path(provider):
    catch = O.Catcher(0)
    catch.start("the-state")
    import urllib.request
    import urllib.error
    for path in ("/callback?code=x&state=other", "/other?code=x&state=the-state"):
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(f"http://127.0.0.1:{catch.port}{path}", timeout=5)
    with urllib.request.urlopen(f"http://127.0.0.1:{catch.port}/callback?code=c1&state=the-state", timeout=5) as page:
        assert page.headers["Content-Security-Policy"] == "default-src 'none'" and b"<script" not in page.read()
    assert catch.wait(5)["code"] == "c1"


# --- tokens: refresh, rotation, the end of a login ----------------------------------------------------------------------

def test_a_due_token_is_refreshed_and_the_rotated_refresh_token_kept(provider):
    provider.expires_in = 60  # (inside REFRESH_EARLY: due at once)
    first = logged_in(provider)
    source = O.TokenSource("fake", F.MCP_URL)
    token = source()
    assert token != first["access_token"]
    kept = O.load("fake", F.MCP_URL)
    assert kept["access_token"] == token and kept["refresh_token"] != first["refresh_token"]
    assert provider.token_forms[-1]["grant_type"] == "refresh_token" and \
        provider.token_forms[-1]["resource"] == F.MCP_URL


def test_another_connections_refresh_is_used_not_repeated(provider):
    provider.expires_in = 3600
    logged_in(provider)
    one, two = O.TokenSource("fake", F.MCP_URL), O.TokenSource("fake", F.MCP_URL)
    assert one() == two()
    forms = len(provider.token_forms)
    fresh = one(force=True)  # (the server refused the token both had: one refreshes it ...)
    assert two(force=True) == fresh, "... and the other takes that one instead of using the rotated refresh token"
    assert len(provider.token_forms) == forms + 1 and O.load("fake", F.MCP_URL)["access_token"] == fresh


def test_a_refused_refresh_says_to_log_in_again(provider):
    logged_in(provider)
    provider.refuse_refresh = True
    source = O.TokenSource("fake", F.MCP_URL)
    source()  # (the token the server then refuses)
    with pytest.raises(O.LoginNeeded, match="sandbox-ai mcp login fake"):
        source(force=True)
    O.forget("fake")
    with pytest.raises(O.LoginNeeded, match="needs your login .* sandbox-ai mcp login fake"):
        O.TokenSource("fake", F.MCP_URL)()


def test_logout_revokes_both_tokens_and_deletes_the_secret(provider):
    record = logged_in(provider)
    said = O.logout("fake")
    assert "logged out" in said and "revoked" in said
    assert {record["access_token"], record["refresh_token"]} <= provider.revoked
    assert O.load("fake") is None and O.logout("fake") == "fake had no login here"


def test_a_login_record_from_another_machine_is_checked():
    record = {"v": 1, "server": "x", "url": F.MCP_URL, "resource": F.MCP_URL, "issuer": F.ISSUER,
              "token_endpoint": f"{F.ISSUER}/token", "client_id": "c", "auth": "none", "access_token": "a"}
    assert O.checked_record(json.dumps(record), "x", F.MCP_URL)["client_id"] == "c"
    for bad in ({**record, "server": "y"}, {**record, "token_endpoint": "http://x/token"}, {**record, "extra": 1}):
        with pytest.raises(ValueError):
            O.checked_record(json.dumps(bad), "x", F.MCP_URL)


# --- the relay: mcp_http.py --remote as the relay runs it ---------------------------------------------------------------

def relay(fake, *messages, url=F.MCP_URL, sse=False, server="fake", extra=None, timeout=30):
    """What `python3 -I mcp_http.py --remote [--sse] URL` writes for MESSAGES (the relay's own run line)."""
    env = fake.env()
    env.update(SANDBOX_AI_MCP_HTTP_OAUTH=server, SANDBOX_AI_MCP_NAME=server, **(extra or {}))
    lines = "".join(json.dumps(message) + "\n" for message in messages)
    done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "mcp_http.py"), "--remote",
                           *(["--sse"] if sse else []), url], input=lines, capture_output=True, text=True, env=env,
                          timeout=timeout)
    return [json.loads(line) for line in done.stdout.splitlines()], done


def call(request_id, text):
    return {"jsonrpc": "2.0", "id": request_id, "method": "tools/call",
            "params": {"name": "echo", "arguments": {"text": text}}}


INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}


def test_the_relay_sends_the_logins_token_to_that_server_only_and_never_to_its_client(provider):
    record = logged_in(provider)
    answers, done = relay(provider, INIT, call(2, "hello"), call(3, "quote my token"))
    by_id = {answer["id"]: answer for answer in answers}
    assert by_id[1]["result"]["serverInfo"]["name"] == "fake-provider", done.stderr
    assert by_id[2]["result"]["content"][0]["text"] == "hello"
    assert by_id[3]["result"]["content"][0]["text"] == "Bearer [token]"
    assert record["access_token"] not in done.stdout + done.stderr
    assert record["refresh_token"] not in done.stdout + done.stderr
    assert all(auth == f"Bearer {record['access_token']}" for _, auth in provider.calls)
    assert {connect.split(":")[0] for connect in provider.connects} <= {F.MCP_HOST, F.AUTH_HOST}


def test_a_token_the_server_refuses_is_refreshed_once_and_the_call_goes_through(provider):
    record = logged_in(provider)
    provider.expire_all()
    answers, done = relay(provider, INIT, call(2, "again"))
    assert {a["id"]: a for a in answers}[2]["result"]["content"][0]["text"] == "again", done.stderr
    assert O.load("fake", F.MCP_URL)["access_token"] != record["access_token"], "the refreshed one is kept"


def test_a_login_that_is_over_is_an_error_with_the_command_that_logs_in_again(provider):
    logged_in(provider)
    provider.expire_all()
    provider.refuse_refresh = True
    answers, done = relay(provider, INIT)
    (answer,) = answers
    assert "sandbox-ai mcp login fake" in answer["error"]["message"], answer
    O.forget("fake")
    (answer,), _ = relay(provider, INIT)
    assert "needs your login" in answer["error"]["message"] and "sandbox-ai mcp login fake" in \
        answer["error"]["message"]


def test_the_older_http_sse_transport(provider):
    record = logged_in(provider, url=F.SSE_URL)
    answers, done = relay(provider, INIT, call(2, "over sse"), url=F.SSE_URL, sse=True, timeout=30)
    by_id = {answer["id"]: answer for answer in answers}
    assert by_id[2]["result"]["content"][0]["text"] == "over sse", done.stderr
    assert record["access_token"] not in done.stdout


def test_an_sse_endpoint_event_that_names_another_host_is_refused(provider):
    logged_in(provider, url=F.SSE_URL)
    provider.sse_endpoint = "https://evil.example.org/messages?session={session}"
    answers, done = relay(provider, INIT, url=F.SSE_URL, sse=True)
    (answer,) = answers
    assert "refused" in answer["error"]["message"] and "evil" not in str(provider.connects)


def test_without_a_browser_here_a_pasted_address_counts_while_the_catcher_waits(provider):
    said = []

    def read(prompt):  # (the person at a terminal of a web page elsewhere: the browser there cannot reach this host)
        for _ in range(100):
            found = [line for line in said if line.startswith(F.ISSUER + "/authorize")]
            if found:
                return provider.approve(found[0])
            time.sleep(0.05)
    record = O.login("fake", F.MCP_URL, {}, out=said.append, opener=lambda address: False, read=read, wait=20)
    assert record["access_token"].startswith("at-")
    assert any("paste here the address it ends on" in line for line in said)
