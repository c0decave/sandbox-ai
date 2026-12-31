"""Every login of every agent in one table: `sandbox-ai login --status [AGENT]` and plain `sandbox-ai login` (user
2026-12-30: "ich glaube login claude zeigt nicht alles an auch nicht alle claude logins, vielleicht auch nur lokale
uU auf remote erweitern mit flag").

Through the real entry point (./sandbox-ai as a user's host runs it: test_credentials_verify_b's stand-ins, Podman and
SSH faked): the central login, this computer's, the setup token, a secret and a variable that hold one, each
session's HOME; which one a new start gets (in use) and which are shadowed; AGENT filters; --host HOST and
--all-hosts (a HOST column, a host that does not answer one red row with why); --json; never a token."""
import importlib.util
import json
from pathlib import Path
import re
import shutil
import sys
import time

import pytest

from test_credentials_verify_b import far, host, keep_secret, start, user_host  # noqa: F401
from test_claude_setup_token import keep_token

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux") or not shutil.which("git")
                                or not shutil.which("openssl"), reason="needs Linux, git and openssl")
ACCESS, REFRESH = "access-SECRET-0123456789abcdef", "refresh-SECRET-0123456789abcdef"
CENTRAL_ACCESS = "central-access-SECRET-0123456789"
SETUP = "fake-setup-token-SECRET-0123456789abcdef"
API_KEY = "sk-ant-api03-SECRET-" + "k" * 30
ENV_TOKEN = "env-oauth-SECRET-0123456789abcdef"
SECRETS = (ACCESS, REFRESH, CENTRAL_ACCESS, SETUP, API_KEY, ENV_TOKEN)
ENV_NAMES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "OPENAI_API_KEY",
             "CODEX_API_KEY")
ESC = re.compile(r"\x1b\[[0-9;]*m")


def claude_login(home, access=ACCESS, email="dev@example.com", days=27, account="acct-1"):
    """Claude Code's own login in HOME (~/.claude/.credentials.json and the account in ~/.claude.json)."""
    (home / ".claude").mkdir(parents=True, exist_ok=True)
    now = time.time()
    (home / ".claude/.credentials.json").write_text(json.dumps({"claudeAiOauth": {
        "accessToken": access, "refreshToken": REFRESH + access[:4], "expiresAt": int((now + 5 * 3600) * 1000),
        "refreshTokenExpiresAt": int((now + days * 86400) * 1000), "subscriptionType": "max"}}))
    (home / ".claude.json").write_text(json.dumps({"oauthAccount": {
        "emailAddress": email, "accountUuid": account, "organizationUuid": "org-1"}, "hasCompletedOnboarding": True}))


def central_claude(on, **kwargs):
    """A central Claude login in ON's login store (as `sandbox-ai login claude` keeps one)."""
    store = on.home / ".local/share/sandbox-ai/auth/claude"
    claude_login(store, **kwargs)


def said(done):
    text = done.stdout + done.stderr
    for value in SECRETS:
        assert value not in text, "a token was printed"
    return text


def clean(host_):
    """HOST_ without this machine's login variables, on a wide terminal (names are never cut)."""
    for name in ENV_NAMES:
        host_.env.pop(name, None)
    host_.env["COLUMNS"] = "220"
    return host_


def rows(text, agent=None):
    """The table's rows (after its header) that start with AGENT, as lists of their columns (split at 2+ blanks)."""
    lines = ESC.sub("", text).splitlines()
    head = next(index for index, line in enumerate(lines) if line.strip().startswith(("AGENT", "HOST")))
    found = [re.split(r"\s{2,}", line.strip()) for line in lines[head + 1:] if line.startswith("  ")
             and not line.startswith("   ")]
    return [cells for cells in found if agent is None or agent in cells[:2]]


