#!/usr/bin/env python3
"""Remote MCP servers: hosted on the internet (ElevenLabs' https://api.elevenlabs.io/v1/mcp), reached by the relay
from this host - mcp_http.py --remote for each connection, behind the gateway with your MCP rules, the call records
and the questions - never from an agent's sandbox, which needs no network for it. With an OAuth login (mcp_oauth.py)
the relay sends its access token to that server alone; the agent, its sandbox and any container never see a token.

  sandbox-ai mcp add NAME --url https://HOST/PATH [--sse] [--oauth-client-id ID] [--oauth-scope SCOPE] [--no-login]
  sandbox-ai mcp add NAME --url https://HOST/PATH --api-key [--api-key-header NAME]   one that takes an API key
  sandbox-ai mcp add elevenlabs              a ready preset (REMOTE_PRESETS)
  sandbox-ai mcp login NAME [--paste] [--scope SCOPE] [--client-id ID] [--host HOST]
  sandbox-ai mcp logout NAME [--host HOST]

A definition of such a server:
  "remote":   {"url", "transport": "http" | "sse", "login": "oauth" | "none" | "key", "client_id", "scope", "preset",
              "header"} - "key": an API key instead of OAuth (a provider that publishes no OAuth login), asked by
              `mcp login NAME` (never shown) and kept in your secrets (MCP_KEY_NAME); the relay sends it to that
              server alone, as the Bearer token of Authorization or in "header" as it is (X-API-Key)
  "endpoint": the same URL (the relay reaches it from this host: a server reached at its endpoint runs no container,
              has no network of its own and nothing to release)
  "network":  "none" (its relay alone reaches exactly that host and port, over https)

Standard library only."""
import importlib.util
import json
from pathlib import Path
import re
import sys
import threading

HERE = Path(__file__).resolve().parent
LOADING = threading.RLock()
TRANSPORTS = ("http", "sse")
LOGINS = ("oauth", "none", "key")
KEYS = ("url", "transport", "login", "client_id", "scope", "preset", "client_document", "header")
KEY_PREFIX = "MCP_KEY_"  # the secret of a server's API key: MCP_KEY_ and its name in capitals, - as _
KEY_PATTERN = re.compile(r"[\x21-\x7e]{1,512}")  # what a key may hold: visible ASCII, no blank (mcp_http.TOKEN_PATTERN)
CLIENT_ID = re.compile(r"[\x21-\x7e]{1,500}")
SCOPE = re.compile(r"[\x21\x23-\x5b\x5d-\x7e]+(?: [\x21\x23-\x5b\x5d-\x7e]+)*")  # RFC 6749 scope-tokens
REMOTE_PRESETS = {
    # Its scope: the least its speech tools need (text to speech - which ElevenLabs' hosted MCP names for speech,
    # transcription, sound effects and music -, voices, and the account's own read: its voices, credits), not the 17
    # its resource metadata lists - ElevenLabs refuses a client that asks for its workspace scopes (workspace_members_*,
    # group_members_manage: "Client not allowed to request scopes"). Wider: sandbox-ai mcp login elevenlabs --scope
    # 'text_to_speech voice_generation user_read convai_read convai_write ...' (kept for the next login).
    "elevenlabs": {"url": "https://api.elevenlabs.io/v1/mcp", "transport": "http", "login": "oauth",
                   "scope": "text_to_speech voice_generation user_read",
                   "description": "ElevenLabs (hosted MCP server: text to speech, voices, agents, audio) - your "
                                  "ElevenLabs account, logged in with OAuth"},
}

_oauth = None
_http = None


def oauth_module():
    """mcp_oauth.py, loaded once."""
    global _oauth
    with LOADING:
        if _oauth is None:
            spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_oauth", HERE / "mcp_oauth.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _oauth = loaded
    return _oauth


def http_module():
    return oauth_module().http_module()


def is_remote(definition):
    return isinstance(definition, dict) and isinstance(definition.get("remote"), dict)


def needs_login(definition):
    """An OAuth login (its tokens: mcp_oauth.py)."""
    return is_remote(definition) and definition["remote"].get("login", "oauth") == "oauth"


def needs_key(definition):
    """An API key instead of an OAuth login (login "key": dead-end round R30)."""
    return is_remote(definition) and definition["remote"].get("login") == "key"


