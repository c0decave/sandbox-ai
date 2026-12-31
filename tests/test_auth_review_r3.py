"""Auth review round R3 (2026-12-30): which login does an agent REALLY use - named logins (two accounts side by
side), the start paths that choose one (the project file's and the defaults' "login", team members) and what a give
or a logout leaves behind. Through the real entry point (./sandbox-ai as a user's host runs it: test_credentials_verify_b's
stand-ins, Podman faked); never a token in what is said.

- A start whose login the project file or the defaults name was listed as the unnamed login's ("login": "default",
  compared with the unnamed login's fingerprint, "not the central one"), and a --login start with no unnamed login
  kept as "this computer's login" (source "host").
- `login give RUN claude` (the unnamed login) to such a start: given, but its next start took the named login of the
  project file / the defaults again - it said "given" and was undone silently.
- A setup token kept under a name (`login claude --setup-token --name NAME`) was in no row of the overview.
- A team member whose start takes a named login (--login, the defaults) was checked against - and offered - the
  unnamed login."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys

import pytest

from test_credentials_verify_b import host, start, user_host  # noqa: F401
from test_login_overview import central_claude, claude_login, clean, rows, said
from test_named_logins import WORK_ACCESS, access_in, account_in, named_claude

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux") or not shutil.which("git")
                                or not shutil.which("openssl"), reason="needs Linux, git and openssl")
SETUP = "sk-ant-oat01-NAMEDSETUP-" + "w" * 40


def overview_row(host_, name):
    data = json.loads(host_.run("login", "--status", "claude", "--json").stdout)
    return next(r for r in data["logins"] if r["where"] == "session" and r["name"] == name)


def sessions_row(host_, name):
    data = json.loads(host_.run("login", "--status", "--sessions", "--json").stdout)
    return next(r for r in data["sessions"] if r["name"] == name)


def saved_options(host_, name):
    return json.loads((host_.home / ".local/state/sandbox-ai/sessions" / name / "session.json").read_text())["options"]


def test_a_start_whose_defaults_name_the_login_is_listed_with_that_login(host):
    clean(host)
    central_claude(host, email="home@example.com")
    named_claude(host, "lab", access=WORK_ACCESS, email="lab@example.com", account="acct-3")
    assert host.run("defaults", "set", "login", "lab").returncode == 0
    run = start(host)
    assert account_in(run.mounts["/root"]) == "lab@example.com"
    name = run.record["name"]
    row = overview_row(host, name)
    assert row["login"] == "lab", row
    assert row["shares_central"] is True and row["by"] == "the same login as the central one", row
    assert sessions_row(host, name)["login_name"] == "lab"
    listed = host.run("login", "--status", "claude")
    cells = next(c for c in rows(said(listed), "claude") if c[2] == f"session {name}")
    assert cells[1] == "lab", cells
    assert run.end()[0] == 0


def test_a_start_whose_project_file_names_the_login_is_listed_with_that_login(host):
    clean(host)
    central_claude(host, email="home@example.com")
    named_claude(host, "work", access=WORK_ACCESS, email="work@example.com", account="acct-2")
    (host.workspace / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "claude",
                                                                 "login": {"claude": "work"}}))
    assert host.run("wizard", "trust", str(host.workspace / ".sandbox-ai.json"), "--yes").returncode == 0
    run = start(host)
    assert account_in(run.mounts["/root"]) == "work@example.com"
    row = overview_row(host, run.record["name"])
    assert row["login"] == "work" and row["shares_central"] is True, row
    assert run.end()[0] == 0


def test_a_named_start_without_an_unnamed_login_is_not_called_this_computers(host):
    clean(host)
    named_claude(host, "work", access=WORK_ACCESS, email="work@example.com", account="acct-2")
    run = start(host, "--login", "work")
    entry = sessions_row(host, run.record["name"])
    assert entry["login_name"] == "work" and entry["source"] == "store", entry
    assert run.end()[0] == 0


def test_the_unnamed_login_given_to_a_start_the_defaults_give_a_named_one_stays_given(host):
    """`login give RUN claude` gives the unnamed login: kept for its later starts (--login default saved), never
    undone by the defaults' "login" at its next start."""
    clean(host)
    central_claude(host, email="home@example.com")
    named_claude(host, "lab", access=WORK_ACCESS, email="lab@example.com", account="acct-3")
    assert host.run("defaults", "set", "login", "lab").returncode == 0
    run = start(host)
    name = run.record["name"]
    given = host.run("login", "give", name, "claude", "--yes", "--json")
    assert given.returncode == 0, given.stderr
    told = json.loads(given.stdout)
    assert told["given"] is True
    saved = saved_options(host, name)
    assert saved[saved.index("--login") + 1] == "default", saved
    assert any("the unnamed login" in note and "lab" in note for note in told["notes"]), told["notes"]
    assert access_in(run.mounts["/root"]) != WORK_ACCESS
    assert run.end()[0] == 0
    assert overview_row(host, name)["login"] == "default"
    again = host.run("login", "give", name, "claude", "--yes", "--json")
    assert again.returncode == 0 and "has this login already" in " ".join(json.loads(again.stdout)["notes"])