def test_plain_login_shows_every_login_and_how_to_log_in(host):
    """Plain `sandbox-ai login` (it said "name an agent, or use --status"): the overview, exit 0, its last line how
    to log in."""
    clean(host)
    claude_login(host.home)
    done = host.run("login")
    assert done.returncode == 0, done.stderr
    lines = said(done).strip().splitlines()
    assert lines[0].split() == ["AGENT", "WHERE", "ACCOUNT", "KIND", "VALID", "FINGERPRINT", "USE"]
    assert lines[-1].strip() == "log in: sandbox-ai login AGENT"
    claude = rows(done.stdout, "claude")
    assert claude[0][:4] == ["claude", "this computer", "dev@example.com", "subscription"], claude
    assert claude[0][-1] == "in use: new starts" and re.fullmatch(r"\d\.\d h, renew 2[67] d", claude[0][4])
    for agent in ("codex", "opencode", "hermes", "qwen", "pi"):
        assert rows(done.stdout, agent)[0][4] == "no login"
    assert host.run("login", "--status").stdout.strip().splitlines()[-1].strip() != "log in: sandbox-ai login AGENT"
    # (launcher options without an agent are still a mistake)
    wrong = host.run("login", "--backend", "bwrap")
    assert wrong.returncode == 2 and not wrong.stdout


def test_every_place_of_a_claude_login_with_the_winner_and_the_shadowed_ones(host):
    clean(host)
    claude_login(host.home, email="mine@example.com")
    central_claude(host, access=CENTRAL_ACCESS, email="team@example.com", account="acct-2")
    keep_token(host, SETUP)
    keep_secret(host, "ANTHROPIC_KEY", API_KEY)
    keep_secret(host, "GITHUB_PAT", "not-an-agent-login-0123456789")
    done = host.run("login", "--status", "claude", env={"CLAUDE_CODE_OAUTH_TOKEN": ENV_TOKEN})
    assert done.returncode == 0, done.stderr
    claude = rows(said(done), "claude")
    where = {cells[1]: cells for cells in claude}
    assert set(where) == {"central", "this computer", "setup token", "secret ANTHROPIC_KEY",
                          "env CLAUDE_CODE_OAUTH_TOKEN"}, claude
    assert where["central"][2] == "team@example.com" and where["central"][-1] == "in use: new starts"
    assert where["this computer"][2] == "mine@example.com"
    assert where["this computer"][-1] == "shadowed: the central login wins"
    assert where["setup token"][3] == "setup token" and where["setup token"][4].startswith("about ")
    assert where["setup token"][-1].startswith("on request: --auth-setup-token")
    assert where["secret ANTHROPIC_KEY"][3] == "API key"
    assert "--api-key api.anthropic.com=ANTHROPIC_API_KEY=ANTHROPIC_KEY" in " ".join(claude[3][6:])
    assert all(cells[0] == "claude" for cells in rows(done.stdout)), "AGENT filters"
    assert "GITHUB_PAT" not in done.stdout
    data = json.loads(host.run("login", "--status", "claude", "--json",
                               env={"CLAUDE_CODE_OAUTH_TOKEN": ENV_TOKEN}).stdout)
    assert set(data["agents"]) == {"claude"} and data["claude_setup_token"]["fingerprint"]
    assert [r["where"] for r in data["logins"]] == ["central", "host", "setup-token", "secret", "env"]
    assert {r["use"] for r in data["logins"]} == {"in use", "shadowed", "on request"}
    assert not any(value in json.dumps(data) for value in SECRETS)
    # (the app's check before a start reads the same "agents" as before)
    assert json.loads(host.run("login", "--status", "--json").stdout)["agents"]["claude"]["where"] == "store"


def test_colour_only_on_request_or_a_terminal(host):
    clean(host)
    claude_login(host.home)
    plain = host.run("login", "--status")
    assert "\x1b[" not in plain.stdout, "piped: no colour"
    coloured = host.run("login", "--status", env={"FORCE_COLOR": "1"})
    assert "\x1b[32min use\x1b[0m" in coloured.stdout and "\x1b[31mno login\x1b[0m" in coloured.stdout
    assert "\x1b[1mAGENT" in coloured.stdout
    assert "\x1b[" not in host.run("login", "--status", env={"FORCE_COLOR": "1", "NO_COLOR": "1"}).stdout