def key_secret(name):
    """The secret that holds server NAME's API key."""
    return KEY_PREFIX + re.sub(r"[^A-Za-z0-9]", "_", name).upper()


def key_value(name, ask=False):
    """Server NAME's API key from your secrets, or None. ValueError when the secrets are locked (ASK: their password
    asked on a terminal first)."""
    try:
        return oauth_module().secret_store().get(key_secret(name), ask=ask) or None
    except (OSError, ValueError) as exc:
        raise ValueError(f"the API key of {name} cannot be read: {exc}") from None


def save_key(name, key):
    """KEY kept as server NAME's API key (the keyring, or the encrypted files); True when kept encrypted."""
    key = str(key or "").strip()
    if not KEY_PATTERN.fullmatch(key):
        raise ValueError("an API key is 1-512 visible characters without blanks")
    backend = oauth_module().secret_store().store()
    if backend.name == "file":
        return backend.set(key_secret(name), key)
    backend.set(key_secret(name), key)
    return True


def forget_key(name):
    S = oauth_module().secret_store()
    backend = S.store()
    found = backend.delete(key_secret(name))
    if backend.name != "file":
        found = S.FileStore().delete(key_secret(name)) or found
    return bool(found)


def key_host(definition):
    """(host, port) a remote server's API key goes to (its URL's), or None when DEFINITION is no remote server."""
    if not is_remote(definition) or not isinstance(definition["remote"].get("url"), str):
        return None
    try:
        host, port, _path = http_module().checked_remote_url(definition["remote"]["url"])
    except ValueError:
        return None
    return str(host).lower().rstrip("."), port


def key_left_behind(name, old, new):
    """What becomes of server NAME's kept API key when its definition OLD is written as NEW: None when nothing (no key
    kept, or NEW sends it to the host OLD sent it to), else it is deleted - the key is kept for the server's name
    alone, never for a host, and NEW's relay would send it to another (review 0.2.92 mcp r3: `mcp add NAME --url`
    again, `mcp import --replace`) - and that is said. ValueError when it cannot be deleted (nothing is written)."""
    before = key_host(old)
    if before is None or key_host(new) == before:
        return None
    try:
        if key_value(name) is None:
            return None
        forget_key(name)
    except (OSError, ValueError) as exc:
        raise ValueError(f"MCP server {name}: the API key kept for {before[0]} could not be deleted ({exc}); it is "
                         f"never sent to another host: sandbox-ai mcp logout {name} first") from None
    after = key_host(new)
    if after is None:
        return f"sandbox-ai mcp: {name}: its API key for {before[0]} is deleted (it is no remote server now)"
    return (f"sandbox-ai mcp: {name}: its API key for {before[0]} is deleted (never sent to another host): keep its "
            f"key for {after[0]} - sandbox-ai mcp login {name}")


def checked_header(value, where):
    if not (isinstance(value, str) and http_module().HEADER_NAME.fullmatch(value)
            and value.lower() not in http_module().OWN_HEADERS):
        raise ValueError(f"{where}: remote header must be an HTTP field name of its own (X-API-Key), not "
                         f"{str(value)[:60]!r}")
    return value


def checked(definition, where):
    """DEFINITION of a remote server checked (ValueError names WHERE): its "remote", the same URL as its endpoint, no
    image, no folders, variables, network or limits of a container."""
    remote = definition.get("remote")
    if not isinstance(remote, dict) or set(remote) - set(KEYS) or not isinstance(remote.get("url"), str):
        raise ValueError(f"{where}: remote is {{url, transport, login, client_id, scope, preset, client_document, "
                         "header}")
    try:
        http_module().checked_remote_url(remote["url"])
    except ValueError as exc:
        raise ValueError(f"{where}: {exc}") from None
    if definition.get("endpoint") != remote["url"]:
        raise ValueError(f"{where}: a remote server's endpoint is its remote url")
    if remote.get("transport", "http") not in TRANSPORTS or remote.get("login", "oauth") not in LOGINS:
        raise ValueError(f"{where}: remote transport is http or sse, login oauth, key or none")
    if "header" in remote:
        if remote.get("login") != "key":
            raise ValueError(f"{where}: remote header is for an API key (login key)")
        checked_header(remote["header"], where)
    if "client_id" in remote and not (isinstance(remote["client_id"], str) and CLIENT_ID.fullmatch(remote["client_id"])):
        raise ValueError(f"{where}: remote client_id must be visible ASCII")
    if "scope" in remote and not (isinstance(remote["scope"], str) and len(remote["scope"]) <= 2000
                                  and SCOPE.fullmatch(remote["scope"])):
        raise ValueError(f"{where}: remote scope must be OAuth scopes separated by single blanks")
    if "client_document" in remote:
        try:
            oauth_module().https_url(remote["client_document"], "client document")
        except ValueError:
            raise ValueError(f"{where}: remote client_document must be an https URL") from None
    if "preset" in remote and remote["preset"] not in REMOTE_PRESETS:
        raise ValueError(f"{where}: remote preset must be one of {', '.join(REMOTE_PRESETS)}")
    for key in ("image", "rootfs", "mounts", "env", "env_optional", "env_values", "env_secrets", "vpn", "hosts",
                "allow_private", "allow_tcp", "allow_hosts", "endpoint_token", "endpoint_entry", "burp", "pid1",
                "tmp_exec", "built", "ssh_key"):
        if key in definition:
            raise ValueError(f"{where}: a remote server runs no container here: no {key}")
    if definition.get("network", "none") != "none":
        raise ValueError(f"{where}: a remote server has no network of its own (its relay reaches its URL)")
    return definition