def test_a_setup_token_kept_under_a_name_is_in_the_overview(host):
    clean(host)
    central_claude(host)
    import subprocess
    kept = subprocess.run(host.command("login", "claude", "--setup-token", "--name", "work"), input=SETUP + "\n",
                          env=host.env, cwd=host.workspace, capture_output=True, text=True, timeout=60)
    assert kept.returncode == 0, kept.stderr
    assert SETUP not in kept.stdout + kept.stderr
    store = host.home / ".local/share/sandbox-ai/auth"
    for folder in (store / "named", store / "named/claude-setup-token", store / "named/claude-setup-token/work"):
        assert folder.stat().st_mode & 0o077 == 0, f"{folder} is readable by others"
    data = json.loads(host.run("login", "--status", "claude", "--json").stdout)
    tokens = [r for r in data["logins"] if r["where"] == "setup-token"]
    assert [(r["login"], r["how"]) for r in tokens] == [("work", "--auth-setup-token --login work")], tokens
    assert SETUP not in json.dumps(data)
    listed = host.run("login", "--status", "claude")
    assert any(c[1] == "work" and c[2].startswith("setup token") for c in rows(said(listed), "claude")), listed.stdout


def test_forgetting_a_named_login_says_what_kept_sessions_keep(host):
    clean(host)
    named_claude(host, "work", access=WORK_ACCESS, email="work@example.com", account="acct-2")
    run = start(host, "--login", "work")
    assert run.end()[0] == 0
    gone = host.run("login", "claude", "--logout", "--name", "work")
    assert gone.returncode == 0, gone.stderr
    assert run.record["name"] in gone.stdout and "keeps the copy in its HOME" in gone.stdout, gone.stdout


def test_a_session_kept_under_a_name_twice_is_said_as_that_name(host):
    clean(host)
    claude_login(host.home, email="me@example.com")
    first = start(host)
    assert first.end()[0] == 0
    name = first.record["name"]
    assert host.run("login", "claude", "--from-session", name, "--name", "work", "--yes").returncode == 0
    again = host.run("login", "claude", "--from-session", name, "--name", "work", "--yes")
    assert again.returncode == 0, again.stderr
    assert "the claude login work already" in again.stdout and "central" not in again.stdout, again.stdout


# --- team members: the login each member's start takes ------------------------------------------------------------

