"""Auth review round R2 (2026-12-30): which login does an agent REALLY use - the ways a credential reaches a sandbox
that `login give`, the overview, the app and the web did not see, through the real entry point (./sandbox-ai as a
user's host runs it: test_credentials_verify_b's stand-ins, Podman faked, a supervisor on the run's control socket).

The user's case l4mp3, the second way: `sandbox-ai secrets give l4mp3 SECRET --env --as CLAUDE_CODE_OAUTH_TOKEN`
puts a real token into the new shells of a running Claude sandbox (secret-env.sh, read by /opt/toolchains/env.sh) -
a Claude Code started again in one takes it before its login file - and `login give l4mp3 claude` said "has this
login already. Nothing to do"."""
import json
from pathlib import Path
import shutil
import sys

import pytest

from test_credentials_verify_b import host, keep_secret, start, user_host  # noqa: F401
from test_login_overview import central_claude, clean, rows

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux") or not shutil.which("git")
                                or not shutil.which("openssl"), reason="needs Linux, git and openssl")
OAT = "sk-ant-oat01-LIVEGIVEN-" + "q" * 40


def said(done):
    text = done.stdout + done.stderr
    assert OAT not in text, "a token was printed"
    return text


def supervised(run, tmp_path, monkeypatch):
    """The run's supervisor answering on its control socket (what `secrets give --env` talks to)."""
    proxy_run = tmp_path / "proxy-run"
    proxy_run.mkdir(mode=0o700)
    (proxy_run / "allow.json").write_text(json.dumps(json.loads((run.proxy_dir / "proxy.json").read_text())["allow"]))
    run.supervise(proxy_run, monkeypatch)
    return proxy_run


def managed(run):
    return json.loads((run.session / "claude-code/managed-settings.json").read_text())["env"]


def test_l4mp3_a_token_given_with_secrets_give_env_is_seen_and_login_give_takes_it_back(host, tmp_path, monkeypatch):
    clean(host)
    central_claude(host)
    run = start(host)
    name = run.record["name"]
    supervised(run, tmp_path, monkeypatch)
    keep_secret(host, "MY_OAT", OAT)
    given = host.run("secrets", "give", name, "MY_OAT", "--env", "--as", "CLAUDE_CODE_OAUTH_TOKEN")
    assert given.returncode == 0, given.stderr
    assert "before its login file" in said(given), "secrets give says what the variable does to Claude Code"
    shell = run.session / "secret-env.sh"
    assert "CLAUDE_CODE_OAUTH_TOKEN" in shell.read_text()
    # the overview: the session's login file is shadowed by it (never "in use"), and the agent can read it
    listed = host.run("login", "--status", "claude")
    assert listed.returncode == 0, listed.stderr
    row = next(cells for cells in rows(said(listed), "claude") if cells[1] == f"session {name}")
    assert row[-1].startswith("shadowed: CLAUDE_CODE_OAUTH_TOKEN of secrets give --env wins"), row
    sessions = json.loads(host.run("login", "--status", "--sessions", "--json").stdout)
    entry = next(r for r in sessions["sessions"] if r["name"] == name)
    assert entry["shadows"] == [{"variable": "CLAUDE_CODE_OAUTH_TOKEN", "file": "secrets give --env", "line": None,
                                 "real": True, "live": True}]
    assert "uses: CLAUDE_CODE_OAUTH_TOKEN of secrets give --env" in host.run("login", "--status", "--sessions").stdout
    # login give for the app (--yes --json): never "has this login already" - what wins is named, nothing changed
    told = host.run("login", "give", name, "claude", "--yes", "--json")
    assert told.returncode == 0, told.stderr
    told = json.loads(said(told) and told.stdout)
    assert told["given"] is False and "has this login already" not in " ".join(told["notes"])
    assert told["shadows"][0]["live"] is True
    # login give on its own: revoked from new shells, emptied in the managed settings (they win over the environment
    # a restarted Claude Code would get), the running agent's restart named
    done = host.run("login", "give", name, "claude", "--yes")
    assert done.returncode == 0, done.stderr
    text = said(done)
    assert "Nothing to do" not in text and "has this login already" not in text, text
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in shell.read_text(), "new shells go without it"
    assert managed(run)["CLAUDE_CODE_OAUTH_TOKEN"] == ""
    assert "kits restart-agent" in text
    after = next(cells for cells in rows(host.run("login", "--status", "claude").stdout, "claude")
                 if cells[1] == f"session {name}")
    assert after[-1].startswith("in use"), after
    given = json.loads((run.run_dir / "secret-env.json").read_text())["given"]
    assert [entry["name"] for entry in given] == ["CLAUDE_CODE_OAUTH_TOKEN"] and given[0]["revoked"] is True
    assert run.end()[0] == 0


def test_a_login_given_to_a_running_sandbox_tells_its_launcher_where_its_refreshes_go(host):
    """`login give RUN claude` into a sandbox of this computer's own login: the run's directory says which login it got
    (the central one's file, digests - never a token), before its HOME has it: the launcher's live sync then writes
    its refreshes there, never over the host's own login (test_login_keepalive: the sync's side)."""
    from test_login_overview import claude_login, CENTRAL_ACCESS
    clean(host)
    claude_login(host.home)
    run, other = start(host), start(host)
    name = run.record["name"]
    central_claude(host, access=CENTRAL_ACCESS, email="team@example.com", account="acct-2")
    done = host.run("login", "give", name, "claude", "--yes")
    assert done.returncode == 0, done.stderr
    marker = run.run_dir / "login-given.json"
    assert marker.exists(), (done.stdout, done.stderr, sorted(p.name for p in run.run_dir.iterdir()))
    data = json.loads(marker.read_text())
    entry = data["given"]["claude"]
    assert entry["path"] == str(host.home / ".local/share/sandbox-ai/auth/claude/.claude/.credentials.json")
    assert set(entry) == {"at", "path", "store", "sandbox"} and CENTRAL_ACCESS not in marker.read_text()
    assert marker.stat().st_mode & 0o777 == 0o600
    # another session's login: no path (its refreshes stay in this one)
    again = host.run("login", "give", other.record["name"], "claude", "--from-session", name, "--yes")
    assert again.returncode == 0, again.stderr
    assert json.loads((other.run_dir / "login-given.json").read_text())["given"]["claude"]["path"] is None
    assert run.end()[0] == 0 and other.end()[0] == 0
