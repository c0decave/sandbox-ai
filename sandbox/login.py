#!/usr/bin/env python3
"""sandbox-ai login: logins for sandboxes, kept apart from the host's own.

  sandbox-ai login claude|codex|opencode|hermes|qwen|pi [--name NAME] [launcher options] [-- login command arguments]
  sandbox-ai login [--status] [AGENT] [--json] [--host HOST | --all-hosts]
  sandbox-ai login --status --sessions [--json] [--host HOST]
  sandbox-ai login claude|codex|opencode|hermes|qwen|pi --logout [--name NAME]
  sandbox-ai login claude --setup-token [--from-secret NAME | --make] [--logout] [--name NAME] [--host HOST]
  sandbox-ai login claude|codex|opencode|hermes|qwen|pi --from-session NAME [--name LOGIN] [--yes] [--replace]
                   [--dry-run] [--expect FINGERPRINT] [--json] [--host HOST]
  sandbox-ai login give RUN [AGENT] [--name LOGIN | --from-session NAME] [--yes] [--restart] [--dry-run]
                   [--expect FINGERPRINT] [--json] [--host HOST]

The agent's own login command runs inside a sandbox with a fresh HOME. Its credential file is
then checked and kept in ~/.local/share/sandbox-ai/auth/AGENT (mode 0600). From then on every
sandbox of that agent gets its login from there instead of from the host, and tokens a sandbox
refreshes go back there. The host's login stays untouched, so host and sandboxes never use up
each other's rotating refresh tokens.

Codex's login is its device sign-in (codex login --device-auth; Hermes' Nous Portal login and Qwen OAuth are device
sign-ins too): on a terminal the page and the one-time code are said again on lines of their own, and with a desktop
here the page is opened in your browser after one key (Enter: yes) - SANDBOX_AI_LOGIN_BROWSER=open opens it without
the question, =no never; over SSH nothing opens there (device_signin.py).

--name NAME keeps (or forgets, or gives) a named login beside the unnamed one ("default"): its own store in
~/.local/share/sandbox-ai/auth/named/AGENT/NAME; a start uses it with --login NAME (also "login" in the project file
and the defaults), and what it refreshes goes back there.
--from-session NAME takes the login a session (sandbox-ai list) has in its HOME as the central login: its account is
shown first (as the file says), then asked (or --yes); a central login of another account needs --replace.
--status (or plain `sandbox-ai login`) shows every login of every agent (or of AGENT) in one table: the central one,
this computer's, the setup token, secrets and variables that hold one, each session's; which one a new start gets,
which are shadowed (login_overview.py). --all-hosts: of every host of sandbox-ai hosts too, asked at once.
--status --sessions shows which login each running or kept session uses (never a token: a fingerprint of it).
give RUN puts the central login of RUN's agent (or, with --from-session NAME, another session's) into the HOME of a
sandbox that runs, as a start does: shown first, then asked (or --yes). Claude Code reads it again by itself; the
other agents are started again inside the sandbox (asked, or --restart: sandbox-ai kits restart-agent RUN).
--setup-token keeps Claude Code's long-lived OAuth token (made with `claude setup-token`; asked hidden on a terminal,
read from standard input otherwise, or taken from the secret --from-secret NAME; --make, or Enter alone at its
question, makes one: `claude setup-token` runs in a sandbox, its sign-in in your browser, and the token it prints is
kept): never shown, named by its
fingerprint. A start uses it with --auth-setup-token, a session with `give RUN claude --setup-token`: Claude Code
then gets only a placeholder, the connection proxy puts the token in on the wire (claude_token.py).
See session_login.py.
"""
import argparse
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading

LOADING = threading.RLock()  # the lazily loaded helper modules below

