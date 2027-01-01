#!/usr/bin/env python3
"""OAuth 2.1 logins for remote MCP servers (the MCP authorization spec): the human logs in in THEIR browser, the
tokens stay in sandbox-ai's secrets on this host, and only the relay's mcp_http.py (--remote) sends the access token
- to that one server. No agent, no sandbox and no MCP server container ever sees a token.

  discovery     the server's 401 names its protected resource metadata (RFC 9728: WWW-Authenticate resource_metadata,
                else /.well-known/oauth-protected-resource[/PATH]); its first authorization server's metadata (RFC 8414:
                /.well-known/oauth-authorization-server[/PATH], else OpenID's); PKCE S256 must be offered
  the client    a client id you give (--oauth-client-id: registered by you at the provider) - else sandbox-ai's client
                metadata document (CLIENT_METADATA_URL, an https client id: where the server takes those) - else
                dynamic client registration (RFC 7591: a public client for this login's redirect) - else the login
                says which client id it needs
  the login     PKCE S256, a state, the resource (RFC 8707) and the scope (the challenge's, else every scope the
                resource lists; --scope chooses); the browser opens on this host and comes back to a one-shot catcher
                on 127.0.0.1:CALLBACK_PORT/callback (the state checked, an iss checked where the server sends one:
                RFC 9207). Without a browser here (--paste: a host over SSH, a web page elsewhere) the address the
                browser ends on is pasted instead.
  the tokens    one secret per server (MCP_OAUTH_NAME, sandbox-ai secrets: the keyring or the encrypted files, 0600):
                {v, server, url, resource, issuer, token_endpoint, revocation_endpoint, client_id, client_secret,
                auth, scope, access_token, refresh_token, expires_at}. Refreshed by the relay before it expires and
                when the server answers 401, under a lock (a rotated refresh token is used once); a refresh the server
                refuses says to log in again.
  logout        the tokens revoked where the server offers it (RFC 7009), the secret deleted.

On another host of `sandbox-ai hosts` the login runs where the human is (here, their browser) and the tokens go to
that host's secrets over the SSH connection, on standard input (`mcp login NAME --host HOST`).

Standard library only.
"""
import base64
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys
import threading
import time
from urllib.parse import parse_qs, quote, urlencode, urlsplit, urlunsplit