def shaped(url, transport="http", login="oauth", client_id=None, scope=None, preset=None, description=None,
           client_document=None, header=None):
    """The definition of a remote server at URL (checked)."""
    remote = {"url": url, "transport": transport, "login": login}
    if header:
        remote["header"] = header
    if client_id:
        remote["client_id"] = client_id
    if client_document:
        remote["client_document"] = client_document
    if scope:
        remote["scope"] = " ".join(scope.split())
    if preset:
        remote["preset"] = preset
    definition = {"remote": remote, "endpoint": url, "network": "none",
                  "description": description or f"remote MCP server at {url}"}
    return checked(definition, "the remote server")


def label(definition):
    """How `mcp list` and the app name it: "remote https://... (OAuth login)"."""
    remote = definition["remote"]
    return (f"remote {remote['url']}" + (" (HTTP+SSE)" if remote.get("transport") == "sse" else "")
            + (", OAuth login" if remote.get("login", "oauth") == "oauth" else
               f", API key ({remote['header'] if remote.get('header') else 'Bearer'})" if remote.get("login") == "key"
               else ""))


def network_text(definition):
    parts = http_module().checked_remote_url(definition["remote"]["url"])
    where = "podman machine's VM on this Mac" if sys.platform == "darwin" else "this host"
    return (f"none of its own (the relay reaches exactly {parts[0]}:{parts[1]} over https from {where}; no agent's "
            "sandbox does)")


def relay_command(definition, python, here):
    """The relay's command for each connection (mcp_http.py --remote [--sse] URL)."""
    remote = definition["remote"]
    return [python, "-I", str(here / "mcp_http.py"), "--remote", *(["--sse"] if remote.get("transport") == "sse"
                                                                    else []), remote["url"]]


def login_status(name, definition):
    """{"logged_in": ...} of server NAME's login (mcp_oauth.status), {"logged_in": None, "needed": False} when it
    needs none."""
    if needs_key(definition):
        try:
            return {"logged_in": key_value(name) is not None, "needed": True, "kind": "key"}
        except ValueError as exc:
            return {"logged_in": None, "needed": True, "kind": "key", "locked": True, "problem": str(exc)[:300]}
    if not needs_login(definition):
        return {"logged_in": None, "needed": False}
    try:
        return {**oauth_module().status(name, definition["remote"]["url"]), "needed": True}
    except Exception as exc:  # noqa: BLE001 - a listing is never refused for it
        return {"logged_in": None, "needed": True, "problem": str(exc)[:300]}


def login_fix(name, fixes, definition=None):
    """The fix that logs in to server NAME (fixes.py): the human's browser, a terminal's command - or its API key,
    typed in that terminal (never shown)."""
    if needs_key(definition or {}):
        return fixes.fix("login", f"mcp-{name}", f"MCP server {name} needs its API key",
                         "type it in this terminal (never shown)", [["sandbox-ai", "mcp", "login", name]],
                         duration="seconds", security="your key at the provider: it stays in sandbox-ai's secrets "
                         "on this host, only its relay sends it - to that server alone", network=False, terminal=True)
    return fixes.fix("login", f"mcp-{name}", f"MCP server {name} needs your login at its provider",
                     "log in in your browser", [["sandbox-ai", "mcp", "login", name]], duration="a minute",
                     security="your account at the provider: the tokens stay in sandbox-ai's secrets on this host, "
                              "only its relay sends them - to that server alone",
                     network=False, terminal=True)


