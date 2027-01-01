#!/usr/bin/env python3
"""Claude Code's long-lived OAuth token (`claude setup-token`) as a Claude login of sandbox-ai's.

  sandbox-ai login claude --setup-token [--from-secret NAME] [--host HOST]   keep it (asked hidden, or from a secret)
  sandbox-ai login claude --setup-token --logout                             forget it
  sandbox-ai claude --auth-setup-token ...                                   a start that uses it
  sandbox-ai login give RUN claude --setup-token [--restart]                 a session (running or stopped) uses it

What Claude Code does with such a token - checked on 2026-12-29 against Claude Code 2.1.358 (its binary on the wire,
with a test server as ANTHROPIC_BASE_URL) and its documentation (code.claude.com/docs/en/authentication, env-vars,
settings):

  precedence   CLAUDE_CODE_OAUTH_TOKEN is item 5 of Claude Code's authentication order: only the cloud providers,
               ANTHROPIC_AUTH_TOKEN, ANTHROPIC_API_KEY and an apiKeyHelper come before it, and it wins over the
               subscription login of /login, ~/.claude/.credentials.json (item 7). With the variable set the login
               file is not used at all; without it a token kept somewhere (a secret of sandbox-ai's) changes nothing:
               `sandbox-ai secrets set` alone gives no sandbox the new token - it keeps the login it has.
  on the wire  it is sent as "Authorization: Bearer TOKEN" with "anthropic-beta: ...,oauth-2025-04-20,..." to
               api.anthropic.com; its form is not checked before it is sent (a placeholder went out as it was). So
               the connection proxy puts the token in, as for --api-key: the sandbox and the agent see only a
               placeholder (API_KEY_PLACEHOLDER), the token never enters the sandbox.
  while it runs the variable is read from the environment Claude Code was started with, and from the "env" of a
               settings file - user or managed settings (project and local settings cannot set it), which Claude
               Code watches: a changed value applies at its next request, without a restart (seen live with a
               settings file); a value there wins over the environment it was started with; a variable removed from
               the file is not unset in the running process (the docs), an empty value is as none (the login file
               again). sandbox-ai writes it into the session's managed settings (/etc/claude-code, read-only to the
               agent): a running Claude Code is switched to the token at once; switched back to a login file, the
               value is made empty and the agent is started again to be sure (kits restart-agent: its conversation
               continues).

The token is kept in sandbox-ai's login store beside the agents' logins (auth/claude-setup-token/token.json, 0600, in
a folder of its own: `login claude` and its --logout leave it), never printed, logged or put on a command line; it
is named by its fingerprint, the first 8 hex characters of its SHA-256. It lasts about a year from its making
(Claude's own figure) and is for inference only: no Remote Control, no claude.ai connectors. Standard library only.
"""
import calendar
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import time

HERE = Path(__file__).resolve().parent
STORE = "claude-setup-token"         # the folder in sandbox-ai's login store (launcher.auth_store)
FILE = "token.json"
LIMIT = 1 << 14                      # bytes of the stored file read
HOST = "api.anthropic.com"           # where Claude Code sends it (the proxy puts it in for this host only)
ENV = "CLAUDE_CODE_OAUTH_TOKEN"
# Claude Code takes these before the token (its authentication order): a start that gives one of them never uses it.
RIVALS = ("ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY")
KEY_NAME = "CLAUDE_SETUP_TOKEN_{fingerprint}"   # the proxy entry's name: its placeholder names the token's fingerprint
PLACEHOLDER = "sandbox-ai-api-key-placeholder-" + KEY_NAME  # (launcher.API_KEY_PLACEHOLDER: the proxy checks it)
PLACEHOLDER_RE = re.compile(r"sandbox-ai-api-key-placeholder-CLAUDE_SETUP_TOKEN_(?P<fingerprint>[0-9a-f]{8})")
MANAGED = ("claude-code", "managed-settings.json")   # in the session directory: /etc/claude-code in the sandbox
OPTION = "--auth-setup-token"
YEAR = 365 * 86400