HERE = Path(__file__).resolve().parent
LOADING = threading.RLock()
RECORD_VERSION = 1
SECRET_PREFIX = "MCP_OAUTH_"
# sandbox-ai's client metadata document (an OAuth client id that is an https URL: draft-ietf-oauth-client-id-metadata-
# document, MCP 2025-11-25): CLIENT_DOCUMENT, published in the MCP catalog's repository (oauth/mcp-client.json there),
# which is pushed whenever it changes - not with sandbox-ai's releases.
CLIENT_METADATA_URL = "https://raw.githubusercontent.com/c0decave/sandbox-ai-mcp/main/docs/oauth/mcp-client.json"
CALLBACK_PORT = 47821  # the redirect the document names: http://127.0.0.1:47821/callback
CALLBACK_PATH = "/callback"
CLIENT_NAME = "sandbox-ai"
CLIENT_DOCUMENT = {
    "client_id": CLIENT_METADATA_URL,
    "client_name": CLIENT_NAME,
    "client_uri": "https://github.com/c0decave/sandbox-ai",
    "redirect_uris": [f"http://127.0.0.1:{CALLBACK_PORT}{CALLBACK_PATH}"],
    "grant_types": ["authorization_code", "refresh_token"],
    "response_types": ["code"],
    "token_endpoint_auth_method": "none",
}
LOGIN_WAIT = 600  # seconds the catcher waits for the browser
REFRESH_EARLY = 120  # a token is refreshed this many seconds before it expires
LIFETIME_LIMIT = 100 * 365 * 86400  # an "expires_in" beyond this is no end said (Infinity, 1e20: no date holds it)
JSON_LIMIT = 1 << 20
RECORD_LIMIT = 8192  # what one secret holds (secret_store.LIMIT)
TIMEOUT = 30
INITIALIZE = {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
    "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "sandbox-ai", "version": "1"}}}


class LoginNeeded(ValueError):
    """There is no usable login: the human logs in (again)."""


_http = None
_secrets = None


def http_module():
    """mcp_http.py (its public HTTPS connection and URL checks), loaded once - the one the relay runs, when it is."""
    global _http
    with LOADING:
        if _http is None:
            spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_http_for_oauth", HERE / "mcp_http.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _http = loaded
    return _http


def secret_store():
    """secret_store.py (sandbox-ai secrets), loaded once."""
    global _secrets
    with LOADING:
        if _secrets is None:
            loaded = sys.modules.get("sandbox_ai_secret_store")
            if loaded is None:
                spec = importlib.util.spec_from_file_location("sandbox_ai_secret_store_for_oauth",
                                                              HERE / "secret_store.py")
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
            _secrets = loaded
    return _secrets


def secret_name(server):
    """The secret that holds server SERVER's login: MCP_OAUTH_ and its name in capitals, - as _."""
    return SECRET_PREFIX + re.sub(r"[^A-Za-z0-9]", "_", server).upper()


# --- HTTP ---------------------------------------------------------------------------------------------------------------

def request(url, method="GET", body=None, headers=None, timeout=TIMEOUT):
    """(status, {header: value} with lower-case names, body bytes) of an https request to URL - a public host only
    (mcp_http.PublicHTTPSConnection), no redirect followed, at most JSON_LIMIT bytes read."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ValueError(f"{url[:200]} is no https URL: OAuth runs over https only")
    try:
        port = parts.port or 443
    except ValueError:
        raise ValueError(f"{url[:200]} has no valid port") from None
    H = http_module()
    connection = H.PublicHTTPSConnection(parts.hostname, port, timeout)
    try:
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        connection.request(method, path, body=body, headers={"User-Agent": "sandbox-ai-oauth/1",
                                                             "Accept": "application/json", **(headers or {})})
        answer = connection.getresponse()
        data = answer.read(JSON_LIMIT + 1)
        if len(data) > JSON_LIMIT:
            raise ValueError(f"{parts.hostname} answered with more than {JSON_LIMIT >> 20} MiB")
        return answer.status, {key.lower(): value for key, value in answer.getheaders()}, data
    except OSError as exc:
        if exc.__class__.__name__ == "SSLCertVerificationError":
            raise ValueError(f"{parts.hostname}: its certificate is not trusted here ({exc})") from None
        raise ValueError(f"{parts.hostname} does not answer ({exc.__class__.__name__}: {exc})") from None
    finally:
        connection.close()


def json_document(status, body, what):
    """BODY (an answer of status STATUS) as a JSON object, else ValueError naming WHAT."""
    if status != 200:
        raise ValueError(f"{what}: HTTP {status}")
    try:
        found = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise ValueError(f"{what}: no JSON") from None
    if not isinstance(found, dict):
        raise ValueError(f"{what}: no JSON object")
    return found


def https_url(value, what):
    """VALUE, an https URL (WHAT says which), else ValueError."""
    if not isinstance(value, str) or len(value) > 2000 or urlsplit(value).scheme != "https" or \
            not urlsplit(value).hostname or any(c in value for c in "\r\n\t\0 "):
        raise ValueError(f"the server's {what} is no https URL: {str(value)[:200]!r}")
    return value


def origin(url):
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def well_known(url, name):
    """The places of the well-known document NAME for URL: inserted before its path (RFC 8414, RFC 9728), then at
    the root."""
    parts = urlsplit(url)
    path = parts.path.rstrip("/")
    found = [f"{origin(url)}/.well-known/{name}{path}"] if path else []
    return found + [f"{origin(url)}/.well-known/{name}"]


def resource_of(url):
    """URL's canonical form as a resource (RFC 8707): scheme and host in lower case, no fragment, no query."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path or "", "", ""))


# --- discovery ----------------------------------------------------------------------------------------------------------

def discover(url, fetch=None):
    """What a login to the remote MCP server URL needs: {"needs_login", "resource", "resource_metadata", "issuer",
    "authorization_endpoint", "token_endpoint", "revocation_endpoint", "registration_endpoint", "cimd", "scope",
    "scopes_supported", "iss_parameter"} - "needs_login" False (and nothing else) when the server answers without a
    login. ValueError: what is missing or wrong, in words."""
    fetch = fetch or request
    H = http_module()
    H.checked_remote_url(url)
    status, headers, _ = fetch(url, method="POST", body=json.dumps(INITIALIZE).encode(), headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    challenge = H.challenge_params(headers.get("www-authenticate")) if status in (401, 403) else {}
    places = [challenge["resource_metadata"]] if challenge.get("resource_metadata") else []
    places += [place for place in well_known(url, "oauth-protected-resource") if place not in places]
    metadata, where = None, None
    for place in places:
        https_url(place, "resource metadata")
        found_status, _, body = fetch(place)
        if found_status == 200:
            metadata, where = json_document(found_status, body, f"the resource metadata at {place}"), place
            break
    if metadata is None:
        if status not in (401, 403):
            return {"needs_login": False, "status": status}
        # (a hosted server that takes an API key instead - dead-end round R30: mcp_remote.login_main asks for it)
        error = ValueError(f"{url} wants a login (HTTP {status}) but publishes no OAuth resource metadata (RFC 9728): "
                           "it takes no OAuth login - an API key instead?")
        error.code, error.status = KEY_NEEDED, status
        raise error
    resource = metadata.get("resource") or resource_of(url)
    https_url(resource, "resource")
    # (the resource is the server's URL or a path above it - /v1 for /v1/mcp, never /v1 for /v1mcp: review 0.2.92
    # mcp r1)
    above = resource_of(resource).rstrip("/")
    if origin(resource).lower() != origin(url).lower() or not (
            resource_of(url).rstrip("/") == above or resource_of(url).startswith(above + "/")):
        raise ValueError(f"the resource metadata at {where} is for {resource}, not for {url}: refused")
    servers = metadata.get("authorization_servers")
    if not isinstance(servers, list) or not servers:
        raise ValueError(f"the resource metadata at {where} names no authorization server")
    issuer = https_url(servers[0], "authorization server").rstrip("/")
    server = None
    issuer_places = [f"{origin(issuer)}/.well-known/{name}{urlsplit(issuer).path.rstrip('/')}"
                     for name in ("oauth-authorization-server", "openid-configuration")]
    if urlsplit(issuer).path.strip("/"):
        issuer_places.append(issuer + "/.well-known/openid-configuration")
    for place in issuer_places:
        found_status, _, body = fetch(place)
        if found_status == 200:
            server = json_document(found_status, body, f"the authorization server's metadata at {place}")
            break
    if server is None:
        raise ValueError(f"the authorization server {issuer} publishes no metadata (RFC 8414 or OpenID) - tried "
                         + ", ".join(issuer_places))
    if str(server.get("issuer") or "").rstrip("/") != issuer:
        raise ValueError(f"the authorization server's metadata names the issuer {str(server.get('issuer'))[:200]!r}, "
                         f"not {issuer}: refused")
    if "S256" not in (server.get("code_challenge_methods_supported") or []):
        raise ValueError(f"the authorization server {issuer} does not offer PKCE with S256 (the MCP spec needs it): "
                         "no login")
    scopes = metadata.get("scopes_supported") if isinstance(metadata.get("scopes_supported"), list) else []
    scope = challenge.get("scope") or " ".join(str(item) for item in scopes if isinstance(item, str)) or None
    return {"needs_login": True, "resource": resource, "resource_metadata": where, "issuer": issuer,
            "authorization_endpoint": https_url(server.get("authorization_endpoint"), "authorization endpoint"),
            "token_endpoint": https_url(server.get("token_endpoint"), "token endpoint"),
            "revocation_endpoint": https_url(server["revocation_endpoint"], "revocation endpoint")
            if server.get("revocation_endpoint") else None,
            "registration_endpoint": https_url(server["registration_endpoint"], "registration endpoint")
            if server.get("registration_endpoint") else None,
            "cimd": server.get("client_id_metadata_document_supported") is True,
            "auth_methods": [m for m in server.get("token_endpoint_auth_methods_supported") or ["client_secret_basic"]
                             if isinstance(m, str)],
            "scope": scope, "scopes_supported": scopes,
            "iss_parameter": server.get("authorization_response_iss_parameter_supported") is True}


# --- the client ---------------------------------------------------------------------------------------------------------

def redirect_uri(port):
    return f"http://127.0.0.1:{port}{CALLBACK_PATH}"


def client_for(found, redirect, options, fetch=None):
    """{"client_id", "client_secret", "auth", "how"} for a login at FOUND's server coming back to REDIRECT: OPTIONS'
    client id (registered by you), else sandbox-ai's client metadata document where the server takes one, else a
    client registered now (RFC 7591). ValueError when none is possible, with what to do."""
    fetch = fetch or request
    if options.get("client_id"):
        return {"client_id": options["client_id"], "client_secret": options.get("client_secret"),
                "auth": "client_secret_post" if options.get("client_secret") else "none", "how": "your client id"}
    document = options.get("client_metadata") or CLIENT_METADATA_URL
    if found.get("cimd"):
        return {"client_id": document, "client_secret": None, "auth": "none", "how": "sandbox-ai's client document"}
    if found.get("registration_endpoint"):
        body = {"client_name": CLIENT_NAME, "redirect_uris": [redirect], "grant_types": ["authorization_code",
                                                                                         "refresh_token"],
                "response_types": ["code"], "token_endpoint_auth_method": "none",
                "client_uri": "https://github.com/c0decave/sandbox-ai"}
        if found.get("scope"):
            body["scope"] = found["scope"]
        status, _, answer = fetch(found["registration_endpoint"], method="POST", body=json.dumps(body).encode(),
                                  headers={"Content-Type": "application/json"})
        if status not in (200, 201):
            raise client_needed(f"the registration of a client at {found['issuer']} was refused (HTTP {status}"
                                f"{': ' + error_text(answer) if error_text(answer) else ''})", found)
        client = json_document(200, answer, "the client registration")
        if not isinstance(client.get("client_id"), str) or not client["client_id"]:
            raise ValueError("the client registration answered without a client id")
        method = client.get("token_endpoint_auth_method") or "none"
        secret = client.get("client_secret") if isinstance(client.get("client_secret"), str) else None
        return {"client_id": client["client_id"], "client_secret": secret,
                "auth": method if secret and method in ("client_secret_post", "client_secret_basic") else "none",
                "how": "registered for sandbox-ai"}
    raise client_needed(f"the authorization server {found['issuer']} takes neither client documents nor "
                        "registrations", found)


NO_LOGIN = "no-login"  # (the code of a login at a URL that answers without one: login_main offers what fits)
CLIENT_NEEDED = "client-id"  # (the code of a login that needs a client id of yours: login_main asks for it)
KEY_NEEDED = "api-key"  # (the code of a login at a URL that wants one but offers no OAuth: login_main asks for a key)


def client_needed(why, found, server="NAME"):
    """The ValueError of a login that needs the human's own client id at the provider (WHY: what the provider does
    not take), coded CLIENT_NEEDED: a terminal asks for the id right there (mcp_remote.login_main), else it names the
    command that gives it (dead-end round R01: it named `mcp set NAME --oauth-client-id`, which does not exist)."""
    error = ValueError(f"{why}: register a client there (redirect {redirect_uri(CALLBACK_PORT)}) and give its id: "
                       f"sandbox-ai mcp login {server} --client-id ID")
    error.code, error.why, error.issuer = CLIENT_NEEDED, why, found.get("issuer")
    return error


def error_text(body):
    """The OAuth error of an answer's BODY ({"error", "error_description"}, also inside "detail"), in words, or ""."""
    try:
        found = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, AttributeError, RecursionError):
        return ""
    if isinstance(found, dict) and isinstance(found.get("detail"), dict):
        found = found["detail"]
    if not isinstance(found, dict) or not isinstance(found.get("error"), str):
        return ""
    text = found["error"][:100]
    if isinstance(found.get("error_description"), str):
        text += f" ({found['error_description'][:300]})"
    return text


def pkce():
    """(verifier, S256 challenge)."""
    import hashlib
    import secrets
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode("ascii")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode()
    return verifier, challenge


def authorization_url(found, client, redirect, challenge, state, scope):
    params = {"response_type": "code", "client_id": client["client_id"], "redirect_uri": redirect,
              "code_challenge": challenge, "code_challenge_method": "S256", "state": state,
              "resource": found["resource"]}
    if scope:
        params["scope"] = scope
    endpoint = found["authorization_endpoint"]
    return endpoint + ("&" if urlsplit(endpoint).query else "?") + urlencode(params, quote_via=quote)


# --- the browser's way back ---------------------------------------------------------------------------------------------

DONE_PAGE = (b"<!DOCTYPE html><meta charset=utf-8><title>sandbox-ai</title><p>The login is done: sandbox-ai has it. "
             b"You can close this tab.")
FAILED_PAGE = (b"<!DOCTYPE html><meta charset=utf-8><title>sandbox-ai</title><p>The login did not work: "
               b"sandbox-ai says why where you started it.")


class Catcher:
    """A one-shot catcher of the login's way back on 127.0.0.1:PORT (PORT 0: any free one): exactly one GET of
    CALLBACK_PATH that carries this login's state is taken; another path, another state or a second request is
    refused and the catcher keeps waiting. Its answer page is inert (no script)."""

    def __init__(self, port=CALLBACK_PORT):
        self.result = None
        self.done = threading.Event()
        self.state = None
        owner = self
        import http.server  # (here: a definition's check loads this module, never a login - performance 0.2.92 p2)

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):  # noqa: N802
                parts = urlsplit(self.path)
                query = {key: values[0] for key, values in parse_qs(parts.query).items()}
                if owner.done.is_set() or parts.path != CALLBACK_PATH or query.get("state") != owner.state:
                    self.answer(400, b"<!DOCTYPE html><p>Not this login.")
                    return
                owner.result = query
                self.answer(200 if "code" in query else 400, DONE_PAGE if "code" in query else FAILED_PAGE)
                owner.done.set()

            def answer(self, status, page):
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Security-Policy", "default-src 'none'")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)

        self.server = http.server.HTTPServer(("127.0.0.1", port), Handler)
        self.port = self.server.server_address[1]
        self.thread = None

    @property
    def redirect(self):
        return redirect_uri(self.port)

    def start(self, state):
        self.state = state
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        self.thread.start()

    def wait(self, timeout=LOGIN_WAIT):
        try:
            if not self.done.wait(timeout):
                raise ValueError(f"no login came back within {timeout // 60} minutes: start it again")
            return self.result
        finally:
            self.close()

    def close(self):
        if self.thread is not None:
            self.server.shutdown()
            self.thread = None
        self.server.server_close()


