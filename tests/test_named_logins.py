"""Named logins (coordinator 2026-12-30): more than one login of an agent kept side by side - `sandbox-ai login AGENT
--name NAME` (also --setup-token, --from-session S --name NAME, --logout --name NAME), a start's `--login NAME` (-lg;
"login" in the project file and the defaults), `login give RUN AGENT --name NAME`, a LOGIN column in the overview. The
unnamed login stays "default" where it always was. A refresh goes back into the named login it came from, checked to
be its account: two sessions of two accounts that refresh at once each keep their own.

Through the real entry point (./sandbox-ai as a user's host runs it: test_credentials_verify_b's stand-ins, Podman and
SSH faked); never a token in what is said."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from test_credentials_verify_b import far, host, start, user_host  # noqa: F401
from test_login_overview import central_claude, claude_login, clean, rows, said

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux") or not shutil.which("git")
                                or not shutil.which("openssl"), reason="needs Linux, git and openssl")
WORK_ACCESS = "work-access-SECRET-0123456789abcdef"


def named_claude(on, name, **kwargs):
    """A named Claude login in ON's login store (where `sandbox-ai login claude --name NAME` keeps it)."""
    claude_login(on.home / ".local/share/sandbox-ai/auth/named/claude" / name, **kwargs)


def account_in(home):
    return json.loads((home / ".claude.json").read_text())["oauthAccount"]["emailAddress"]


def access_in(home):
    return json.loads((home / ".claude/.credentials.json").read_text())["claudeAiOauth"]["accessToken"]


def test_a_named_login_beside_the_default_is_listed_used_by_its_start_and_forgotten_alone(host):
    clean(host)
    central_claude(host, email="home@example.com")
    named_claude(host, "work", access=WORK_ACCESS, email="work@example.com", account="acct-2")
    listed = host.run("login", "--status", "claude")
    assert listed.returncode == 0, listed.stderr
    head = listed.stdout.splitlines()[0].split()
    assert head[:3] == ["AGENT", "LOGIN", "WHERE"], head
    central = {cells[1]: cells for cells in rows(said(listed), "claude") if cells[2] == "central"}
    assert central["default"][3] == "home@example.com" and central["default"][-1].startswith("in use: new starts")
    assert central["work"][3] == "work@example.com" and central["work"][-1].startswith("on request: --login work")
    data = json.loads(host.run("login", "--status", "claude", "--json").stdout)
    assert {(r["login"], r["account"]) for r in data["logins"] if r["where"] == "central"} == {
        ("default", "home@example.com"), ("work", "work@example.com")}
    assert data["named"] == {"claude": ["work"]}
    # a start with --login work gets that login, the one without it the default
    run = start(host, "--login", "work")
    assert access_in(run.mounts["/root"]) == WORK_ACCESS and account_in(run.mounts["/root"]) == "work@example.com"
    assert run.end()[0] == 0
    plain = start(host)
    assert account_in(plain.mounts["/root"]) == "home@example.com"
    assert plain.end()[0] == 0
    # the session that ran with it is listed with that login
    data = json.loads(host.run("login", "--status", "claude", "--json").stdout)
    session = next(r for r in data["logins"] if r["where"] == "session" and r["name"] == run.record["name"])
    assert session["login"] == "work"
    # --logout --name forgets that one only
    gone = host.run("login", "claude", "--logout", "--name", "work")
    assert gone.returncode == 0, gone.stderr
    assert "work" in gone.stdout
    assert not (host.home / ".local/share/sandbox-ai/auth/named/claude/work").exists()
    assert (host.home / ".local/share/sandbox-ai/auth/claude/.claude/.credentials.json").is_file()
    again = host.run("login", "claude", "--logout", "--name", "work")
    assert again.returncode == 1 and "no claude login named work" in (again.stdout + again.stderr).lower()