HERE = Path(__file__).resolve().parent
AGENTS = ("claude", "codex", "opencode", "hermes", "qwen", "pi")
# Not DSH: its DeepSeek account sign-in is its web UI's (OAuth to a server on the sandbox's loopback, in the sandbox's
# own browser); a key goes with --api-key api.deepseek.com=DEEPSEEK_API_KEY.
# The agent's own login command. Codex's device code flow needs no callback to localhost, which
# the browser on the host could not reach inside the sandbox.
# Hermes: the Nous Portal's device login (no callback either; portal.nousresearch.com is Hermes' provider host).
LOGIN_ARGS = {"claude": ["auth", "login"], "codex": ["login", "--device-auth"], "opencode": ["auth", "login"],
              "hermes": ["auth", "add", "nous"],
              # Qwen Code has no login command (qwen auth was removed): started without one, it opens its auth
              # dialog; Qwen OAuth there is a device login (its URL through the login browser). /quit when done.
              "qwen": [],
              # Pi has no login command either: started without one, its terminal UI takes /login (a provider's
              # OAuth with a pasted code or redirect URL, or a key), kept in ~/.pi/agent/auth.json. /quit when done.
              "pi": []}
# OpenCode logs in to other providers (Anthropic, OpenAI, ...); allow their hosts for the login.
LOGIN_OPTIONS = {"opencode": ["--profile", "frontier"], "pi": ["--profile", "frontier"]}
_launcher = None


def launcher():
    global _launcher
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_login", HERE / "agent_sandbox.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _launcher is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _launcher = loaded
    return _launcher


def collect(agent, home):
    """{relative path: bytes} to store from the login sandbox's HOME, or {} if it holds no login.
    HOME was the agent's to write: no symlinks are followed, sizes are bounded, contents are checked."""
    l = launcher()
    target = l.AUTH_TARGETS[agent]
    try:
        path = l.check_home_path(home, home / target)
        data = l.read_config_bytes(path)
    except (OSError, ValueError):
        return {}
    if agent == "claude":
        oauth = l.claude_oauth(path, follow=False)
        if oauth is None:
            return {}
        login = {**l.oauth_fields(oauth, l.OAUTH_INFO_FIELDS), **l.oauth_fields(oauth, l.OAUTH_TOKEN_FIELDS)}
        files = {target: json.dumps({"claudeAiOauth": login}, indent=2).encode()}
        try:
            state = json.loads(l.read_config_bytes(l.check_home_path(home, home / ".claude.json"),
                                                   l.CLAUDE_STATE_LIMIT))
        except (OSError, ValueError, RecursionError):
            state = None
        if isinstance(state, dict):
            subset = {key: state[key] for key in l.CLAUDE_STATE_KEYS if key in state}
            files[".claude.json"] = json.dumps(subset, indent=2).encode()
        return files
    try:
        document = json.loads(data)
    except (ValueError, RecursionError):
        return {}
    return {target: json.dumps(document, indent=2).encode()} if l.login_document_ok(agent, document) else {}


def write_store(agent, files):
    """Make the stored login of AGENT exactly FILES: each file replaced atomically in place (the store
    never disappears, so a sandbox starting meanwhile never falls back to the host), then files that
    are not part of the new login removed."""
    store, base = launcher().auth_store(agent), launcher().auth_store()
    for folder in reversed([store, *store.parents]):  # (a named login's too: auth/named/AGENT/NAME, each 0700)
        if folder == base or base in folder.parents:
            if folder.is_symlink():
                raise ValueError(f"{folder} is a symlink; refusing to replace it")
            folder.mkdir(mode=0o700, parents=folder == base, exist_ok=True)
    if agent == "claude":  # running sandboxes compare and swap Claude's login under this lock
        with launcher().claude_login_lock():
            replace_store(agent, store, files)
    else:
        replace_store(agent, store, files)