def catcher(preferred=CALLBACK_PORT, any_port=True):
    """A Catcher on PREFERRED, or (ANY_PORT) on a free port when that one is taken; None when neither."""
    with contextlib.suppress(OSError):
        return Catcher(preferred)
    if any_port:
        with contextlib.suppress(OSError):
            return Catcher(0)
    return None


def either(catch, state, wait, read=None):
    """The login's way back: what CATCH takes, or (READ) an address pasted meanwhile - whichever comes first."""
    import queue
    pasted = queue.Queue()
    if read is not None:
        def reader():
            with contextlib.suppress(EOFError, OSError, ValueError):
                pasted.put(read("address: "))
        threading.Thread(target=reader, name="mcp-login-paste", daemon=True).start()
    deadline = time.monotonic() + wait
    try:
        while time.monotonic() < deadline:
            if catch.done.wait(0.3):
                return catch.result
            with contextlib.suppress(queue.Empty):
                return pasted_answer(pasted.get_nowait(), state)
        raise ValueError(f"no login came back within {wait // 60} minutes: start it again")
    finally:
        catch.close()


def pasted_answer(text, state):
    """The query of the address the browser ended on (TEXT, pasted), checked against STATE."""
    text = (text or "").strip()
    query = {key: values[0] for key, values in parse_qs(urlsplit(text).query if "?" in text else text).items()}
    if query.get("state") != state:
        raise ValueError("the pasted address is not this login's (its state differs): start the login again")
    return query