_launcher = None


def launcher():
    """agent_sandbox.py, once (the launcher gives itself when it loads this module)."""
    global _launcher
    if _launcher is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("sandbox_ai_launcher_for_claude_token", HERE / "agent_sandbox.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _launcher = loaded
    return _launcher


def check(text):
    """The token TEXT (one line, its blanks around it dropped), or ValueError saying what it is not - never the
    value. An API key (sk-ant-api...) is refused with its own way."""
    token = str(text or "").strip()
    if not token:
        raise ValueError("no token was given (claude setup-token prints it after the sign-in in the browser)")
    if token.startswith("sk-ant-api"):
        raise ValueError("this is an API key of the Claude Console, not a setup token: give it as one "
                         "(sandbox-ai secrets set ANTHROPIC_KEY, then --api-key api.anthropic.com=ANTHROPIC_API_KEY="
                         "ANTHROPIC_KEY)")
    if token.startswith("{"):
        raise ValueError("this is a JSON document, not a setup token (a login file: sandbox-ai login claude)")
    if not 16 <= len(token) <= 4096 or any(ord(c) < 33 or ord(c) > 126 for c in token):
        raise ValueError("a setup token is one word of 16-4096 printable characters (no blanks, no line breaks)")
    return token


def fingerprint(token):
    return hashlib.sha256(token.encode()).hexdigest()[:8]


def store_dir(name=None):
    """The setup token's folder of the login store: NAME's (a named login), else the one use_login chose."""
    return Path(launcher().auth_store(STORE, name))


def stored(name=None):
    """{"token", "fingerprint", "stored" (ISO time)} of the central setup token (NAME: that named login's), or None.
    A file that is a link, too large or not of this form is none."""
    path = store_dir(name) / FILE
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return None
    try:
        with os.fdopen(fd, "rb") as stream:
            data = stream.read(LIMIT + 1)
        document = json.loads(data) if len(data) <= LIMIT else None
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(document, dict):
        return None
    try:
        token = check(document.get("token"))
    except ValueError:
        return None
    when = document.get("stored") if isinstance(document.get("stored"), str) else None
    return {"token": token, "fingerprint": fingerprint(token), "stored": when}


def describe(entry):
    """What the setup token ENTRY says about itself, in session_login.describe's form (never the token)."""
    if not entry:
        return None
    ends = None
    with contextlib.suppress(ValueError, TypeError):
        # (timegm: the stamp is UTC - mktime less time.timezone was an hour early in summer time; review 0.2.92 S4)
        made = calendar.timegm(time.strptime(entry["stored"], "%Y-%m-%dT%H:%M:%SZ"))
        ends = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(made + YEAR))
    return {"agent": "claude", "kind": "setup-token",
            "account": {"email": None, "organization": None, "plan": None, "account_id": None, "providers": []},
            "expires": None, "refresh_expires": None, "last_refresh": None, "fingerprint": entry["fingerprint"],
            "identity": None, "stored": entry.get("stored"), "ends_about": ends}


def central(name=None):
    """describe() of the central setup token (NAME: that named login's), or None."""
    return describe(stored(name))