def replace_store(agent, store, files):
    """write_store's replacement of the files in STORE, once it may write."""
    # Claude's credentials last: a sandbox that sees the new login also sees its account state.
    for relative in sorted(files, key=lambda name: name == launcher().AUTH_TARGETS[agent]):
        path = store / relative
        for parent in reversed(list(Path(relative).parents)[:-1]):  # without '.'
            directory = store / parent
            if directory.is_symlink():
                raise ValueError(f"{directory} is a symlink; refusing to write through it")
            directory.mkdir(mode=0o700, exist_ok=True)
        launcher().write_private_file(path, files[relative])
    for path in sorted(store.rglob("*"), reverse=True):
        relative = str(path.relative_to(store))
        if path.is_symlink() or path.is_file():
            if relative not in files:
                path.unlink()
        elif path.is_dir() and not any(name.startswith(relative + "/") for name in files):
            shutil.rmtree(path, ignore_errors=True)


def login(agent, options=(), login_args=None, out=None):
    """Run the agent's login inside a sandbox and keep the result; 0 on success."""
    out = out or (lambda line: print(line, file=sys.stderr))
    l = launcher()
    base = l.auth_store()
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    base.chmod(0o700)
    staging = Path(tempfile.mkdtemp(prefix=f".login-{agent}-", dir=base))
    try:
        home, work = staging / "home", staging / "work"
        for path in (home, work):
            path.mkdir(mode=0o700)
        # --binary keeps the launcher from adding agent options in front of the login subcommand.
        cmd = [sys.executable, "-I", str(HERE / "agent_sandbox.py"), agent, *LOGIN_OPTIONS.get(agent, []), *options,
               "--no-auth", "--no-config", "--no-tmux", "--no-proxy", "--no-default-kit", "--no-memory", "--no-plugins",
               "--binary", agent, "--state-dir", str(home),
               "--workspace", str(work), "--", *(login_args or LOGIN_ARGS[agent])]
        out(f"sandbox-ai login: running `{agent} {' '.join(login_args or LOGIN_ARGS[agent])}` in a sandbox; "
            "open the link it shows in your browser")
        status = run_login(agent, cmd)
        files = collect(agent, home)
        if not files:
            out(f"sandbox-ai login: no {agent} login was created (exit status {status}); nothing stored")
            return 1
        write_store(agent, files)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    name = l.chosen_login(agent)
    if name:
        out(f"sandbox-ai login: stored the {agent} login {name} in {l.auth_store(agent)}; starts with --login {name} "
            "use it (the host's login is not used or changed)")
        return 0
    out(f"sandbox-ai login: stored the {agent} login in {l.auth_store(agent)}; every {agent} sandbox uses it "
        "from now on (the host's login is not used or changed)")
    return 0


def device_signin():
    """device_signin.py (a device sign-in read from the login's output), loaded once."""
    loaded = sys.modules.get("sandbox_ai_device_signin")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_device_signin", HERE / "device_signin.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_device_signin", loaded)
    return loaded


def run_login(agent, cmd):
    """The login sandbox CMD of AGENT, its exit status. A device sign-in (Codex's, Hermes', Qwen Code's) on a
    terminal runs with its output watched (device_signin.run): the page and the one-time code are said on lines of
    their own and the page is opened in the human's browser, asked first. In a script, in a terminal tab of the
    desktop app (which watches the output itself) and for every other agent: as it always ran."""
    signin = device_signin()
    if agent not in signin.AGENTS or os.name != "posix" or not (sys.stdin.isatty() and sys.stdout.isatty()) \
            or os.environ.get(signin.APP_TAB):
        return subprocess.run(cmd).returncode
    hosts = launcher().PROVIDERS.get(agent, [])
    try:
        status, _ = signin.run(cmd, hosts)
    except (ImportError, OSError) as exc:  # no pseudo-terminal here: the login itself, as before
        print(f"sandbox-ai login: the sign-in's output is not watched ({exc}); open the link it shows yourself",
              file=sys.stderr)
        return subprocess.run(cmd).returncode
    return status if status >= 0 else 128 - status


