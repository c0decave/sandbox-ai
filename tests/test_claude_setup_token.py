"""Claude Code's setup token (`claude setup-token`, CLAUDE_CODE_OAUTH_TOKEN) as a Claude login of sandbox-ai's
(user 2026-12-29: "a new setup token and a restart - does it still take the old token? how do I give it the other
one and restart it?").

Through the real entry point (./sandbox-ai as a subprocess of a user's host: test_credentials_verify_b's stand-ins,
Podman faked, the run's supervisor the real control server): the token kept (asked on standard input, or from a
secret), never printed; a start with --auth-setup-token gets only a placeholder - in its managed settings, which win
over its environment - and its proxy the token for api.anthropic.com; `login give RUN claude --setup-token` switches
a running Claude Code without a restart and saves it for a stopped one; `login --status --sessions` names which
token or login file each session uses, by fingerprint. The token value may appear nowhere but in the store and the
proxy's files."""
import hashlib
import importlib.util
import json
import re
from pathlib import Path
import shutil
import stat
import subprocess
import sys

import pytest

from test_credentials_verify_b import argv_text, files_with, host, keep_secret, start, user_host  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux") or not shutil.which("git")
                                or not shutil.which("openssl"), reason="needs Linux, git and openssl")
TOKEN = "fake-setup-token-SECRET-0123456789abcdef"
NEWER = "fake-setup-token-SECRET-fedcba9876543210"
FP, FP_NEWER = (hashlib.sha256(value.encode()).hexdigest()[:8] for value in (TOKEN, NEWER))
SPEC = importlib.util.spec_from_file_location("sandbox_claude_token_test", ROOT / "sandbox/claude_token.py")
ct = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ct)