# --- tokens -------------------------------------------------------------------------------------------------------------

def token_request(record, form, fetch=None):
    """The token endpoint's answer to FORM for RECORD's client: {"access_token", "refresh_token", "expires_in",
    "scope"}. LoginNeeded when the grant is refused (invalid_grant: revoked, expired, used)."""
    fetch = fetch or request
    form = {**form, "client_id": record["client_id"]}
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if record.get("client_secret") and record.get("auth") == "client_secret_basic":
        login = f"{quote(record['client_id'], safe='')}:{quote(record['client_secret'], safe='')}"
        headers["Authorization"] = "Basic " + base64.b64encode(login.encode()).decode("ascii")
    elif record.get("client_secret"):
        form["client_secret"] = record["client_secret"]
    status, _, body = fetch(record["token_endpoint"], method="POST", body=urlencode(form).encode(), headers=headers)
    if status != 200:
        said = error_text(body)
        if said.startswith(("invalid_grant", "invalid_client", "unauthorized_client")) or status == 401:
            raise LoginNeeded(f"the authorization server refused the login ({said or f'HTTP {status}'})")
        raise ValueError(f"the token endpoint answered HTTP {status}{': ' + said if said else ''}")
    tokens = json_document(status, body, "the token endpoint's answer")
    if not isinstance(tokens.get("access_token"), str) or not tokens["access_token"] or \
            str(tokens.get("token_type") or "bearer").lower() != "bearer":
        raise ValueError("the token endpoint answered without a Bearer access token")
    return tokens