def logout(agent, out=print):
    if not agent:  # (auth_store() of no agent is the whole store: every agent's login)
        raise ValueError("--logout goes with AGENT: sandbox-ai login AGENT --logout")
    store, name = launcher().auth_store(agent), launcher().chosen_login(agent)
    if store.is_symlink():
        store.unlink()
    elif store.exists():
        shutil.rmtree(store)
    elif name:
        out(f"No {agent} login named {name} is kept")
        return 1
    else:
        out(f"No stored {agent} login; sandboxes use the host's login")
        return 1
    if name:
        kept = []
        with contextlib.suppress(Exception):  # noqa: BLE001 - the sessions could not be read: the line without them
            kept = [launcher().printable(str(row["name"])) for row in session_login().sessions()["sessions"]
                    if row.get("agent") == agent and row.get("login_name") == name and row.get("login")]
        # (a kept session's HOME has its own copy, which its next start keeps - auth review R3: "have none" was untrue)
        out(f"Removed the {agent} login {name}; new starts with --login {name} have none until it is kept again"
            + (f"; {', '.join(kept[:8])}{' ...' if len(kept) > 8 else ''} {'keeps' if len(kept) == 1 else 'keep'} "
               f"the copy in {'its' if len(kept) == 1 else 'their'} HOME (another login: sandbox-ai login give NAME "
               f"{agent})" if kept else ""))
        return 0
    out(f"Removed the stored {agent} login; sandboxes use the host's login again")
    return 0


def status(out=print, agent=None):
    """The table of every login (login_overview.py): this computer's, for every agent or AGENT."""
    return overview().show(agent, out=out)


def overview():
    """login_overview.py (every login of every agent, one table), sharing this command's launcher."""
    loaded = sys.modules.get("sandbox_ai_login_overview")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_login_overview", HERE / "login_overview.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded._modules["launcher"] = launcher()
        sys.modules["sandbox_ai_login_overview"] = loaded
    return loaded


def status_data(only=None):
    """`sandbox-ai login --status --json`: {"agents": {AGENT: {"where": "store" (sandbox-ai's login store) or "host"
    (this computer's own login), "problem": None, "missing" or "expired", "logged_in", "source": the file}}} - where
    the sandboxes of each agent get their login from and whether there is one (ONLY: that agent's). Paths only, never
    a token. (login_overview.show adds "logins": every login, one row each.)"""
    l = launcher()
    agents = {}
    for agent in (only,) if only else AGENTS:
        where, problem = l.login_state(agent)
        agents[agent] = {"where": where, "problem": problem, "logged_in": problem is None,
                         "source": str(l.auth_sources(agent)[0][0])}
    token = claude_token().central() if only in (None, "claude") else None
    return {"agents": agents, "claude_setup_token": {key: token[key] for key in ("fingerprint", "stored", "ends_about")}
            if token else None, "named": {agent: l.named_logins(agent) for agent in ((only,) if only else AGENTS)
                                          if l.named_logins(agent)}}


def claude_token():
    """claude_token.py (Claude Code's setup token), sharing this command's launcher."""
    loaded = sys.modules.get("sandbox_ai_claude_token_for_login")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_claude_token_for_login", HERE / "claude_token.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded._launcher = launcher()
        sys.modules["sandbox_ai_claude_token_for_login"] = loaded
    return loaded


# What `claude setup-token` prints at its end: the token, found in its output (make_setup_token - dead-end round R17).
SETUP_TOKEN = re.compile(r"(?<![A-Za-z0-9_-])sk-ant-oat[0-9]{2}-[A-Za-z0-9_-]{16,4000}(?![A-Za-z0-9_-])")
MAKE_COLUMNS = 512  # the width of claude setup-token's pseudo-terminal: the token on one line, never wrapped
MAKE_PROMPT = "Claude setup token (claude setup-token printed it; not shown; Enter alone: make one now): "