def start_problem(name, definition):
    """What a start lacks for server NAME, or None: its login (none, or one that cannot be read) or API key."""
    if not (needs_login(definition) or needs_key(definition)):
        return None
    info = login_status(name, definition)
    if info.get("logged_in"):
        return None
    if info.get("locked"):
        return (f"MCP server {name}: its login cannot be read - sandbox-ai's secrets are locked: sandbox-ai secrets "
                "unlock")
    if needs_key(definition):
        return f"MCP server {name} needs its API key: sandbox-ai mcp login {name}"
    return f"MCP server {name} needs your login at its provider: sandbox-ai mcp login {name}"


# --- the commands -------------------------------------------------------------------------------------------------------

def login_options(definition, a=None):
    remote = definition["remote"]
    options = {key: remote[key] for key in ("client_id", "scope") if remote.get(key)}
    if remote.get("client_document"):
        options["client_metadata"] = remote["client_document"]
    if a is not None:
        if getattr(a, "client_id", None):
            options["client_id"] = a.client_id
        if getattr(a, "scope", None):
            options["scope"] = " ".join(a.scope.split())
    return options


def hosts_module():
    spec = importlib.util.spec_from_file_location("sandbox_ai_hosts_for_remote_mcp", HERE / "hosts.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def client_asked(login, options, out=print, read=None):
    """LOGIN() - and where the provider takes neither client documents nor registrations (the refusal coded
    CLIENT_NEEDED), on a terminal (READ, else standard input when it is one) the human's client id there asked right
    here and the login done again with it, in OPTIONS (kept with the login's other choices). An empty answer, or nobody
    to ask: the refusal, naming `mcp login NAME --client-id ID` (dead-end round R01)."""
    O = oauth_module()
    try:
        return login()
    except ValueError as exc:
        if getattr(exc, "code", None) != O.CLIENT_NEEDED or options.get("client_id") or (
                read is None and not sys.stdin.isatty()):
            raise
        out(f"sandbox-ai mcp: {exc.why}: register a client there (redirect "
            f"{O.redirect_uri(O.CALLBACK_PORT)}), then give its id here")
        answer = (read or input)(f"Your client id at {exc.issuer or 'the provider'} (empty: cancel): ").strip()
        if not answer or any(ch.isspace() for ch in answer) or len(answer) > 512:
            raise
        options["client_id"] = answer
        return login()


NOT_REMOTE = "is no remote server"
ANSWERING = (400, 405, 406)  # (an MCP endpoint that answers a plain POST with these is there - not a wrong URL)


def no_login_asked(name, url, exc, out=print, read=None):
    """The login of server NAME at URL refused because URL answers without one (EXC coded NO_LOGIN, its HTTP
    status): on a terminal (READ, else standard input when it is one) what fits asked right there - ("none", None):
    it answers (2xx, ANSWERING), so it needs no login, kept so after a yes; ("url", NEW): another status (404: not
    found) - its right URL, typed here. None: nobody to ask, declined, or no answer (dead-end round R20: the start
    said "needs your login", the login "nothing to log in to", and the definition had no way to say otherwise)."""
    if read is None and not sys.stdin.isatty():
        return None
    status = getattr(exc, "status", None)
    asked = read or (lambda prompt: (print(prompt, end="", file=sys.stderr, flush=True), input())[1])
    try:
        if isinstance(status, int) and (200 <= status < 300 or status in ANSWERING):
            answer = asked(f"agent-sandbox: {url} answers without a login (HTTP {status}): keep {name} as a server "
                           "that needs none? [Y/n] ").strip().lower()
            return ("none", None) if answer in ("", "y", "yes", "j", "ja") else None
        new = asked(f"agent-sandbox: {url} answers HTTP {status or '?'} - is it the URL of {name}'s MCP endpoint? "
                    "Its right https URL (empty: cancel): ").strip()
    except EOFError:
        return None
    if not new or new == url:
        return None
    http_module().checked_remote_url(new)
    return "url", new


def typed_key(prompt, read=None):
    """A key typed on a terminal, never shown (getpass), or the first line of standard input when it is no terminal
    (a pipe); READ(prompt) instead (a test). None: nothing typed, or nobody there."""
    try:
        if read is not None:
            text = read(prompt)
        elif sys.stdin.isatty():
            import getpass
            text = getpass.getpass(prompt, stream=sys.stderr)
        else:
            text = sys.stdin.readline(600)
    except (EOFError, KeyboardInterrupt, OSError):
        return None
    return str(text or "").strip() or None


def key_needed_asked(name, url, exc, read=None):
    """The login of server NAME at URL refused because URL wants a login but publishes no OAuth (EXC coded
    mcp_oauth.KEY_NEEDED, its HTTP status): on a terminal (READ, else standard input when it is one) its API key asked
    right there - never shown - and the header it goes in. (key, header or None); None: nobody to ask, or no key
    given (dead-end round R30: "a login of the MCP authorization spec is not possible there", and no other way)."""
    if read is None and not sys.stdin.isatty():
        return None
    status = getattr(exc, "status", None) or 401
    key = typed_key(f"agent-sandbox: {url} wants a login (HTTP {status}) but offers no OAuth login - its API key, if "
                    f"it takes one (never shown; empty: cancel): ", read)
    if key is None:
        return None
    if not KEY_PATTERN.fullmatch(key):
        raise ValueError("an API key is 1-512 visible characters without blanks: nothing kept")
    asked = read or (lambda prompt: (print(prompt, end="", file=sys.stderr, flush=True), input())[1])
    try:
        header = str(asked("agent-sandbox: the header it is sent in (empty: Authorization: Bearer KEY; else its name, "
                           "such as X-API-Key): ") or "").strip() or None
    except EOFError:
        header = None
    if header is not None:
        checked_header(header, f"MCP server {name}")
    return key, header


def with_key(definition, header=None):
    """DEFINITION (a remote server's) with an API key instead of its login (in HEADER, else Authorization: Bearer),
    checked."""
    remote = {key: value for key, value in definition["remote"].items()
              if key not in ("client_id", "scope", "client_document", "header")}
    remote["login"] = "key"
    if header:
        remote["header"] = header
    return checked({**definition, "remote": remote}, "the remote server")


def key_login(a, definition, out=print, read=None):
    """`mcp login NAME` of a server with an API key: --plan (what a login on another host needs), --import (the key
    sent on standard input, kept here), else the key typed on this terminal (never shown) and kept."""
    if a.plan:
        out(json.dumps({"url": definition["remote"]["url"], "options": {}, "login": "key"}))
        return 0
    key = sys.stdin.readline(600).strip() if a.import_ else typed_key(
        f"agent-sandbox: the API key of {a.name} at {definition['remote']['url']} (never shown; empty: cancel): ", read)
    if not key:
        raise ValueError(f"no API key of {a.name} was given: nothing kept")
    encrypted = save_key(a.name, key)
    out(f"sandbox-ai mcp: the API key of {a.name} is kept" + (" here" if a.import_ else "")
        + ("" if encrypted else " - in a plain file: sandbox-ai secrets password set encrypts it"))
    return 0


def changed_remote(definition, kind, value):
    """DEFINITION (a remote server's) with no login (KIND "none") or the URL VALUE (KIND "url"), checked."""
    remote = dict(definition["remote"])
    if kind == "none":
        remote["login"] = "none"
        return checked({**definition, "remote": remote}, "the remote server")
    remote["url"] = value
    return checked({**definition, "remote": remote, "endpoint": value,
                    **({"description": f"remote MCP server at {value}"}
                       if definition.get("description") == f"remote MCP server at {definition['remote']['url']}"
                       else {})}, "the remote server")


def login_main(a, definitions, write_definition, out=print, opener=None, read=None, hosts=None, added=None):
    """`mcp login NAME`: the login in the human's browser, kept in this host's secrets - or (--host HOST) the login
    here, kept on HOST (its definition read there, the record sent on standard input). --plan: what a login of NAME
    needs, as JSON (for --host); --import: a record from standard input, kept here. A NAME that is not added (here,
    or on HOST): ADDED(NAME, HOST, read=, hosts=, out=) adds it after one question - a preset as it is, another one with the URL asked -
    and the login goes on (its definition here; True there); None: nobody asked, or declined (dead-end round R20:
    "sandbox-ai mcp add NAME --url URL adds one")."""
    O = oauth_module()
    if a.host:
        H = hosts or hosts_module()
        status, text, err = run_there(H, a.host, ["mcp", "login", a.name, "--plan"], timeout=60)
        if status != 0 and NOT_REMOTE in (err or text) and "not added" in (err or text) and added is not None \
                and added(a.name, a.host, read=read, hosts=H, out=out):
            status, text, err = H.run(a.host, ["mcp", "login", a.name, "--plan"], timeout=60)
        if status != 0:
            raise ValueError(f"{a.host}: {(err or text).strip()[-400:] or f'exit status {status}'}")
        plan = json.loads(text)
        if plan.get("login") == "key":  # (its API key typed here, kept there)
            return key_sent(a, H, typed_key(f"agent-sandbox: the API key of {a.name} at {plan['url']} on {a.host} "
                                            "(never shown; empty: cancel): ", read), out)
        options = {**plan.get("options", {}), **login_options({"remote": {}}, a)}
        for _ in range(3):
            try:
                record = client_asked(lambda: O.login(a.name, plan["url"], options, out=out,
                                                      opener=opener or O.open_browser, paste=a.paste, read=read),
                                      options, out, read)
                break
            except ValueError as exc:
                if getattr(exc, "code", None) == O.KEY_NEEDED:  # (no OAuth there: its API key, asked here)
                    found = key_needed_asked(a.name, plan["url"], exc, read)
                    if found is None:
                        raise
                    status, text, err = H.run(a.host, ["mcp", "add", a.name, "--url", plan["url"], "--api-key",
                                                       *(["--api-key-header", found[1]] if found[1] else [])],
                                              timeout=120)
                    if status != 0:
                        raise ValueError(f"{a.host}: {(err or text).strip()[-400:] or f'exit status {status}'}") \
                            from None
                    return key_sent(a, H, found[0], out)
                answer = no_login_asked(a.name, plan["url"], exc, out, read) \
                    if getattr(exc, "code", None) == O.NO_LOGIN else None
                if answer is None:
                    raise
                # (that host's definition, as mcp add writes it there)
                url = plan["url"] if answer[0] == "none" else answer[1]
                status, text, err = H.run(a.host, ["mcp", "add", a.name, "--url", url,
                                                   *(["--no-login"] if answer[0] == "none" else [])], timeout=120)
                if status != 0:
                    raise ValueError(f"{a.host}: {(err or text).strip()[-400:] or f'exit status {status}'}") from None
                if answer[0] == "none":
                    out(f"sandbox-ai mcp: {a.name} needs no login on {a.host} now: its starts reach it without one")
                    return 0
                plan["url"] = url
        else:
            raise ValueError(f"no login of {a.name}: its URL was changed three times")
        # (the client id and scope chosen here - given, or asked right here - kept there for its next login, as a
        # login on that host keeps them: dead-end round R20)
        kept = [word for key, flag in (("client_id", "--client-id"), ("scope", "--scope"))
                if options.get(key) and options[key] != plan.get("options", {}).get(key)
                for word in (flag, options[key])]
        status, text, err = H.run(a.host, ["mcp", "login", a.name, "--import", *kept], input=json.dumps(record),
                                  timeout=60)
        if status != 0:
            raise ValueError(f"{a.host}: the login was not kept there: {(err or text).strip()[-400:]}")
        out(f"sandbox-ai mcp: {a.name} logged in on {a.host} (its secrets keep the tokens)")
        return 0
    definition = definitions.get(a.name)
    if definition is None and not (a.plan or a.import_) and added is not None:
        found = added(a.name, None, read=read, out=out)
        definition = found if isinstance(found, dict) else None
    if definition is None:
        raise ValueError(f"MCP server {a.name} {NOT_REMOTE} - it is not added here (sandbox-ai mcp add {a.name}"
                         + ("" if a.name in REMOTE_PRESETS else " --url URL") + " adds it)")
    if not is_remote(definition):
        raise ValueError(f"MCP server {a.name} {NOT_REMOTE} (sandbox-ai mcp add NAME --url URL adds one)")
    if needs_key(definition):
        return key_login(a, definition, out, read)
    # (one added with --no-login whose server wants a login now: the login tried as for any - its OAuth, else its API
    # key asked, kept with it; before, "needs no login" and nothing else - dead-end round R30)
    was_none = not needs_login(definition)
    if was_none:
        definition = checked({**definition, "remote": {**definition["remote"], "login": "oauth"}}, a.name)
    url = definition["remote"]["url"]
    if a.plan:
        out(json.dumps({"url": url, "options": login_options(definition)}))
        return 0
    if a.import_:
        record = O.checked_record(sys.stdin.read(O.RECORD_LIMIT + 2).strip(), a.name, url)
        O.save(a.name, record)
        options = login_options(definition, a)
        changed = {key: options[key] for key in ("client_id", "scope") if options.get(key)
                   and options[key] != definition["remote"].get(key)}
        if changed or was_none:  # (chosen where the login ran: its next login here takes them too)
            write_definition(a.name, checked({**definition, "remote": {**definition["remote"], **changed}}, a.name))
        out(f"sandbox-ai mcp: the login of {a.name} is kept here")
        return 0
    options = login_options(definition, a)
    for _ in range(3):
        try:
            record = client_asked(lambda: O.login(a.name, url, options, out=out, opener=opener or O.open_browser,
                                                  paste=a.paste, read=read), options, out, read)
            break
        except ValueError as exc:
            if getattr(exc, "code", None) == O.KEY_NEEDED:  # (no OAuth there: its API key, asked right here)
                found = key_needed_asked(a.name, url, exc, read)
                if found is None:
                    raise
                definition = with_key(definition, found[1])
                encrypted = save_key(a.name, found[0])
                write_definition(a.name, definition)
                out(f"sandbox-ai mcp: {a.name} takes an API key: kept, its starts send it ({label(definition)})"
                    + ("" if encrypted else " - in a plain file: sandbox-ai secrets password set encrypts it"))
                return 0
            answer = no_login_asked(a.name, url, exc, out, read) if getattr(exc, "code", None) == O.NO_LOGIN else None
            if answer is None:
                raise
            definition = changed_remote(definition, *answer)
            if answer[0] == "none" and was_none:
                out(f"sandbox-ai mcp: {a.name} needs no login: its starts reach it without one")
                return 0
            write_definition(a.name, definition)
            if answer[0] == "none":
                out(f"sandbox-ai mcp: {a.name} needs no login now: its starts reach it without one")
                return 0
            url = definition["remote"]["url"]
            out(f"sandbox-ai mcp: {a.name} is at {url} now")
    else:
        raise ValueError(f"no login of {a.name}: its URL was changed three times")
    encrypted = O.save(a.name, record)
    changed = {key: options[key] for key in ("client_id", "scope") if options.get(key)
               and options[key] != definition["remote"].get(key)}
    if was_none and not changed:  # (it needs its OAuth login from now on)
        write_definition(a.name, definition)
    if changed:  # (the next login takes them too)
        write_definition(a.name, checked({**definition, "remote": {**definition["remote"], **changed}}, a.name))
    out(f"sandbox-ai mcp: {a.name} logged in ({O.status_text(O.status(a.name, url))})"
        + ("" if encrypted else " - kept in a plain file: sandbox-ai secrets password set encrypts it"))
    return 0


def run_there(hosts, name, args, **kwargs):
    """HOSTS' run of ARGS on host NAME with the connection's fix (run_reached: the key, a changed host key, the
    install asked once on a terminal and the command run again) - a stand-in without run_reached runs it plainly."""
    run = getattr(hosts, "run_reached", None) or getattr(hosts, "run")
    return run(name, args, **kwargs)


def key_sent(a, hosts, key, out=print):
    """KEY (typed here) kept as the API key of server A.NAME on host A.HOST (its `mcp login --import`, the key on
    standard input - never an argument)."""
    if not key:
        raise ValueError(f"no API key of {a.name} was given: nothing kept on {a.host}")
    if not KEY_PATTERN.fullmatch(key):
        raise ValueError("an API key is 1-512 visible characters without blanks: nothing kept")
    status, text, err = run_there(hosts, a.host, ["mcp", "login", a.name, "--import"], input=key + "\n", timeout=60)
    if status != 0:
        raise ValueError(f"{a.host}: the API key was not kept there: {(err or text).strip()[-400:]}")
    out(f"sandbox-ai mcp: the API key of {a.name} is kept on {a.host}")
    return 0


def logout_main(a, definitions, out=print, hosts=None):
    if a.host:
        H = hosts or hosts_module()
        status, text, err = run_there(H, a.host, ["mcp", "logout", a.name], timeout=60)
        out(shown_text((text or err).strip()))  # (that host's words: escaped, never its escape sequences)
        return status
    definition = definitions.get(a.name)
    if definition is not None and not is_remote(definition):
        raise ValueError(f"MCP server {a.name} is no remote server: it has no login")
    if definition is not None and needs_key(definition):
        out(f"sandbox-ai mcp: {a.name}: " + ("its API key is deleted here" if forget_key(a.name) else
                                              "it had no API key here"))
        return 0
    out(f"sandbox-ai mcp: {oauth_module().logout(a.name)}")
    return 0


def add_parser_options(added):
    """`mcp add`'s options of a remote server."""
    added.add_argument("--url", metavar="URL",
                       help="A remote MCP server hosted on the internet: its https URL (https://api.elevenlabs.io/"
                            "v1/mcp). NAME is then its name here. The relay reaches it from this host, never an "
                            "agent's sandbox; its OAuth login (sandbox-ai mcp login NAME) stays in your secrets")
    added.add_argument("--sse", action="store_true", help="With --url: the older HTTP+SSE transport (2024-11-05)")
    added.add_argument("--no-login", action="store_true", help="With --url: the server needs no login")
    added.add_argument("--api-key", action="store_true",
                       help="With --url: the server takes an API key instead of OAuth (asked by sandbox-ai mcp login "
                            "NAME, never shown, kept in your secrets; the relay sends it as Authorization: Bearer KEY)")
    added.add_argument("--api-key-header", metavar="NAME",
                       help="With --api-key: the header the key is sent in as it is (X-API-Key) instead")
    added.add_argument("--oauth-client-id", metavar="ID",
                       help="With --url: the OAuth client id you registered at the provider (where it offers "
                            "neither client documents nor registrations; redirect http://127.0.0.1:47821/callback)")
    added.add_argument("--oauth-scope", metavar="SCOPE",
                       help="With --url: the OAuth scopes to ask for, separated by blanks (default: what the server "
                            "names - every scope it lists; a preset: its own few); fewer scopes, less of your account")
    added.add_argument("--oauth-client-document", metavar="URL",
                       help="With --url: the https URL of an OAuth client metadata document of yours, as the client id "
                            "where the provider takes such documents (default: sandbox-ai's own, "
                            "docs/oauth/mcp-client.json of the MCP catalog on GitHub)")


def login_parser(commands):
    login = commands.add_parser("login", help="Log in to a remote MCP server (OAuth, in your browser)",
                                description="Log in to the remote MCP server NAME in your browser (OAuth 2.1 with "
                                            "PKCE): the tokens stay in sandbox-ai's secrets on this host and are "
                                            "renewed by themselves; only the relay sends them, to that server alone. "
                                            "A server that takes an API key instead (mcp add --api-key, or one "
                                            "that offers no OAuth login: asked right here): its key is typed here, "
                                            "never shown, and kept the same way.")
    login.add_argument("name", metavar="NAME")
    login.add_argument("--paste", action="store_true",
                       help="No browser here (a host over SSH): open the address shown wherever your browser is, then "
                            "paste the address it ends on")
    login.add_argument("--scope", metavar="SCOPE", help="the OAuth scopes to ask for, all of them, separated by blanks (instead of the server's "
                            "own scope; kept for the next login): more to widen it, fewer to narrow it")
    login.add_argument("--client-id", metavar="ID",
                       help="your OAuth client id at the provider (kept for the next login)")
    login.add_argument("-H", "--host", metavar="HOST",
                       help="a host of sandbox-ai hosts: the login runs here, in your browser, and its tokens are kept "
                            "on HOST")
    login.add_argument("--plan", action="store_true", help=argparse_suppress())
    login.add_argument("--import", dest="import_", action="store_true", help=argparse_suppress())
    logout = commands.add_parser("logout", help="Log out of a remote MCP server (its tokens revoked and deleted)")
    logout.add_argument("name", metavar="NAME")
    logout.add_argument("-H", "--host", metavar="HOST", help="a host of sandbox-ai hosts: log out there")


def shown_text(text):
    """TEXT safe for a terminal (mcp.shown_text): control, bidi and other non-printable characters escaped."""
    return "".join(c if c in "\n\t" or c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256
                   else f"\\u{ord(c):04x}" for c in str(text))


def argparse_suppress():
    import argparse
    return argparse.SUPPRESS