def with_tokens(record, tokens, now=None):
    """RECORD with TOKENS (a token endpoint's answer) in it: a refresh token not sent again stays the one before."""
    now = time.time() if now is None else now
    expires = tokens.get("expires_in")
    updated = {**record, "access_token": tokens["access_token"],
               "refresh_token": tokens.get("refresh_token") or record.get("refresh_token"),
               "expires_at": int(now + int(expires)) if isinstance(expires, (int, float)) and not
               isinstance(expires, bool) and 0 < expires <= LIFETIME_LIMIT else None}
    if isinstance(tokens.get("scope"), str):
        updated["scope"] = tokens["scope"][:2000]
    return updated


def refreshed(record, fetch=None):
    """RECORD with fresh tokens (its refresh token); LoginNeeded when it has none or the server refuses it."""
    if not record.get("refresh_token"):
        raise LoginNeeded("the login has no refresh token and its access token expired")
    form = {"grant_type": "refresh_token", "refresh_token": record["refresh_token"], "resource": record["resource"]}
    return with_tokens(record, token_request(record, form, fetch))


def due(record, now=None):
    expires = record.get("expires_at")
    return isinstance(expires, int) and (time.time() if now is None else now) >= expires - REFRESH_EARLY


# --- where the tokens are kept ------------------------------------------------------------------------------------------