def make_setup_token(out=print, run=None):
    """`claude setup-token` in a login sandbox with a fresh HOME (as `login claude` runs `claude auth login`), its sign-in
    in the human's browser, its output watched for the token it prints at its end: the token, or None when none was
    seen (then it is asked for). RUN(cmd) -> (exit status, the output's text) (tests). Needs a terminal (the sign-in
    asks there). ValueError when it ended badly without a token."""
    if run is None and not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError("--make runs claude setup-token, whose sign-in asks on a terminal: run it on one (the app's "
                         "Claude setup token… opens one)")
    l = launcher()
    base = l.auth_store()
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".setup-token-", dir=base))
    try:
        home, work = staging / "home", staging / "work"
        for path in (home, work):
            path.mkdir(mode=0o700)
        cmd = [sys.executable, "-I", str(HERE / "agent_sandbox.py"), "claude", "--no-auth", "--no-config", "--no-tmux",
               "--no-proxy", "--no-default-kit", "--no-memory", "--no-plugins", "--binary", "claude", "--state-dir",
               str(home), "--workspace", str(work), "--", "setup-token"]
        out("sandbox-ai login: running `claude setup-token` in a sandbox: open the link it shows in your browser and "
            "sign in; the token it prints is kept")
        status, text = (run or watched_output)(cmd)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    signin = device_signin()
    found = SETUP_TOKEN.findall(signin.ESCAPES.sub("", signin.FORWARD.sub(" ", text or "")))
    if not found and status != 0:  # (its sandbox did not start, or it was ended: nothing to paste either)
        raise ValueError(f"claude setup-token ended with exit status {status} before it printed a token (said above): "
                         "nothing was kept")
    return found[-1] if found else None


def watched_output(cmd):
    """CMD on a pseudo-terminal of its own (device_signin.run: this terminal relayed to it, MAKE_COLUMNS wide): (its
    exit status, the text of its output, escape sequences taken out)."""
    signin = device_signin()
    status, watch = signin.run(cmd, (), columns=MAKE_COLUMNS)
    return (status if status >= 0 else 128 - status), watch.text + signin.ESCAPES.sub("", signin.FORWARD.sub(
        " ", watch.pending))


def read_token(prompt="Claude setup token (claude setup-token printed it; not shown): "):
    """The token typed on a terminal (not shown), else the first line of standard input (the app, a script)."""
    if sys.stdin.isatty():
        import getpass
        return getpass.getpass(prompt, stream=sys.stderr)
    return sys.stdin.readline()


def setup_token(a, out=print):
    """sandbox-ai login claude --setup-token [--from-secret NAME] | --logout: kept (checked, 0600) or forgotten."""
    token_module = claude_token()
    name = launcher().chosen_login("claude")
    login = f" --login {name}" if name else ""
    if a.logout:
        if a.from_secret:
            raise ValueError("--logout forgets the setup token: no --from-secret with it")
        if not token_module.forget():
            out(f"No Claude setup token{f' of the login {name}' if name else ''} is kept")
            return 1
        out(f"Forgot the Claude setup token{f' of the login {name}' if name else ''}; starts with --auth-setup-token"
            f"{login} are refused until one is kept again")
        return 0
    if a.from_secret:
        secrets = launcher().load_secret_store_module()
        # (a name that is none: its nearest valid one asked once on a terminal - dead-end round R25)
        a.from_secret = secrets.name_offered(a.from_secret, "nothing was kept")
        value = secrets.get(a.from_secret)
        if value is None and launcher().FIXES.secret_offered(a.from_secret, "the Claude setup token is taken from it"):
            value = secrets.get(a.from_secret)  # (kept right here, its value typed on this terminal - round R15)
        if value is None:
            raise ValueError(f"no secret {launcher().printable(a.from_secret)}; keep one with: sandbox-ai secrets set "
                             f"{launcher().printable(a.from_secret)}")
    elif getattr(a, "make", False):
        value = made_token(out)
    else:
        value = read_token(MAKE_PROMPT if sys.stdin.isatty() else "")
        if not value.strip() and sys.stdin.isatty():  # (none at hand: made right here - dead-end round R17)
            value = made_token(out)
    if str(value or "").strip().startswith(API_KEY_PREFIX):
        return api_key_offered(value.strip(), a.from_secret, out)
    before = token_module.central()
    info = token_module.keep(value)
    value = None  # noqa: F841 - not kept here
    replaced = f" (it replaces {before['fingerprint']})" if before and before["fingerprint"] != info["fingerprint"] \
        else ""
    out(f"Kept the Claude setup token{f' of the login {name}' if name else ''}, fingerprint {info['fingerprint']}"
        f"{replaced}. New starts use it with --auth-setup-token{login}; a session (running or stopped): sandbox-ai "
        f"login give NAME claude --setup-token{f' --name {name}' if name else ''}")
    return 0