def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_team_member_with_a_named_login_is_checked_and_offered_that_login(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    for key, value in (("HOME", home), ("XDG_DATA_HOME", tmp_path / "data"), ("XDG_STATE_HOME", tmp_path / "state"),
                       ("XDG_CONFIG_HOME", tmp_path / "cfg")):
        monkeypatch.setenv(key, str(value))
    team = load("team_for_auth_r3", "team.py")
    claude_login(tmp_path / "data/sandbox-ai/auth/claude")  # the unnamed login is there, "work" is not
    data = team.prepare("app", ["claude", "codex"], tmp_path, ["--login", "work"], lambda line: None, taken=[])
    missing = team.login_missing(data, ["claude"])
    assert [entry[:2] for entry in missing] == [("claude", "missing")], missing
    made, lines = [], []
    launcher = team.cached_module("agent_sandbox_for_team", "agent_sandbox.py")
    team.logins_first(data, ["claude"], lines.append, ask=lambda text: lines.append(text) or "",
                      log_in=lambda agent: made.append((agent, launcher.chosen_login(agent))) or 0, tty=lambda: True)
    assert made == [("claude", "work")], "the login made is the member's named one"
    assert "no claude login named work is kept" in lines[0], lines
    assert launcher.chosen_login("claude") is None, "the team's process chose no login for later"
    # the defaults' login per agent, too
    (tmp_path / "cfg/sandbox-ai").mkdir(parents=True)
    (tmp_path / "cfg/sandbox-ai/defaults.json").write_text(json.dumps({"version": 1, "login": {"claude": "lab"}}))
    data = team.prepare("app", ["claude", "codex"], tmp_path, [], lambda line: None, taken=[])
    assert [entry[:2] for entry in team.login_missing(data, ["claude"])] == [("claude", "missing")]


# --- agents --with: the login the defaults or the project file name for the companion's agent -----------------------

def test_a_companion_gets_the_login_the_defaults_name_for_its_agent(host):
    """"login": {"claude": "work"} names Claude's login of every start - a Claude --with of a Codex start too, not only
    a Claude lead (auth review R3: the companion got the unnamed login)."""
    from test_credentials_verify_b import codex_login
    clean(host)
    host.add_image("localhost/team-sandbox:latest")
    central_claude(host, email="home@example.com")
    named_claude(host, "work", access=WORK_ACCESS, email="work@example.com", account="acct-2")
    store = host.home / ".local/share/sandbox-ai/auth/codex/.codex"
    store.mkdir(parents=True)
    (store / "auth.json").write_text(codex_login())
    assert host.run("defaults", "set", "login", '{"claude": "work"}').returncode == 0
    run = start(host, "--with", "claude", agent="codex")
    assert access_in(run.mounts["/root"]) == WORK_ACCESS, "the companion's Claude login is the one named for claude"
    assert json.loads((run.mounts["/root"] / ".codex/auth.json").read_text()) == json.loads(
        (store / "auth.json").read_text()), "the lead's own stays the unnamed one"
    assert run.end()[0] == 0


def test_l4mp3_with_a_named_login_the_token_in_its_settings_is_seen_and_taken_out(host):
    """The user's case l4mp3 in a session whose start took a named login (the defaults' "login"): the token in its
    HOME's ~/.claude/settings.json "env" wins over that login file too - `login give RUN claude --name lab` never says
    "has this login already", and takes it out; the overview names the session's login (lab) and the token."""
    clean(host)
    central_claude(host, email="home@example.com")
    named_claude(host, "lab", access=WORK_ACCESS, email="lab@example.com", account="acct-3")
    assert host.run("defaults", "set", "login", "lab").returncode == 0
    run = start(host)
    name, home = run.record["name"], run.mounts["/root"]
    oat = "sk-ant-oat01-L4MP3NAMED-" + "z" * 40
    (home / ".claude/settings.json").write_text(json.dumps({"env": {"CLAUDE_CODE_OAUTH_TOKEN": oat}}))
    row = overview_row(host, name)
    assert row["login"] == "lab" and row["use"] == "shadowed" and row["exposed"] is True, row
    given = host.run("login", "give", name, "claude", "--name", "lab", "--yes")
    assert given.returncode == 0, given.stderr
    assert "Nothing to do" not in given.stdout and "has this login already" not in given.stdout, given.stdout
    assert "Took it out of ~/.claude/settings.json" in given.stdout
    assert oat not in given.stdout + given.stderr and oat not in (home / ".claude/settings.json").read_text()
    assert overview_row(host, name)["use"] == "in use"
    assert run.end()[0] == 0