def load(server, url=None, ask=False):
    """Server SERVER's login record from sandbox-ai's secrets (for URL, when given), or None. ValueError when the
    secrets are locked."""
    try:
        text = secret_store().get(secret_name(server), ask=ask)
    except (OSError, ValueError) as exc:
        raise ValueError(f"the login of {server} cannot be read: {exc}") from None
    if not text:
        return None
    try:
        record = json.loads(text)
    except (ValueError, RecursionError):  # (damaged, or nested deeper than Python reads: no record)
        return None
    if not isinstance(record, dict) or record.get("v") != RECORD_VERSION or record.get("server") != server or \
            not isinstance(record.get("access_token"), str) or (url is not None and record.get("url") != url):
        return None
    return record


def save(server, record):
    """RECORD kept as the secret of server SERVER (the keyring, or the encrypted files: their password asked on a
    terminal when none is set). True when kept encrypted."""
    text = json.dumps(record, separators=(",", ":"), sort_keys=True)
    if len(text) > RECORD_LIMIT:
        raise ValueError(f"the login of {server} is larger than a secret holds ({len(text)} of {RECORD_LIMIT} "
                         "characters): its tokens are unusually long")
    S = secret_store()
    backend = S.store()
    if backend.name == "file":
        return backend.set(secret_name(server), text)
    backend.set(secret_name(server), text)
    return True


def forget(server):
    """The secret of server SERVER's login deleted (keyring and files); whether there was one."""
    S = secret_store()
    name = secret_name(server)
    backend = S.store()
    found = backend.delete(name)
    if backend.name != "file":
        found = S.FileStore().delete(name) or found
    return bool(found)


def lock_path(server):
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "mcp-oauth"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root / f"{re.sub(r'[^A-Za-z0-9_-]', '_', server)}.lock"