API_KEY_PREFIX = "sk-ant-api"  # an API key of the Claude Console (claude_token.check refuses it as a setup token)
API_KEY_SECRET = "ANTHROPIC_KEY"
API_KEY_USE = "--api-key api.anthropic.com=ANTHROPIC_API_KEY={name}"


def api_key_secret_name(kept):
    """ANTHROPIC_KEY, or the first ANTHROPIC_KEY_N that is not among the secrets' names KEPT."""
    return next(name for name in (API_KEY_SECRET, *(f"{API_KEY_SECRET}_{n}" for n in range(2, 100)))
                if name not in kept)


def api_key_offered(value, from_secret=None, out=print, terminal=None, read=None):
    """An API key of the Claude Console given where a setup token was asked for: kept as the secret ANTHROPIC_KEY
    (ANTHROPIC_KEY_N where that name is taken) after one question on a terminal - the value typed once, never again
    (dead-end round R25: before, "secrets set ANTHROPIC_KEY, then --api-key ..." to type, the key pasted a second
    time). FROM_SECRET (the key came from a secret): it is kept already, the refusal names how a start uses it. Its
    exit status; ValueError without a terminal, or declined."""
    if from_secret:
        raise ValueError(f"the secret {from_secret} holds an API key of the Claude Console, not a setup token: a start "
                         f"uses it as an API key with {API_KEY_USE.format(name=from_secret)}")
    fixes = launcher().FIXES
    secrets = launcher().load_secret_store_module()
    try:
        name = api_key_secret_name(set(secrets.kept_names()))
    except (OSError, ValueError):
        name = API_KEY_SECRET
    refusal = (f"this is an API key of the Claude Console, not a setup token: keep it as a secret (sandbox-ai secrets "
               f"set {name}), then a start uses it with {API_KEY_USE.format(name=name)}")
    if not (fixes.on_terminal() if terminal is None else terminal):
        raise ValueError(refusal)
    if fixes.answer(f"this is an API key of the Claude Console, not a setup token: keep it as the secret {name} "
                    "instead? [Y/n]", read) not in fixes.YES[:5]:
        raise ValueError("this is an API key of the Claude Console, not a setup token: nothing was kept")
    import io
    status = secrets.main(["set", name], stdin=io.StringIO(value + "\n"), out=out)
    value = None  # noqa: F841 - not kept here
    if status == 0:
        out(f"A start uses it with {API_KEY_USE.format(name=name)}")
    return status


def made_token(out=print, make=None):
    """The token make_setup_token found, else the one the human pastes from what claude setup-token printed."""
    value = (make or make_setup_token)(out)
    if value is None:
        if not sys.stdin.isatty():
            raise ValueError("no setup token was seen in what claude setup-token printed: nothing was kept")
        value = read_token("Claude setup token (not seen in its output: paste the one it printed; not shown): ")
    return value