def test_a_sessions_login_is_a_row_and_a_token_shadows_its_file(host):
    """Sessions are in the table without --sessions: their HOME's login, the same as the central one or not; a
    Claude session with the setup token has its login file shadowed by it."""
    clean(host)
    claude_login(host.home)
    first = start(host)
    assert first.end()[0] == 0
    keep_token(host, SETUP)
    second = start(host, "--auth-setup-token")
    done = host.run("login", "--status", "claude")
    assert done.returncode == 0, done.stderr
    sessions = {cells[1]: cells for cells in rows(said(done), "claude") if cells[1].startswith("session ")}
    one, two = (f"session {run.record['name']}" for run in (first, second))
    assert set(sessions) == {one, two}, sessions
    assert sessions[one][2] == "dev@example.com" and sessions[one][-1].startswith("in use")
    assert sessions[two][-1].startswith("shadowed: setup token")
    narrow = host.run("login", "--status", env={"COLUMNS": "120"})
    assert max(len(line) for line in narrow.stdout.splitlines()) <= 120, narrow.stdout
    data = json.loads(host.run("login", "--status", "--json").stdout)
    row = next(r for r in data["logins"] if r["name"] == second.record["name"])
    assert row["where"] == "session" and row["use"] == "shadowed" and row["state"] == "running"
    # --sessions is the list it was (the app and the web read it)
    listed = json.loads(host.run("login", "--status", "--sessions", "--json").stdout)
    assert {r["name"] for r in listed["sessions"]} == {first.record["name"], second.record["name"]}
    assert second.end()[0] == 0


def test_another_host_and_every_host_with_one_that_does_not_answer(host, far):
    clean(host), clean(far)
    claude_login(far.home, email="far@example.com")
    there = host.run("login", "--status", "--host", "lab")
    assert there.returncode == 0, there.stderr
    assert rows(said(there), "claude")[0][2] == "far@example.com" and "HOST" not in there.stdout.splitlines()[0]
    data = json.loads(host.run("login", "--status", "claude", "--host", "lab", "--json").stdout)
    assert data["host"] == "lab" and data["logins"][0]["account"] == "far@example.com"
    assert data["agents"]["claude"]["logged_in"] is True
    # A host that does not answer: one red row with why; the others listed.
    ssh = host.bin / "ssh"
    ssh.write_text(ssh.read_text().replace("args = sys.argv[1:]\n", "args = sys.argv[1:]\nif any('gone.example' in a "
                                           "for a in args):\n    print('ssh: connect to host gone.example.org port 22: "
                                           "Connection refused', file=sys.stderr); sys.exit(255)\n", 1))
    assert host.run("hosts", "add", "gone", "u@gone.example.org").returncode == 0
    claude_login(host.home, email="here@example.com")
    every = host.run("login", "--status", "claude", "--all-hosts", env={"FORCE_COLOR": "1"})
    assert every.returncode == 0, every.stderr
    text = said(every)
    assert ESC.sub("", text).splitlines()[0].split()[:2] == ["HOST", "AGENT"]
    by_host = {cells[0]: cells for cells in rows(text)}
    assert by_host["local"][3] == "here@example.com" and by_host["lab"][3] == "far@example.com"
    assert by_host["gone"][-1].startswith("unreachable: ") and "Connection refused" in by_host["gone"][-1]
    assert "\x1b[31munreachable: " in text
    listed = json.loads(host.run("login", "--status", "--all-hosts", "--json").stdout)
    assert [entry["host"] for entry in listed["hosts"]] == ["local", "gone", "lab"]
    assert next(entry for entry in listed["hosts"] if entry["host"] == "gone")["code"] == "unreachable"
    assert {r["host"] for r in listed["logins"] if r["account"]} == {"local", "lab"}
    refused = host.run("login", "--status", "--all-hosts", "--host", "lab")
    assert refused.returncode == 2 and "no --host with it" in refused.stderr


# --- an older sandbox-ai on a host: its rows from what it says, its update offered ------------------------------------