def keep(token):
    """Keep TOKEN (check) as the central setup token: 0600 in a 0700 folder of the login store, replaced whole.
    Returns describe() of it."""
    token = check(token)
    directory, base = store_dir(), Path(launcher().auth_store())
    # Every folder from the login store down to it 0700, never through a link (a named login's too: auth/named/
    # claude-setup-token/NAME - auth review R3: auth/named was made with the umask's mode, its names readable).
    for folder in reversed([directory, *directory.parents]):
        if folder == base or base in folder.parents:
            if folder.is_symlink():
                raise ValueError(f"{folder} is a symlink; refusing to write through it")
            folder.mkdir(mode=0o700, parents=folder == base, exist_ok=True)
            if folder != base:
                os.chmod(folder, 0o700)
    entry = {"version": 1, "token": token, "stored": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    launcher().write_private_file(directory / FILE, json.dumps(entry).encode())
    with contextlib.suppress(Exception):  # noqa: BLE001 - the launcher's log: a fingerprint, never the token
        launcher().LOG.info("login", f"claude setup token {fingerprint(token)} kept")
    return describe({**entry, "fingerprint": fingerprint(token)})


def forget():
    """Forget the central setup token; True when there was one."""
    path = store_dir() / FILE
    if not os.path.lexists(path):
        return False
    path.unlink()
    return True


def placeholder(fp):
    return PLACEHOLDER.format(fingerprint=fp)


def proxy_entry(entry):
    """The connection proxy's api_keys entry of the setup token ENTRY (stored()): its key in place of its
    placeholder, in the Authorization header of HTTPS requests to api.anthropic.com only."""
    name = KEY_NAME.format(fingerprint=entry["fingerprint"])
    return {"host": HOST, "port": 443, "name": name, "placeholder": placeholder(entry["fingerprint"]),
            "key": entry["token"]}


def in_value(value):
    """The fingerprint of the setup token whose placeholder VALUE is (the variable as a sandbox has it), or None."""
    found = PLACEHOLDER_RE.fullmatch(value) if isinstance(value, str) else None
    return found["fingerprint"] if found else None


# --- the options of a start -------------------------------------------------------------------------------------------

def given_variables(options):
    """{variable: (option, its value as saved)} of ENV and RIVALS that the saved OPTIONS give Claude Code: --secret-env
    VAR[=SECRET], --api-key HOST=VAR[=SECRET], --env VAR (the host's own value)."""
    found, index = {}, 0
    options = [str(token) for token in options]
    while index < len(options):
        flag, sep, joined = options[index].partition("=")
        flag = {"-se": "--secret-env", "-ky": "--api-key", "-e": "--env"}.get(flag, flag)
        if flag in ("--secret-env", "--api-key", "--env"):
            value = joined if sep else (options[index + 1] if index + 1 < len(options) else "")
            index += 0 if sep else 1
            if flag == "--api-key":
                variable = value.partition("=")[2].partition("=")[0]
            else:
                variable = value.partition("=")[0]
            if variable in (ENV, *RIVALS):
                found[variable] = (flag, value)
        index += 1
    return found


def uses(options):
    """Whether a start with the saved OPTIONS uses the central setup token (--auth-setup-token, -st)."""
    return any(str(token) in (OPTION, "-st") for token in options)


def secret_of(options):
    """The secret's name a start with OPTIONS gives Claude Code as its token (--secret-env CLAUDE_CODE_OAUTH_TOKEN
    [=SECRET], --api-key HOST=CLAUDE_CODE_OAUTH_TOKEN[=SECRET]), or None."""
    given = given_variables(options).get(ENV)
    if not given or given[0] == "--env":
        return None
    flag, value = given
    rest = value.partition("=")[2] if flag == "--secret-env" else value.partition("=")[2].partition("=")[2]
    return rest or ENV


# --- a session's managed settings (the one place the variable is changed while it runs) ------------------------------

def managed_path(session_dir):
    return Path(session_dir) / MANAGED[0] / MANAGED[1]


def managed_env(session_dir):
    """The "env" of the session's managed settings ({} when there are none, or none of this form)."""
    path = managed_path(session_dir)
    try:
        if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
            return {}
        document = json.loads(path.read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    env = document.get("env") if isinstance(document, dict) else None
    return env if isinstance(env, dict) else {}


def set_managed_env(session_dir, values):
    """Set VALUES ({variable: text}) in the "env" of the session's managed settings - written beside the file and
    renamed over it (the folder is mounted read-only into the sandbox: Claude Code sees the new file and reads it
    again). ValueError when the session has no managed settings of Claude Code's."""
    folder = Path(session_dir) / MANAGED[0]
    path = folder / MANAGED[1]
    try:
        if folder.is_symlink() or path.is_symlink() or not path.is_file():
            raise ValueError
        document = json.loads(path.read_text())
        if not isinstance(document, dict) or not isinstance(document.setdefault("env", {}), dict):
            raise ValueError
    except (OSError, ValueError, RecursionError):
        raise ValueError("it has no Claude Code whose settings sandbox-ai keeps (its managed settings)") from None
    document["env"].update(values)
    temporary = folder / f".{MANAGED[1]}.{os.getpid()}.{os.urandom(4).hex()}"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps(document, indent=2) + "\n")
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise


def start_env(a):
    """The managed settings' variables of a start A: with --auth-setup-token the token's placeholder (the proxy puts
    the token in); {} otherwise."""
    if not getattr(a, "auth_setup_token", False) or a.agent != "claude":
        return {}
    entry = stored()
    return {ENV: placeholder(entry["fingerprint"])} if entry else {}


def start_keys(a):
    """proxy.json's api_keys entries of a start A (--auth-setup-token): the central token, for api.anthropic.com."""
    if not getattr(a, "auth_setup_token", False) or a.agent != "claude":
        return []
    entry = stored()
    if not entry:
        return []
    import sys
    log = sys.modules.get("sandbox_ai_launchlog")  # (the launcher's log redacts it, as a secret read is)
    if log is not None:
        with contextlib.suppress(Exception):  # noqa: BLE001 - redaction is best effort; nothing logs it anyway
            log.secret(entry["token"])
    return [proxy_entry(entry)]


def check_start(a):
    """--auth-setup-token of the start A: Claude Code's own start, the connection proxy that puts the token in,
    api.anthropic.com opened by it, no variable Claude Code would take first, a central token kept."""
    if not getattr(a, "auth_setup_token", False):
        return
    # (each refusal with its ways on as fixes of the plan - the start without the option that is in the way, or
    # without --auth-setup-token -, never only "drop one" to retype: dead-end round R21)
    l = launcher()
    if a.agent != "claude":
        raise l.conflict_ways(a, f"{OPTION}: Claude Code's setup token is for a claude start, not {a.agent}", [OPTION])
    if getattr(a, "llm", None):
        raise l.conflict_ways(a, f"{OPTION} and --llm: with --llm Claude Code talks to that model server, not to "
                                 "Anthropic's API: drop one", ["--llm", OPTION])
    if getattr(a, "no_proxy", False):
        raise l.proxy_ways(a, f"{OPTION} needs the connection proxy (it puts the token in on the wire; the sandbox gets "
                              "a placeholder): drop --no-proxy", OPTION)
    if any(l.host_matches_any(HOST, value) for value in getattr(a, "no_inspect", []) or []):
        error = l.conflict_ways(a, f"{OPTION}: the proxy puts the token only into requests it opens; drop --no-inspect "
                                   f"{HOST}", [OPTION])
        error.fixes.insert(0, l.without_options_fix(a, {"--no-inspect": 1}, error.fixes[0]["missing"],
                                                    error.fixes[0]["choice"], title=f"start without --no-inspect {HOST}"))
        raise error
    givers = [(value.partition("=")[0], "--secret-env") for value in getattr(a, "secret_env", []) or []]
    givers += [(value.partition("=")[2].partition("=")[0], "--api-key") for value in getattr(a, "api_key", []) or []]
    givers += [(value, "--env") for value in getattr(a, "env", []) or []]
    names = [name for name, _ in givers]

    def without_giver(message, name):
        option = next(given for named, given in givers if named == name)
        error = l.conflict_ways(a, message, [OPTION])
        error.fixes.insert(0, l.without_options_fix(a, {option: 1}, error.fixes[0]["missing"],
                                                    error.fixes[0]["choice"], title=f"start without {option} {name}"))
        return error
    if ENV in names:
        raise without_giver(f"{OPTION} gives Claude Code its {ENV}: the {ENV} of --secret-env, --api-key or --env is "
                            "the same variable a second time - drop one", ENV)
    first = [name for name in RIVALS if name in names]
    if first:
        raise without_giver(f"{OPTION}: Claude Code takes {first[0]} before its OAuth token (its authentication "
                            f"order), so the token would never be used: drop the {first[0]} or {OPTION}", first[0])
    if stored() is None:
        raise ValueError(f"{OPTION}: no Claude setup token is kept; keep one with: sandbox-ai login claude "
                         "--setup-token (it asks for the token claude setup-token printed)")


# --- given to a session -----------------------------------------------------------------------------------------------

def net():
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_ai_net_for_claude_token", HERE / "net.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def run_record(run_id, net_module=None):
    """The run record (run.json) of the running RUN_ID, or None."""
    if not run_id:
        return None
    net_module = net_module or net()
    with contextlib.suppress(Exception):  # noqa: BLE001 - not found: the caller says what that means
        return net_module.running().get(run_id)
    return None


def live_refusal(record):
    """Why the running sandbox of RECORD cannot be switched to a setup token while it runs (None: it can)."""
    if not isinstance(record, dict) or not record.get("session_dir"):
        return "its run is not found (has it ended?)"
    if not record.get("proxy"):
        return "it runs without the connection proxy, which puts the token in on the wire"
    version = re.findall(r"\d+", str(record.get("version") or "0"))
    if tuple(int(v) for v in version[:3]) < (0, 1, 92):
        return "it was started by a sandbox-ai older than 0.1.92, whose proxy takes no key during the run"
    if any(launcher().host_matches_any(HOST, value) for value in record.get("no_inspect") or []):
        return f"it was started with --no-inspect {HOST}: its proxy does not open those requests"
    if not managed_path(record["session_dir"]).is_file():
        return "it has no Claude Code whose settings sandbox-ai keeps (its managed settings)"
    return None


def give_live(record, entry, blank=(), net_module=None):
    """Switch the running Claude Code of RECORD to the setup token ENTRY (stored()): the token to its proxy (the
    supervisor's "api-keys", every earlier setup token taken back), then its managed settings' CLAUDE_CODE_OAUTH_TOKEN
    the token's placeholder, and BLANK (the rivals its start gave it) empty - Claude Code takes it at its next
    request."""
    net_module = net_module or net()
    given = proxy_entry(entry)
    with net_module.api_keys_lock(record):
        before = net_module.added_api_keys(record)
        kept = [item for item in before if not str(item.get("name", "")).startswith("CLAUDE_SETUP_TOKEN_")]
        net_module.write_api_keys(record, kept + [given])
    set_managed_env(record["session_dir"], {ENV: given["placeholder"], **{name: "" for name in blank}})


def take_back_live(record, blank=(), net_module=None):
    """The running Claude Code of RECORD back to its login file: CLAUDE_CODE_OAUTH_TOKEN (and BLANK, the rivals its
    start gave it) empty in its managed settings - a value there wins over the environment it was started with - and
    every setup token taken back from its proxy. Its agent is started again after this (the caller), to be sure."""
    net_module = net_module or net()
    set_managed_env(record["session_dir"], {ENV: "", **{name: "" for name in blank}})
    if record.get("proxy") and net_module.api_keys_file(record) is not None:
        with net_module.api_keys_lock(record):
            before = net_module.added_api_keys(record)
            kept = [item for item in before if not str(item.get("name", "")).startswith("CLAUDE_SETUP_TOKEN_")]
            if len(kept) != len(before):
                net_module.write_api_keys(record, kept)


def in_effect(record):
    """What a running sandbox's Claude Code uses now as its managed settings say: ("token", fingerprint) for a setup
    token sandbox-ai gave it, ("file", None) when they make the variable empty (its login file), None when they say
    nothing of it (its start's options decide)."""
    if not isinstance(record, dict) or not record.get("session_dir"):
        return None
    env = managed_env(record["session_dir"])
    if ENV not in env:
        return None
    value = env.get(ENV)
    if value == "":
        return ("file", None)
    return ("token", in_value(value))