def cli(argv):
    if argv[:1] == ["give"]:  # a login for a sandbox that runs (session_login.cli_give: its own options)
        return session_login().cli_give(argv[1:])
    if "--" in argv:
        position = argv.index("--")
        argv, login_args = argv[:position], argv[position + 1:]
    else:
        login_args = None
    # The agent may come before or after launcher options (sandbox-ai login --backend bwrap claude).
    agents = [arg for arg in argv if arg in AGENTS]
    if agents:
        argv = list(argv)
        argv.remove(agents[0])
        argv.insert(0, agents[0])
    parser = argparse.ArgumentParser(prog="sandbox-ai login", description=__doc__.split("\n\n")[0],
                                     epilog="Launcher options (e.g. --backend bwrap, --podman-url URL) are "
                                            "passed on to the login sandbox. A login for a sandbox that runs "
                                            "already: sandbox-ai login give RUN [AGENT] [--from-session NAME] "
                                            "(sandbox-ai login give --help).")
    parser.add_argument("-V", "--version", action="version", version=f"sandbox-ai {launcher().__version__}")
    parser.add_argument("agent", nargs="?", choices=AGENTS, metavar="AGENT", help="one of " + ", ".join(AGENTS))
    parser.add_argument("-s", "--status", action="store_true",
                        help="Show every login of every agent (or of AGENT) in one table: where it lives, its account, "
                             "kind, how long it lasts, fingerprint, which one a new start gets (plain `sandbox-ai "
                             "login` shows it too)")
    parser.add_argument("-L", "--logout", action="store_true", help="Forget the stored login of AGENT")
    parser.add_argument("--setup-token", action="store_true",
                        help="claude: keep Claude Code's long-lived OAuth token (made with claude setup-token): asked "
                             "on the terminal (not shown) or read from standard input; with --logout forget it")
    parser.add_argument("--from-secret", metavar="NAME",
                        help="With --setup-token: take the token from this secret (sandbox-ai secrets)")
    parser.add_argument("--make", action="store_true",
                        help="With --setup-token: make it now - claude setup-token runs in a sandbox (its sign-in in "
                             "your browser, on this terminal) and the token it prints is kept")
    parser.add_argument("--sessions", action="store_true",
                        help="With --status: which login each running or kept session uses (central, this "
                             "computer's, a file, from a session), its account as the file says, kind, expiry, "
                             "last refresh and fingerprint - never a token")
    parser.add_argument("--from-session", metavar="NAME",
                        help="Import the login of this session (sandbox-ai list) as the central login of AGENT: its "
                             "account is shown first, then asked (or --yes)")
    parser.add_argument("--yes", action="store_true", help="With --from-session: import without asking")
    parser.add_argument("--replace", action="store_true",
                        help="With --from-session: replace a central login of another account (or of one that "
                             "cannot be told)")
    parser.add_argument("--dry-run", action="store_true", help="With --from-session: show what would be imported, "
                                                               "import nothing")
    parser.add_argument("--expect", metavar="FINGERPRINT",
                        help="With --from-session: import only the login with this fingerprint (the one shown)")
    parser.add_argument("--json", action="store_true",
                        help="With --status, --sessions or --from-session: as JSON (--status --json: for each agent "
                             "where its sandboxes' login comes from and whether there is one)")
    parser.add_argument("--name", metavar="NAME", type=launcher().login_name,
                        help="A named login of AGENT beside the unnamed one (default): kept, forgotten (--logout), "
                             "made from a session (--from-session) or the setup token's (--setup-token); a start "
                             "uses it with --login NAME")
    parser.add_argument("--host", metavar="HOST",
                        help="On this host of sandbox-ai hosts (over SSH): its --status, --from-session, or AGENT's login "
                             "made there")
    parser.add_argument("--all-hosts", action="store_true",
                        help="With --status: this computer's logins and those of every host of sandbox-ai hosts, asked "
                             "at once, with a HOST column (a host that does not answer: one row with why)")
    a, options = parser.parse_known_args(argv)
    extra = [name for name in ("yes", "replace", "dry_run", "expect") if getattr(a, name) not in (False, None)]
    if extra and not a.from_session:
        parser.error(f"--{extra[0].replace('_', '-')} goes with --from-session")
    if (a.from_secret or a.make) and not a.setup_token:
        parser.error(f"--{'from-secret' if a.from_secret else 'make'} goes with --setup-token")
    if a.make and (a.from_secret or a.logout):
        parser.error("--make makes the token: no --from-secret or --logout with it")
    # (plain `sandbox-ai login`, with --json, --host or --all-hosts at most: the overview - coordinator 2026-12-30)
    plain = not (a.agent or a.status or a.sessions or a.logout or a.setup_token or a.from_session or options
                 or login_args is not None)
    if a.all_hosts and a.host not in (None, "", "local"):
        parser.error("--all-hosts asks every host: no --host with it")
    if a.all_hosts and not (a.status or plain):
        parser.error("--all-hosts goes with --status")
    if a.sessions and not a.status:
        parser.error("--sessions goes with --status")
    if a.json and not (a.status or a.from_session or plain):
        parser.error("--json goes with --status, --status --sessions or --from-session")
    if a.name and (a.status or plain or not a.agent):
        parser.error("--name goes with AGENT: sandbox-ai login AGENT --name NAME")
    if a.name:
        launcher().use_login(a.name, [a.agent])
    named = ["--name", a.name] if a.name else []
    if a.status or plain:
        if a.sessions and not a.all_hosts:
            return session_login().cli_sessions(a)
        local = a.host in (None, "", "local") and not a.all_hosts
        return overview().show(a.agent, host=a.host, every=a.all_hosts, as_json=a.json, hint=plain and not a.json,
                               data=status_data(a.agent) if local and a.json else None)
    if a.setup_token:
        a.agent = a.agent or "claude"  # (Claude Code's token: `sandbox-ai login --setup-token` is claude's)
        if a.agent != "claude":
            raise ValueError(f"--setup-token is Claude Code's long-lived token (claude setup-token): not for {a.agent}")
        if a.from_session or options or login_args is not None:
            parser.error("--setup-token keeps a token: no --from-session, launcher options or login arguments with it")
        if a.host not in (None, "", "local"):
            # (kept there: asked on this terminal by the sandbox-ai there, or its standard input - never an argument)
            return remote_login(a.host, "claude", a.logout, ["--setup-token", *(
                [f"--from-secret={a.from_secret}"] if a.from_secret else []), *(["--make"] if a.make else []), *named])
        return setup_token(a)
    if not a.agent and not a.from_session:  # (--logout, a launcher option: of which agent - never all of them)
        what = "--logout" if a.logout else " ".join(options) or "a login"
        parser.error(f"{what} goes with AGENT: sandbox-ai login AGENT ({', '.join(AGENTS)})")
    if a.host not in (None, "", "local") and not a.from_session:
        # (a login on another host is that host's own login, made there over SSH on this terminal - dead-end r9 s5a;
        # it used to name `sandbox-ai hosts run HOST -- login AGENT` to type)
        return remote_login(a.host, a.agent, a.logout, [*named, *options], login_args)
    if a.from_session:
        if a.logout or options or login_args is not None:
            parser.error("--from-session imports a session's login: no --logout, launcher options or login "
                         "arguments with it")
        return session_login().cli_import(a)
    if a.logout:
        return logout(a.agent)
    return login(a.agent, options, login_args)


def session_login():
    """session_login.py (a session's login: listed, imported), sharing this command's launcher."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_session_login", HERE / "session_login.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    loaded._modules["launcher"] = launcher()
    return loaded


def remote_login(host, agent, logout=False, options=(), login_args=None, call=None):
    """`sandbox-ai login AGENT --host HOST`: the login made on HOST (sandbox-ai hosts run HOST -- login AGENT ...,
    over SSH, this terminal its sign-in's); its exit status."""
    words = ["hosts", "run", host, "--", "login", agent, *(["--logout"] if logout else []), *options,
             *(["--", *login_args] if login_args is not None else [])]
    return (call or subprocess.call)(launcher().FIXES.runnable(["sandbox-ai", *words]))


if __name__ == "__main__":
    try:
        sys.exit(cli(sys.argv[1:]))
    except (OSError, ValueError) as exc:
        print(f"sandbox-ai login: {exc}", file=sys.stderr)
        sys.exit(1)