@contextlib.contextmanager
def locked(server):
    """Server SERVER's tokens for one process at a time: two relays never use one rotated refresh token twice."""
    import fcntl
    fd = os.open(lock_path(server), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


class TokenSource:
    """The relay's tokens of server SERVER at URL: TokenSource(force) is the access token - the kept one, refreshed
    when it is due or FORCE (the server answered 401) and kept again. LoginNeeded (in words, with the command) when
    there is no login or the server refuses its refresh."""

    def __init__(self, server, url, fetch=None):
        self.server, self.url, self.fetch = server, url, fetch
        self.record = None

    def fix(self):
        return f"log in: sandbox-ai mcp login {self.server}"

    def __call__(self, force=False):
        record = self.record
        if record is not None and not force and not due(record):
            return record["access_token"]
        with locked(self.server):
            kept = load(self.server, self.url)
            if kept is None:
                self.record = None
                raise LoginNeeded(f"MCP server {self.server} needs your login at its provider ({self.url}) - "
                                  f"{self.fix()}")
            if kept.get("access_token") != (record or {}).get("access_token") and not due(kept):
                self.record = kept  # (another connection refreshed it meanwhile)
                return kept["access_token"]
            if not force and not due(kept):
                self.record = kept
                return kept["access_token"]
            try:
                fresh = refreshed(kept, self.fetch)
            except LoginNeeded as exc:
                raise LoginNeeded(f"MCP server {self.server}: {exc} - your login is over; {self.fix()}") from None
            try:
                save(self.server, fresh)
            except (OSError, ValueError) as exc:  # (locked secrets: this connection goes on with it in memory)
                print(f"sandbox-ai mcp-http: the refreshed login of {self.server} could not be kept ({exc}); "
                      f"if it was rotated, the next connection needs a new login", file=sys.stderr)
            self.record = fresh
            return fresh["access_token"]


class BrokerSource:
    """TokenSource for a relay whose login is kept on another side of a pipe - macOS: the relay runs in podman
    machine's VM, the tokens stay in the Mac's Keychain and its tether refreshes them (mcp_machine.py): asked over the
    Unix socket PATH (one line {"force"} -> {"access_token", "expires_at"} or {"error", "login"}), kept until due."""

    def __init__(self, path, timeout=90):
        self.path, self.timeout = str(path), timeout
        self.record = None
        self.lock = threading.Lock()

    def __call__(self, force=False):
        with self.lock:
            record = self.record
            if record is not None and not force and not due(record):
                return record["access_token"]
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
                    conn.settimeout(self.timeout)
                    conn.connect(self.path)
                    conn.sendall(json.dumps({"force": bool(force)}).encode() + b"\n")
                    with conn.makefile("rb") as answer:
                        line = answer.readline(JSON_LIMIT)
            except OSError as exc:
                raise ValueError(f"the login's tokens could not be asked for ({exc.__class__.__name__}: {exc})") from None
            try:
                reply = json.loads(line or b"{}")
            except (ValueError, RecursionError):
                reply = {}
            if not isinstance(reply, dict):
                reply = {}
            if isinstance(reply.get("access_token"), str):
                expires = reply.get("expires_at")
                self.record = {"access_token": reply["access_token"],
                               **({"expires_at": expires} if isinstance(expires, int) else {})}
                return reply["access_token"]
            self.record = None
            error = str(reply.get("error") or "the login's tokens were not given")[:1000]
            raise LoginNeeded(error) if reply.get("login") else ValueError(error)


def broker_answer(source, request):
    """What the side that keeps the tokens answers a BrokerSource's REQUEST ({"force"}) with SOURCE (a TokenSource):
    {"access_token", "expires_at"} or {"error", "login"}."""
    try:
        token = source(bool(request.get("force")) if isinstance(request, dict) else False)
    except LoginNeeded as exc:
        return {"error": str(exc)[:1000], "login": True}
    except Exception as exc:  # noqa: BLE001 - said to the relay's client as the call's error
        return {"error": str(exc)[:1000]}
    expires = (source.record or {}).get("expires_at")
    return {"access_token": token, **({"expires_at": expires} if isinstance(expires, int) else {})}


# --- login and logout ---------------------------------------------------------------------------------------------------

def open_browser(url):
    """URL in this host's browser, never through a shell; False when there is no program to open it."""
    import shutil
    import subprocess
    programs = ("/usr/bin/open",) if sys.platform == "darwin" else ("xdg-open", "sensible-browser")
    if sys.platform != "darwin" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    if sys.platform == "darwin" and (os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY")):
        return False  # (a login over SSH: the Mac's screen is not where you are - its address is shown to open)
    for program in programs:
        if shutil.which(program):
            subprocess.Popen([program, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            return True
    return False


def login(server, url, options=None, out=print, opener=open_browser, paste=False, read=None, fetch=None,
          wait=LOGIN_WAIT):
    """A new login of server SERVER at URL: its record (not kept yet). OPTIONS: {"client_id", "client_secret",
    "client_metadata", "scope"}. The browser opens here (OPENER); PASTE (or no browser here): the human opens the
    address wherever their browser is and pastes the address it ends on (READ)."""
    options = options or {}
    found = discover(url, fetch)
    if not found["needs_login"]:
        status = found.get("status")
        error = ValueError(f"{url} answers without a login" + (f" (HTTP {status})" if status else "")
                           + ": nothing to log in to")
        error.code, error.status = NO_LOGIN, status  # (mcp_remote.login_main: what fits it asked right there)
        raise error
    scope = options.get("scope") or found.get("scope")
    # (a client registered now names this login's own redirect: any free port; a document or a client id of yours
    # names CALLBACK_PORT's)
    dynamic = not options.get("client_id") and not found.get("cimd") and bool(found.get("registration_endpoint"))
    catch = None if paste else catcher(CALLBACK_PORT, any_port=dynamic)
    if catch is None and not paste:
        out(f"sandbox-ai mcp: port {CALLBACK_PORT} on 127.0.0.1 is taken: paste the address instead")
        paste = True
    redirect = catch.redirect if catch is not None else redirect_uri(CALLBACK_PORT)
    try:
        try:
            client = client_for(found, redirect, options, fetch)
        except ValueError as exc:
            if getattr(exc, "code", None) != CLIENT_NEEDED:
                raise
            raise client_needed(exc.why, found, server) from None
        verifier, challenge = pkce()
        import secrets
        state = secrets.token_urlsafe(24)
        address = authorization_url(found, client, redirect, challenge, state, scope)
        out(f"sandbox-ai mcp: log in to {server} at {urlsplit(found['authorization_endpoint']).hostname} "
            f"(client: {client['how']}; scope: {scope or 'the server chooses'})")
        if catch is not None:
            catch.start(state)
            opened = opener(address)
            # No browser here but a person at a terminal (a web page's terminal on another machine, SSH): the
            # address the browser ends on may be pasted too - whichever comes first.
            typed = not opened and (read is not None or sys.stdin.isatty())
            if not opened:
                out("sandbox-ai mcp: open this address in your browser (no browser opens here)" + (
                    f"; if it is on another machine, paste here the address it ends on ({redirect}?...)"
                    if typed else ":"))
            else:
                out("sandbox-ai mcp: your browser opens; if not, open this address:")
            out(address)
            sys.stdout.flush()  # (read by a program - the app, a test - while this waits for the browser)
            answer = either(catch, state, wait, (read or input) if typed else None)
        else:
            out("sandbox-ai mcp: open this address in your browser, log in, then paste the address the browser ends "
                f"on (it starts with {redirect}; the page itself may not load):")
            out(address)
            sys.stdout.flush()
            answer = pasted_answer((read or input)("address: "), state)
    finally:
        if catch is not None:
            catch.close()
    if answer.get("error"):
        raise ValueError(f"the login was refused: {answer['error'][:100]}"
                         + (f" ({answer['error_description'][:300]})" if answer.get("error_description") else ""))
    if found.get("iss_parameter") or answer.get("iss"):
        if str(answer.get("iss") or "").rstrip("/") != found["issuer"]:
            raise ValueError("the login came back from another authorization server (iss) than it went to: refused")
    if not answer.get("code"):
        raise ValueError("the login came back without a code")
    record = {"v": RECORD_VERSION, "server": server, "url": url, "resource": found["resource"],
              "issuer": found["issuer"], "token_endpoint": found["token_endpoint"],
              "revocation_endpoint": found.get("revocation_endpoint"), "client_id": client["client_id"],
              "client_secret": client.get("client_secret"), "auth": client["auth"], "client": client["how"],
              "scope": scope, "at": int(time.time())}
    tokens = token_request(record, {"grant_type": "authorization_code", "code": answer["code"],
                                    "redirect_uri": redirect, "code_verifier": verifier,
                                    "resource": found["resource"]}, fetch)
    return with_tokens(record, tokens)


def logout(server, fetch=None):
    """Server SERVER's login revoked at its server where it offers that (RFC 7009) and deleted here: what was done,
    in words."""
    try:
        record = load(server, ask=True)
    except ValueError:
        record = None
    revoked = []
    if record is not None and record.get("revocation_endpoint"):
        for kind in ("refresh_token", "access_token"):
            if not record.get(kind):
                continue
            form = {"token": record[kind], "token_type_hint": kind, "client_id": record["client_id"]}
            if record.get("client_secret"):
                form["client_secret"] = record["client_secret"]
            try:
                status, _, _ = (fetch or request)(record["revocation_endpoint"], method="POST",
                                                  body=urlencode(form).encode(),
                                                  headers={"Content-Type": "application/x-www-form-urlencoded"})
                if status == 200:
                    revoked.append(kind.replace("_", " "))
            except ValueError:
                pass
    found = forget(server)
    if not found:
        return f"{server} had no login here"
    return f"{server}: logged out" + (f" ({' and '.join(revoked)} revoked at {record['issuer']})" if revoked else
                                       " (the server offers no revocation: the tokens are deleted here)"
                                       if record is not None and not record.get("revocation_endpoint") else
                                       " (the tokens are deleted here)")


def status(server, url=None, now=None):
    """{"logged_in", "expires_at", "expired", "refresh", "scope", "issuer", "client", "at"} of SERVER's login - never
    a token. "locked": the secrets are locked."""
    try:
        record = load(server, url)
    except ValueError:
        return {"logged_in": None, "locked": True}
    if record is None:
        return {"logged_in": False}
    now = time.time() if now is None else now
    expires = record.get("expires_at")
    return {"logged_in": True, "expires_at": expires, "expired": isinstance(expires, int) and now >= expires,
            "refresh": bool(record.get("refresh_token")), "scope": record.get("scope"),
            "issuer": record.get("issuer"), "client": record.get("client"), "at": record.get("at")}


def status_text(info):
    if info.get("locked"):
        return "login: cannot be read (sandbox-ai secrets unlock)"
    if not info.get("logged_in"):
        return "login: none (sandbox-ai mcp login NAME)"
    expires = info.get("expires_at")
    try:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(expires)) if isinstance(expires, int) else "no end said"
    except (OverflowError, OSError, ValueError):  # (a kept end past any date: review 0.2.92 mcp r3)
        when = "no end said"
    return (f"login: at {info.get('issuer')}, access token " + ("expired" if info.get("expired") else f"until {when}")
            + (", renewed by itself" if info.get("refresh") else ", no refresh token: log in again when it ends"))


def checked_record(text, server, url):
    """A login record sent from another machine (TEXT: its JSON) for SERVER at URL, checked; ValueError otherwise."""
    try:
        record = json.loads(text)
    except (ValueError, RecursionError):
        raise ValueError("the login sent is no JSON") from None
    keys = {"v", "server", "url", "resource", "issuer", "token_endpoint", "revocation_endpoint", "client_id",
            "client_secret", "auth", "client", "scope", "at", "access_token", "refresh_token", "expires_at"}
    if not isinstance(record, dict) or set(record) - keys or record.get("v") != RECORD_VERSION or \
            record.get("server") != server or record.get("url") != url or \
            not isinstance(record.get("access_token"), str) or not isinstance(record.get("client_id"), str):
        raise ValueError(f"the login sent is not one of {server} at {url}")
    https_url(record.get("token_endpoint"), "token endpoint")
    if record.get("revocation_endpoint"):
        https_url(record["revocation_endpoint"], "revocation endpoint")
    return record