def test_a_start_with_a_named_login_that_is_not_kept_never_gets_another_one(host):
    """--login NAME without that login: the start is told and offered the login (never the default's or this
    computer's account instead)."""
    clean(host)
    central_claude(host, email="home@example.com")
    claude_login(host.home, email="me@example.com")
    run = start(host, "--login", "work")
    assert not (run.mounts["/root"] / ".claude/.credentials.json").exists()
    code, out, err = run.end()
    assert "no claude login named work" in err and "sandbox-ai login claude --name work" in err
    bad = host.run("claude", "--login", "../x", "--dry-run")
    assert bad.returncode != 0 and "--login" in bad.stderr


def test_the_project_file_and_the_defaults_name_the_login(host):
    clean(host)
    central_claude(host, email="home@example.com")
    named_claude(host, "work", access=WORK_ACCESS, email="work@example.com", account="acct-2")
    named_claude(host, "lab", email="lab@example.com", account="acct-3")
    (host.workspace / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "claude", "login": "work"}))
    trusted = host.run("wizard", "trust", str(host.workspace / ".sandbox-ai.json"), "--yes")
    assert trusted.returncode == 0, trusted.stderr
    run = start(host)
    assert account_in(run.mounts["/root"]) == "work@example.com"
    assert run.end()[0] == 0
    assert host.run("wizard", "forget", str(host.workspace / ".sandbox-ai.json")).returncode == 0
    (host.workspace / ".sandbox-ai.json").unlink()
    set_default = host.run("defaults", "set", "login", "lab")
    assert set_default.returncode == 0, set_default.stderr
    run = start(host)
    assert account_in(run.mounts["/root"]) == "lab@example.com"
    assert run.end()[0] == 0
    run = start(host, "--login", "default")
    assert account_in(run.mounts["/root"]) == "home@example.com", "--login default: the unnamed one"
    assert run.end()[0] == 0


def test_a_sessions_login_kept_under_a_name_and_given_by_its_name(host):
    clean(host)
    claude_login(host.home, email="me@example.com")
    first = start(host)
    assert first.end()[0] == 0
    kept = host.run("login", "claude", "--from-session", first.record["name"], "--name", "work", "--yes")
    assert kept.returncode == 0, kept.stderr
    assert "work" in kept.stdout
    store = host.home / ".local/share/sandbox-ai/auth/named/claude/work"
    assert account_in(store) == "me@example.com"
    assert not (host.home / ".local/share/sandbox-ai/auth/claude").exists(), "the default stays as it was"
    named_claude(host, "work", access=WORK_ACCESS, email="work@example.com", account="acct-2")
    other = start(host)
    given = host.run("login", "give", other.record["name"], "claude", "--name", "work", "--yes")
    assert given.returncode == 0, given.stderr
    assert access_in(other.mounts["/root"]) == WORK_ACCESS
    data = json.loads(host.run("login", "--status", "claude", "--json").stdout)
    entry = next(r for r in data["logins"] if r["where"] == "session" and r["name"] == other.record["name"])
    assert entry["login"] == "work", "its later starts keep it (--login work saved)"
    assert other.end()[0] == 0
    missing = host.run("login", "give", other.record["name"], "claude", "--name", "nope", "--yes")
    assert missing.returncode == 1 and "no claude login named nope" in (missing.stdout + missing.stderr).lower()


def test_a_named_login_made_and_listed_on_another_host(host, far):
    clean(host), clean(far)
    named_claude(far, "work", email="far-work@example.com", account="acct-9")
    there = host.run("login", "--status", "claude", "--host", "lab", "--json")
    assert there.returncode == 0, there.stderr
    data = json.loads(there.stdout)
    assert any(r["login"] == "work" and r["account"] == "far-work@example.com" for r in data["logins"])
    gone = host.run("login", "claude", "--logout", "--name", "work", "--host", "lab")
    assert gone.returncode == 0, gone.stdout + gone.stderr
    assert not (far.home / ".local/share/sandbox-ai/auth/named/claude/work").exists()