def keep_token(on, value=TOKEN):
    """`sandbox-ai login claude --setup-token`, the token on standard input (as the app gives it)."""
    done = subprocess.run(on.command("login", "claude", "--setup-token"), input=value + "\n", env=on.env,
                          cwd=on.workspace, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert value not in done.stdout + done.stderr
    return done


def said(done):
    text = done.stdout + done.stderr
    assert TOKEN not in text and NEWER not in text, "a token was printed"
    return text


def managed(run):
    return json.loads((run.session / "claude-code/managed-settings.json").read_text())["env"]


def store_file(on):
    return on.home / ".local/share/sandbox-ai/auth/claude-setup-token/token.json"


# --- what Claude Code does with the token: the facts the design stands on ---------------------------------------------

def test_the_facts_are_written_where_they_matter():
    text = (ROOT / "sandbox/claude_token.py").read_text()
    for fact in ("item 5", "ANTHROPIC_API_KEY", "~/.claude/.credentials.json (item 7)", "Authorization: Bearer",
                 "oauth-2025-04-20", "a changed value applies at its next request", "an empty value is as none"):
        assert fact in text, fact


def test_a_token_is_checked_and_an_api_key_is_named_as_one():
    assert ct.check(f"  {TOKEN}\n") == TOKEN
    for value, reason in (("", "no token"), ("sk-ant-api03-" + "x" * 40, "API key of the Claude Console"),
                          ('{"claudeAiOauth": {}}', "JSON document"), ("short", "16-4096 printable"),
                          ("two words here that are long", "16-4096 printable")):
        with pytest.raises(ValueError, match=reason):
            ct.check(value)
    assert ct.in_value(ct.placeholder(FP)) == FP and ct.in_value("other") is None
    options = ["--secret-env", "CLAUDE_CODE_OAUTH_TOKEN=MY_TOKEN", "-ky", "api.anthropic.com=ANTHROPIC_API_KEY=K"]
    assert ct.given_variables(options) == {"CLAUDE_CODE_OAUTH_TOKEN": ("--secret-env", "CLAUDE_CODE_OAUTH_TOKEN=MY_TOKEN"),
                                           "ANTHROPIC_API_KEY": ("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY=K")}
    assert ct.secret_of(options) == "MY_TOKEN" and ct.secret_of(["--secret-env", "CLAUDE_CODE_OAUTH_TOKEN"]) == \
        "CLAUDE_CODE_OAUTH_TOKEN"
    assert ct.uses(["-st"]) and not ct.uses(["--auth-from-session", "x"])


# --- kept: login claude --setup-token ---------------------------------------------------------------------------------

def test_the_token_is_kept_shown_by_its_fingerprint_and_forgotten(host):
    done = keep_token(host)
    text = said(done)
    assert f"fingerprint {FP}" in text and "--auth-setup-token" in text
    path = store_file(host)
    assert json.loads(path.read_text())["token"] == TOKEN
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    status = host.run("login", "--status")
    assert status.returncode == 0
    assert re.search(rf"\n  claude +setup token +- +setup token +about 36[45] d +{FP} +on request:",
                     said(status)), status.stdout
    data = json.loads(host.run("login", "--status", "--json").stdout)
    assert data["claude_setup_token"]["fingerprint"] == FP and TOKEN not in json.dumps(data)
    # `login claude` and its --logout keep the token: it is a login of its own.
    assert host.run("login", "claude", "--logout").returncode in (0, 1)
    assert path.exists()
    # From a secret: the secret's value, checked as a typed one; an API key in it is refused with its own way.
    keep_secret(host, "MY_SETUP_TOKEN", NEWER)
    taken = host.run("login", "claude", "--setup-token", "--from-secret", "MY_SETUP_TOKEN")
    assert taken.returncode == 0, taken.stderr
    assert f"fingerprint {FP_NEWER}" in said(taken) and json.loads(path.read_text())["token"] == NEWER
    missing = host.run("login", "claude", "--setup-token", "--from-secret", "NO_SUCH")
    assert missing.returncode != 0 and "no secret NO_SUCH" in missing.stderr
    nothing = host.run("login", "claude", "--setup-token")  # (no terminal, nothing on standard input)
    assert nothing.returncode != 0 and "no token was given" in nothing.stderr
    wrong = host.run("login", "codex", "--setup-token")
    assert wrong.returncode != 0 and "Claude Code's" in wrong.stderr
    gone = host.run("login", "claude", "--setup-token", "--logout")
    assert gone.returncode == 0 and "Forgot the Claude setup token" in gone.stdout and not path.exists()
    assert TOKEN not in argv_text(host) and NEWER not in argv_text(host)


# --- a start with it --------------------------------------------------------------------------------------------------

def test_a_start_with_the_token_gets_a_placeholder_and_its_proxy_the_token(host):
    refused = host.run("claude", "--auth-setup-token", "--dry-run")
    assert refused.returncode != 0 and "sandbox-ai login claude --setup-token" in refused.stderr
    keep_token(host)
    for options, reason in ((["--no-proxy"], "drop --no-proxy"),
                            (["--secret-env", "ANTHROPIC_API_KEY=K"], "takes ANTHROPIC_API_KEY before"),
                            (["--secret-env", "CLAUDE_CODE_OAUTH_TOKEN=K"], "the same variable a second time")):
        bad = host.run("claude", "--auth-setup-token", *options, "--dry-run")
        assert bad.returncode != 0 and reason in bad.stderr, (options, bad.stderr)
    codex = host.run("codex", "--auth-setup-token", "--dry-run")
    assert codex.returncode != 0 and "for a claude start" in codex.stderr
    run = start(host, "--auth-setup-token")
    assert managed(run)["CLAUDE_CODE_OAUTH_TOKEN"] == ct.placeholder(FP)
    keys = json.loads((run.proxy_dir / "proxy.json").read_text())["api_keys"]
    assert {"host": "api.anthropic.com", "port": 443, "name": f"CLAUDE_SETUP_TOKEN_{FP}",
            "placeholder": ct.placeholder(FP), "key": TOKEN} in keys
    assert files_with([run.session, run.mounts["/root"]], [TOKEN]) == {}, "the token never enters the sandbox"
    state = json.loads((run.mounts["/root"] / ".claude.json").read_text())
    assert state.get("hasCompletedOnboarding") is True, "no login screen: the token is its login"
    listed = json.loads(host.run("login", "--status", "--sessions", "--json").stdout)
    row = next(r for r in listed["sessions"] if r["name"] == run.record["name"])
    assert row["source"] == "setup-token" and row["uses"] == "token" and row["token"]["fingerprint"] == FP
    assert row["token"]["central"] is True and TOKEN not in json.dumps(listed)
    assert run.end()[0] == 0


# --- switched: login give RUN claude --setup-token --------------------------------------------------------------------

def test_a_running_session_with_an_old_login_is_switched_to_the_token_at_once(host, tmp_path, monkeypatch):
    """The user's case: a Claude session with its OAuth login file, then a setup token made: the session keeps its
    login file (said: its fingerprint, "login file") until the token is given - then its proxy has the token and its
    managed settings the placeholder, which Claude Code takes at its next request (no restart), and the session's
    saved options take it at every later start."""
    run = start(host, "--no-auth")
    name = run.record["name"]
    proxy_run = tmp_path / "proxy-run"
    proxy_run.mkdir(mode=0o700)
    (proxy_run / "allow.json").write_text(json.dumps(json.loads((run.proxy_dir / "proxy.json").read_text())["allow"]))
    run.supervise(proxy_run, monkeypatch)
    keep_token(host)
    before = host.run("login", "--status", "--sessions")
    assert f"{name}  claude  running" in said(before) and "uses: its login file" in before.stdout
    assert f"setup token {FP} is kept (not used here: sandbox-ai login give {name} claude --setup-token)" in \
        before.stdout
    shown = json.loads(host.run("login", "give", name, "--setup-token", "--dry-run", "--json").stdout)
    assert shown["source"] == "the central setup token" and shown["login"]["fingerprint"] == FP
    assert shown["reads_again"] is True and shown["same"] is False
    given = host.run("login", "give", name, "--setup-token", "--yes", "--expect", FP)
    assert given.returncode == 0, given.stderr
    text = said(given)
    assert f"Gave the central setup token (claude, fingerprint {FP}) to {name}" in text
    assert "takes it at its next request: nothing to restart" in text
    assert json.loads((proxy_run / "api-keys-added.json").read_text())["api_keys"] == [ct.proxy_entry(
        {"token": TOKEN, "fingerprint": FP})]
    assert managed(run)["CLAUDE_CODE_OAUTH_TOKEN"] == ct.placeholder(FP)
    assert files_with([run.session, run.mounts["/root"]], [TOKEN]) == {}
    assert "--auth-setup-token" in json.dumps(json.loads(host.run("session", "options", name, "--json").stdout))
    after = json.loads(host.run("login", "--status", "--sessions", "--json").stdout)
    row = next(r for r in after["sessions"] if r["name"] == name)
    assert row["uses"] == "token" and row["token"]["fingerprint"] == FP and row["token"]["central"]
    # A newer token kept: the session is said to use the OLDER one until it is given again - then the newer, at once.
    keep_token(host, NEWER)
    older = host.run("login", "--status", "--sessions")
    assert f"uses: an older setup token {FP} (the central one is {FP_NEWER}" in said(older)
    again = host.run("login", "give", name, "--setup-token", "--yes")
    assert again.returncode == 0, again.stderr
    keys = json.loads((proxy_run / "api-keys-added.json").read_text())["api_keys"]
    assert [k["name"] for k in keys] == [f"CLAUDE_SETUP_TOKEN_{FP_NEWER}"], "the older token is taken back"
    assert managed(run)["CLAUDE_CODE_OAUTH_TOKEN"] == ct.placeholder(FP_NEWER)
    # Back to a login file (the central one): the variable is made empty - a value of the managed settings wins over
    # its environment - the token taken back, and Claude Code is started again to be sure (asked, or --restart).
    store = host.home / ".local/share/sandbox-ai/auth/claude"
    (store / ".claude").mkdir(parents=True, mode=0o700)
    (store / ".claude/.credentials.json").write_text(json.dumps({"claudeAiOauth": {
        "accessToken": "fake-access-SECRET", "refreshToken": "fake-refresh-SECRET", "expiresAt": 4102444800000}}))
    (store / ".claude/.credentials.json").chmod(0o600)
    back = host.run("login", "give", name, "--yes", "--json")
    assert back.returncode == 0, back.stderr
    result = json.loads(back.stdout)
    assert result["given"] and result["restart_needed"] is True, result
    assert managed(run)["CLAUDE_CODE_OAUTH_TOKEN"] == ""
    assert json.loads((proxy_run / "api-keys-added.json").read_text())["api_keys"] == []
    assert any("restart-agent" in note for note in result["notes"])
    assert run.end()[0] == 0
    assert TOKEN not in argv_text(host) and NEWER not in argv_text(host)


def test_a_stopped_session_is_given_the_token_for_its_next_start(host):
    keep_token(host)
    keep_secret(host, "OLD_TOKEN_SECRET", NEWER)  # (the token the user had given as a secret)
    run = start(host, "--secret-env", "CLAUDE_CODE_OAUTH_TOKEN=OLD_TOKEN_SECRET")
    name = run.record["name"]
    assert run.end()[0] == 0
    listed = json.loads(host.run("login", "--status", "--sessions", "--json").stdout)
    row = next(r for r in listed["sessions"] if r["name"] == name)
    assert row["source"] == "token-secret" and row["source_secret"] == "OLD_TOKEN_SECRET" and row["uses"] == "token"
    assert row["token"]["fingerprint"] == FP_NEWER and not row["token"]["central"]
    lines = said(host.run("login", "--status", "--sessions"))
    assert f"uses: the token of the secret OLD_TOKEN_SECRET ({FP_NEWER}) (the central one is {FP}" in lines
    given = host.run("login", "give", name, "--setup-token", "--yes", "--json")
    assert given.returncode == 0, given.stderr
    result = json.loads(given.stdout)
    assert result["given"] and result["saved"] and not result["restart_needed"], result
    assert any(f"sandbox-ai resume {name}" in note for note in result["notes"])
    options = json.loads(host.run("session", "options", name, "--json").stdout)
    words = json.dumps(options)
    assert "--auth-setup-token" in words and "OLD_TOKEN_SECRET" not in words, "the token it had is no longer given"
    row = next(r for r in json.loads(host.run("login", "--status", "--sessions", "--json").stdout)["sessions"]
               if r["name"] == name)
    assert row["source"] == "setup-token" and row["token"]["fingerprint"] == FP


def test_resume_adds_and_keeps_a_secret_variable():
    """`resume NAME --secret-env VAR=SECRET` (and --api-key) change the saved options as other options do: they are
    the words resume does not know itself, in their order, then the session's options with them added."""
    spec = importlib.util.spec_from_file_location("sandbox_starts_for_token_test", ROOT / "sandbox/starts.py")
    starts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(starts)
    words = ["--secret-env", "CLAUDE_CODE_OAUTH_TOKEN=MY_TOKEN", "-ky", "api.example.org=EXAMPLE_KEY=MY_TOKEN"]
    argv = starts.launcher_long_forms(["resume", "work", *words])
    args, extra = starts.parser().parse_known_args(argv)
    assert args.command == "resume" and extra == ["--secret-env", "CLAUDE_CODE_OAUTH_TOKEN=MY_TOKEN", "--api-key",
                                                  "api.example.org=EXAMPLE_KEY=MY_TOKEN"]
    sessions = starts.module("sessions")
    data = {"name": "work", "agent": "claude", "cwd": "/", "options": ["--workspace", "/srv/w"]}
    options, changes = sessions.changed_options(data, extra)
    assert options[-4:] == extra and changes == ["added: --secret-env CLAUDE_CODE_OAUTH_TOKEN=MY_TOKEN",
                                                 "added: --api-key api.example.org=EXAMPLE_KEY=MY_TOKEN"]