def overview_module():
    spec = importlib.util.spec_from_file_location("login_overview_test", ROOT / "sandbox/login_overview.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def test_an_older_host_is_read_from_what_it_says_and_its_update_offered(monkeypatch):
    lo = overview_module()
    older = {"agents": {"claude": {"where": "store", "problem": None, "logged_in": True, "source": "/home/alice/x"},
                        "codex": {"where": "host", "problem": "missing", "logged_in": False, "source": "/h/y"}},
             "claude_setup_token": {"fingerprint": "0123abcd", "stored": None, "ends_about": None}}
    newer = {"agents": {}, "logins": [{"agent": "claude", "where": "central", "account": "a\x1b[31m@b",
                                       "use": "in use"}]}
    answers = iter([older, newer])

    def run(name, args, timeout=0):
        assert args == ["login", "--status", "--json"]
        return 0, json.dumps(next(answers)), ""
    first = lo.host_answer("nas", run)
    assert first["older"] and [r["where"] for r in first["logins"]] == ["central", "host", "setup-token"]
    assert first["logins"][1]["problem"] == "missing" and first["logins"][2]["fingerprint"] == "0123abcd"
    offered = []
    monkeypatch.setattr(lo, "hosts", lambda: type("H", (), {"run": staticmethod(run)}))
    updated = lo.asked_again(first, fix=lambda name, message, again: offered.append((name, message)) or True)
    assert offered and offered[0][0] == "nas" and "does not list every login" in offered[0][1]
    assert not updated["older"] and updated["logins"][0]["account"] == "a\\x1b[31m@b", "escaped: from that host"
    lines = []
    lo.lines([first], out=lines.append, colour=False)
    assert "outdated: its sandbox-ai lists only" in " ".join(" ".join(lines).split())


# --- what in a session's HOME wins over its login file (user 2026-12-30: session l4mp3) -------------------------------

OAT = "sk-ant-oat01-REALTOKEN-" + "t" * 40
API = "sk-ant-api03-REALKEY-" + "a" * 40


def test_a_token_in_the_sessions_settings_shadows_its_login_and_give_takes_it_out(host):
    """l4mp3: no token option in its saved options, `login give l4mp3 claude` said "has this login already. Nothing to
    do", but Claude's /status said "Auth token: CLAUDE_CODE_OAUTH_TOKEN" - its HOME's ~/.claude/settings.json "env"
    held one (never written by sandbox-ai). Now the overview names it (and that the agent can read it), and `login
    give` takes it out instead of "Nothing to do" - the rest of the file stays."""
    clean(host)
    central_claude(host)
    run = start(host)
    name, home = run.record["name"], run.mounts["/root"]
    settings = home / ".claude/settings.json"
    settings.write_text(json.dumps({"theme": "dark", "env": {"CLAUDE_CODE_OAUTH_TOKEN": OAT, "OTHER": "1"}}))
    listed = host.run("login", "--status", "claude")
    assert listed.returncode == 0 and OAT not in listed.stdout + listed.stderr
    row = next(cells for cells in rows(listed.stdout, "claude") if cells[1] == f"session {name}")
    assert row[-1] == ("shadowed: CLAUDE_CODE_OAUTH_TOKEN from ~/.claude/settings.json wins; a real token, readable "
                       "by the agent"), row
    coloured = host.run("login", "--status", "claude", env={"FORCE_COLOR": "1"})
    assert "\x1b[33ma real token, readable by the agent\x1b[0m" in coloured.stdout
    data = json.loads(host.run("login", "--status", "--json").stdout)
    entry = next(r for r in data["logins"] if r["name"] == name)
    assert entry["use"] == "shadowed" and entry["exposed"] is True and OAT not in json.dumps(data)
    assert entry["shadows"] == [{"variable": "CLAUDE_CODE_OAUTH_TOKEN", "file": "~/.claude/settings.json", "line": None,
                                 "real": True}]
    sessions = json.loads(host.run("login", "--status", "--sessions", "--json").stdout)
    assert next(r for r in sessions["sessions"] if r["name"] == name)["shadows"][0]["variable"] == \
        "CLAUDE_CODE_OAUTH_TOKEN"
    # login give: for the app (--json --yes) it says what wins and changes nothing; on its own it takes it out
    told = host.run("login", "give", name, "claude", "--yes", "--json")
    assert told.returncode == 0, told.stderr
    told = json.loads(told.stdout)
    assert told["given"] is False and told["shadows"][0]["file"] == "~/.claude/settings.json"
    assert "wins over it" in " ".join(told["notes"]) and "has this login already" not in " ".join(told["notes"])
    assert "CLAUDE_CODE_OAUTH_TOKEN" in settings.read_text()
    given = host.run("login", "give", name, "claude", "--yes")
    assert given.returncode == 0, given.stderr
    assert "Nothing to do" not in given.stdout and "Took it out of ~/.claude/settings.json" in given.stdout
    assert "CLAUDE_CODE_OAUTH_TOKEN from ~/.claude/settings.json wins over" in given.stdout
    assert OAT not in given.stdout + given.stderr
    assert json.loads(settings.read_text()) == {"theme": "dark", "env": {"OTHER": "1"}}
    assert "kits restart-agent" in given.stdout, "its running agent still has it: the restart is named"
    after = next(cells for cells in rows(host.run("login", "--status", "claude").stdout, "claude")
                 if cells[1] == f"session {name}")
    assert after[-1].startswith("in use"), after
    nothing = host.run("login", "give", name, "claude", "--unshadow", "--yes")
    assert nothing.returncode == 0 and "Nothing in" in nothing.stdout
    assert run.end()[0] == 0


def test_an_rc_files_export_shadows_too_and_unshadow_takes_only_that_line(host):
    clean(host)
    central_claude(host)
    run = start(host)
    name, home = run.record["name"], run.mounts["/root"]
    (home / ".bashrc").write_text(f"alias ll='ls -l'\nexport ANTHROPIC_API_KEY={API}\nexport PATH=$PATH:~/bin\n")
    data = json.loads(host.run("login", "--status", "claude", "--json").stdout)
    entry = next(r for r in data["logins"] if r["name"] == name)
    assert entry["shadows"][0] == {"variable": "ANTHROPIC_API_KEY", "file": "~/.bashrc", "line": 2, "real": True}
    assert API not in json.dumps(data)
    done = host.run("login", "give", name, "--unshadow", "--yes", "--json")
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["changed"] == ["~/.bashrc"] and API not in done.stdout
    assert (home / ".bashrc").read_text() == "alias ll='ls -l'\nexport PATH=$PATH:~/bin\n"
    # (a placeholder or a $REFERENCE still wins, but is no token the agent can read)
    (home / ".bashrc").write_text("export CLAUDE_CODE_OAUTH_TOKEN=$MY_TOKEN\n")
    entry = next(r for r in json.loads(host.run("login", "--status", "--json").stdout)["logins"] if r["name"] == name)
    assert entry["use"] == "shadowed" and entry["exposed"] is False
    assert run.end()[0] == 0


def test_l4mp3_a_token_given_as_a_variable_while_it_runs_wins_and_login_give_takes_it_back(host, tmp_path,
                                                                                            monkeypatch):
    """Auth review R1 (user 2026-12-30, session l4mp3): `secrets give RUN SECRET --env --as CLAUDE_CODE_OAUTH_TOKEN`
    puts the token into every new shell of the run (secret-env.sh, read by /opt/toolchains/env.sh) - an agent started
    again there (kits restart-agent) takes it before its login file. The overview and `login give` said nothing of it:
    "has this login already. Nothing to do". Now it is named as what wins, and `login give` takes it back (secrets
    revoke) instead of "Nothing to do"; never a value."""
    clean(host)
    central_claude(host)
    run = start(host)
    run.supervise(tmp_path / "proxy-run", monkeypatch)
    name = run.record["name"]
    keep_secret(host, "CLAUDE_TOK", OAT)
    given = host.run("secrets", "give", name, "CLAUDE_TOK", "--env", "--as", "CLAUDE_CODE_OAUTH_TOKEN")
    assert given.returncode == 0, given.stderr
    shell = run.session / "secret-env.sh"
    assert "CLAUDE_CODE_OAUTH_TOKEN=" in shell.read_text()
    # (its own API host is where the token is at home: no secret guard finding in each request Claude Code makes)
    guarded = json.loads((tmp_path / "proxy-run" / "secrets-added.json").read_text())["values"]
    assert [(v["id"], v["hosts"]) for v in guarded] == [("env:CLAUDE_CODE_OAUTH_TOKEN", ["api.anthropic.com"])]
    listed = host.run("login", "--status", "claude")
    assert listed.returncode == 0, listed.stderr
    row = next(cells for cells in rows(said(listed), "claude") if cells[1] == f"session {name}")
    assert row[-1].startswith("shadowed: CLAUDE_CODE_OAUTH_TOKEN of secrets give --env wins"), row
    assert OAT not in listed.stdout + listed.stderr
    data = json.loads(host.run("login", "--status", "--json").stdout)
    entry = next(r for r in data["logins"] if r["name"] == name)
    assert entry["use"] == "shadowed" and entry["shadows"][0]["variable"] == "CLAUDE_CODE_OAUTH_TOKEN"
    assert OAT not in json.dumps(data)
    sessions = json.loads(host.run("login", "--status", "--sessions", "--json").stdout)
    assert next(r for r in sessions["sessions"] if r["name"] == name)["shadows"][0]["variable"] == \
        "CLAUDE_CODE_OAUTH_TOKEN"
    # (for the app: what wins is said, nothing changed)
    told = json.loads(host.run("login", "give", name, "claude", "--yes", "--json").stdout)
    assert told["given"] is False and "has this login already" not in " ".join(told["notes"])
    assert "CLAUDE_CODE_OAUTH_TOKEN" in shell.read_text()
    done = host.run("login", "give", name, "claude", "--yes")
    assert done.returncode == 0, done.stderr
    assert "Nothing to do" not in done.stdout, done.stdout
    assert OAT not in done.stdout + done.stderr
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in shell.read_text(), "taken back from its new shells"
    assert "kits restart-agent" in done.stdout
    after = next(cells for cells in rows(host.run("login", "--status", "claude").stdout, "claude")
                 if cells[1] == f"session {name}")
    assert after[-1].startswith("in use"), after
    assert run.end()[0] == 0


def test_a_token_kept_in_the_project_file_wins_and_login_give_says_so(host, tmp_path, monkeypatch):
    """Auth review R1: `secrets give RUN SECRET --env --as CLAUDE_CODE_OAUTH_TOKEN --keep` keeps --secret-env in the
    project file - every later start of the project gets the token, though no saved option of its session names it.
    The overview read the saved options only (its HOME's login "in use") and `login give` said "has this login
    already"; now the token wins in both, `login give` takes it from the running Claude Code (its managed settings)
    and names the project file that gives it again."""
    clean(host)
    central_claude(host)
    keep_secret(host, "CLAUDE_TOK", OAT)
    first = start(host)
    first.supervise(tmp_path / "proxy-run", monkeypatch)
    kept = host.run("secrets", "give", first.record["name"], "CLAUDE_TOK", "--env", "--as", "CLAUDE_CODE_OAUTH_TOKEN",
                    "--keep")
    assert kept.returncode == 0, kept.stderr
    assert "--secret-env" in (host.workspace / ".sandbox-ai.json").read_text()
    assert first.end()[0] == 0
    run = start(host)
    name = run.record["name"]
    assert any("CLAUDE_CODE_OAUTH_TOKEN" in str(token) for token in run.record["start_options"])
    data = json.loads(host.run("login", "--status", "--json").stdout)
    entry = next(r for r in data["logins"] if r["name"] == name)
    assert entry["use"] == "shadowed" and "CLAUDE_TOK" in entry["by"], entry
    assert OAT not in json.dumps(data)
    told = host.run("login", "give", name, "claude", "--yes", "--json")
    assert told.returncode == 0, told.stderr
    told = json.loads(told.stdout)
    assert "has this login already" not in " ".join(told["notes"]), told
    assert told["project_tokens"]["options"] and ".sandbox-ai.json" in told["project_tokens"]["file"]
    managed = json.loads(next(run.session.rglob("managed-settings.json")).read_text())
    assert managed["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "", "taken from the running Claude Code"
    assert OAT not in json.dumps(told)
    assert run.end()[0] == 0


def test_an_llm_start_uses_its_model_server_and_login_give_refuses_with_the_way_out(host):
    """Auth review R1: a claude start with --llm talks to that model server with ANTHROPIC_AUTH_TOKEN (its placeholder)
    - its login file is never used. The overview said its HOME's login was "in use" and `login give` gave a login it
    would not use (or said "has this login already"); a give that took the variable away would send the login to that
    server. Now the model server wins in the overview, and `login give` refuses with the way to a start without
    --llm."""
    clean(host)
    central_claude(host)
    keep_secret(host, "LLM_KEY", API_KEY)
    added = host.run("llm", "add", "gw", "--kind", "openai-compatible", "--url", "https://llm.creds.test/v1",
                     "--api-key-secret", "LLM_KEY", "--model", "m1", "--anthropic")
    assert added.returncode == 0, added.stderr
    run = start(host, "--llm", "gw")
    name = run.record["name"]
    claude_login(run.mounts["/root"], access=CENTRAL_ACCESS)
    data = json.loads(host.run("login", "--status", "--json").stdout)
    entry = next(r for r in data["logins"] if r["name"] == name)
    assert entry["use"] == "shadowed" and "--llm" in entry["by"], entry
    sessions = host.run("login", "--status", "--sessions")
    assert "the model server of --llm" in sessions.stdout, sessions.stdout
    given = host.run("login", "give", name, "claude", "--yes")
    assert given.returncode != 0 and "Nothing to do" not in given.stdout
    assert f"sandbox-ai resume {name} --restart --drop-option llm" in given.stderr, given.stderr
    assert said(given) and run.end()[0] == 0


def test_a_token_in_the_projects_claude_settings_wins_too_and_give_takes_it_out(host):
    """Auth review R1: Claude Code takes the "env" of its project settings (/work/.claude/settings.json and
    settings.local.json, the start's workspace) as it takes its user settings' - before them. A token there won over
    the session's login file unseen; now it is named (/work/...) and `login give` takes it out, the rest stays."""
    clean(host)
    central_claude(host)
    local = host.workspace / ".claude/settings.local.json"
    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_text(json.dumps({"permissions": {"allow": ["Bash(ls)"]}, "env": {"ANTHROPIC_API_KEY": API}}))
    run = start(host)
    name = run.record["name"]
    data = json.loads(host.run("login", "--status", "--json").stdout)
    entry = next(r for r in data["logins"] if r["name"] == name)
    assert entry["use"] == "shadowed" and entry["shadows"][0]["file"] == "/work/.claude/settings.local.json", entry
    assert API not in json.dumps(data)
    done = host.run("login", "give", name, "claude", "--yes")
    assert done.returncode == 0, done.stderr
    assert "Nothing to do" not in done.stdout and "/work/.claude/settings.local.json" in done.stdout, done.stdout
    assert json.loads(local.read_text()) == {"permissions": {"allow": ["Bash(ls)"]}}
    assert API not in done.stdout + done.stderr
    assert run.end()[0] == 0


def test_the_llm_refusal_offers_the_start_without_llm(monkeypatch):
    """The way out of `login give` for an --llm start is offered and run (asked once on a terminal): resume without
    --llm, on the host it runs on."""
    spec = importlib.util.spec_from_file_location("auth_r1_session_login", ROOT / "sandbox/session_login.py")
    sl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sl)
    fixes = sl.inspect().module("fixes")
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr("builtins.input", lambda: "y")
    ran = []
    error = ValueError("web runs Claude Code against the model server of --llm (its ANTHROPIC_AUTH_TOKEN): a login "
                       "given to it is not used. Start it without --llm to use its login: sandbox-ai resume web "
                       "--restart --drop-option llm")
    assert sl.give_offered(error, "lab", "web", run_command=lambda words, _: ran.append(words) or (0,))
    assert ran == [["sandbox-ai", "hosts", "run", "lab", "--", "resume", "web", "--restart", "--drop-option", "llm"]]
