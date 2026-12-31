"""Auth review round R5 (2026-12-30): which login does an agent REALLY use - the human's view end to end, through the
real entry point (./sandbox-ai as a user's host runs it: test_credentials_verify_b's stand-ins, Podman faked).

What R5 found still wrong after the overview, R1 and R2:
- Claude Code's own authentication order has more than the three variables: a cloud provider
  (CLAUDE_CODE_USE_BEDROCK / _VERTEX / _FOUNDRY) and an apiKeyHelper in its settings win over its login file too -
  `login give` said "has this login already. Nothing to do" again (l4mp3's class), the overview "in use";
- ANTHROPIC_AUTH_TOKEN comes before ANTHROPIC_API_KEY (claude_token.RIVALS): the overview named the wrong winner;
- `login give` on a session whose login file holds this very login, but a token wins: "It replaces the login it has
  now of the same account" with the same account block twice, then every "wins over" line twice;
- without a terminal: "add --yes to import it" for a give;
- `session options` said nothing while a token in its HOME wins over its login;
- the table ran past an 80-column terminal;
- a Mac whose Claude login is in the Keychain: "this computer  no login" with no word why (sandboxes cannot use it)."""
import importlib.util
import json
from pathlib import Path
import re
import shutil
import stat
import sys

import pytest

from test_credentials_verify_b import host, start, user_host  # noqa: F401
from test_login_overview import central_claude, clean, rows

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux") or not shutil.which("git")
                                or not shutil.which("openssl"), reason="needs Linux, git and openssl")
OAT = "sk-ant-oat01-R5TOKEN-" + "r" * 40
API = "sk-ant-api03-R5KEY-" + "s" * 40
AUTH = "gateway-R5-" + "u" * 30
ESC = re.compile(r"\x1b\[[0-9;]*m")


def said(done):
    text = done.stdout + done.stderr
    for value in (OAT, API, AUTH):
        assert value not in text, "a token was printed"
    return text


def session_row(host_, name):
    listed = host_.run("login", "--status", "claude")
    assert listed.returncode == 0, listed.stderr
    return next(cells for cells in rows(said(listed), "claude") if cells[1] == f"session {name}")


def test_an_api_key_helper_in_the_sessions_settings_wins_and_give_takes_it_out(host):
    clean(host)
    central_claude(host)
    run = start(host)
    name, home = run.record["name"], run.mounts["/root"]
    settings = home / ".claude/settings.json"
    settings.parent.mkdir(exist_ok=True)
    settings.write_text(json.dumps({"theme": "dark", "apiKeyHelper": "/root/bin/key.sh"}))
    assert session_row(host, name)[-1] == "shadowed: apiKeyHelper from ~/.claude/settings.json wins"
    told = json.loads(host.run("login", "give", name, "claude", "--yes", "--json").stdout)
    assert told["given"] is False and "has this login already" not in " ".join(told["notes"])
    assert told["shadows"][0] == {"variable": "apiKeyHelper", "file": "~/.claude/settings.json", "line": None,
                                  "real": False}
    done = host.run("login", "give", name, "claude", "--yes")
    assert done.returncode == 0, done.stderr
    text = said(done)
    assert "Nothing to do" not in text and "has this login already" not in text, text
    assert json.loads(settings.read_text()) == {"theme": "dark"}, "only the helper went"
    assert session_row(host, name)[-1].startswith("in use")
    assert run.end()[0] == 0


def test_a_cloud_provider_switched_on_wins_too_and_only_that_line_goes(host):
    clean(host)
    central_claude(host)
    run = start(host)
    name, home = run.record["name"], run.mounts["/root"]
    (home / ".bashrc").write_text("export CLAUDE_CODE_USE_VERTEX=0\nexport CLAUDE_CODE_USE_BEDROCK=1\nalias l=ls\n")
    assert session_row(host, name)[-1] == "shadowed: CLAUDE_CODE_USE_BEDROCK from ~/.bashrc (line 2) wins", \
        "a provider switched off (0) is none"
    done = host.run("login", "give", name, "--unshadow", "--yes", "--json")
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["changed"] == ["~/.bashrc"]
    assert (home / ".bashrc").read_text() == "export CLAUDE_CODE_USE_VERTEX=0\nalias l=ls\n"
    assert run.end()[0] == 0


def entry_of(host_, name):
    data = json.loads(said(host_.run("login", "--status", "--json")))
    return next(r for r in data["logins"] if r["name"] == name)


def test_a_helper_and_a_provider_count_where_claude_code_reads_them(host):
    """R4/R5 merge, seen on the wire (Claude Code 2.1.358, claude -p against a test server): an apiKeyHelper and a
    CLAUDE_CODE_USE_* of the project's /work/.claude/settings*.json are used (a CLAUDE_CODE_OAUTH_TOKEN there is not,
    R4); an apiKeyHelper of ~/.claude.json and anything of ~/.claude/settings.local.json are not; "TRUE"/"on" switch a
    provider on, "0"/"false" off; an rc file's `declare -x` counts as an export, and only its value goes where the
    line holds more. `--unshadow` takes only those out, each file's mode and other keys kept."""
    clean(host)
    central_claude(host)
    local = host.workspace / ".claude/settings.local.json"
    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_text(json.dumps({"permissions": {"allow": ["Bash(ls)"]}, "apiKeyHelper": "/work/key.sh",
                                 "env": {"CLAUDE_CODE_USE_BEDROCK": "TRUE"}}))
    local.chmod(0o644)
    project = host.workspace / ".claude/settings.json"
    project.write_text(json.dumps({"env": {"CLAUDE_CODE_USE_VERTEX": "0", "CLAUDE_CODE_OAUTH_TOKEN": OAT}}))
    run = start(host)
    name, home = run.record["name"], run.mounts["/root"]
    (home / ".claude").mkdir(exist_ok=True)
    (home / ".claude/settings.local.json").write_text(json.dumps({"apiKeyHelper": "/root/key.sh",
                                                                  "env": {"CLAUDE_CODE_USE_FOUNDRY": "1"}}))
    state = home / ".claude.json"
    state.write_text(json.dumps({**(json.loads(state.read_text()) if state.exists() else {}),
                                 "apiKeyHelper": "/root/key.sh"}))
    (home / ".bashrc").write_text("declare -x CLAUDE_CODE_USE_FOUNDRY=on && echo ready\n"
                                  "export CLAUDE_CODE_USE_BEDROCK=false\n")
    untouched = {path: path.read_bytes() for path in (project, state, home / ".claude/settings.local.json")}
    entry = entry_of(host, name)
    assert [(s["variable"], s["file"], s["line"]) for s in entry["shadows"]] == [
        ("CLAUDE_CODE_USE_BEDROCK", "/work/.claude/settings.local.json", None),
        ("CLAUDE_CODE_USE_FOUNDRY", "~/.bashrc", 1),
        ("apiKeyHelper", "/work/.claude/settings.local.json", None)], entry
    done = host.run("login", "give", name, "claude", "--unshadow", "--yes")
    assert done.returncode == 0, done.stderr
    assert json.loads(local.read_text()) == {"permissions": {"allow": ["Bash(ls)"]}}
    assert stat.S_IMODE(local.stat().st_mode) == 0o644
    assert (home / ".bashrc").read_text() == ("declare -x CLAUDE_CODE_USE_FOUNDRY= && echo ready\n"
                                              "export CLAUDE_CODE_USE_BEDROCK=false\n")
    assert {path: path.read_bytes() for path in untouched} == untouched, "what Claude Code does not read stays"
    assert entry_of(host, name)["shadows"] == []
    assert run.end()[0] == 0


def test_the_gateway_token_comes_first_and_give_says_each_thing_once(host):
    """Claude Code takes ANTHROPIC_AUTH_TOKEN before ANTHROPIC_API_KEY. And `login give` on a session whose login file
    already holds the central login: it says so (never "It replaces the login it has now"), and each thing that wins
    once."""
    clean(host)
    central_claude(host)
    run = start(host)
    name, home = run.record["name"], run.mounts["/root"]
    settings = home / ".claude/settings.json"
    settings.parent.mkdir(exist_ok=True)
    settings.write_text(json.dumps({"env": {"ANTHROPIC_API_KEY": API, "ANTHROPIC_AUTH_TOKEN": AUTH}}))
    assert session_row(host, name)[-1].startswith("shadowed: ANTHROPIC_AUTH_TOKEN from ~/.claude/settings.json wins")
    done = host.run("login", "give", name, "claude", "--yes")
    assert done.returncode == 0, done.stderr
    lines = said(done).splitlines()
    assert not any(line.startswith("It replaces the login") for line in lines), lines
    assert f"{name} has this login in its login file, but these win over it:" in lines, lines
    assert lines.count("  ANTHROPIC_AUTH_TOKEN from ~/.claude/settings.json: a real token, readable by the agent") == 1
    assert lines.count("  ANTHROPIC_API_KEY from ~/.claude/settings.json: a real token, readable by the agent") == 1
    assert sum("account:" in line for line in lines) == 1, "the login's account once"
    assert json.loads(settings.read_text()) == {}
    assert run.end()[0] == 0


def test_without_a_terminal_give_asks_for_yes_in_its_own_words(host):
    clean(host)
    central_claude(host)
    run = start(host)
    name, home = run.record["name"], run.mounts["/root"]
    (home / ".claude").mkdir(exist_ok=True)
    (home / ".claude/settings.json").write_text(json.dumps({"env": {"CLAUDE_CODE_OAUTH_TOKEN": OAT}}))
    for words in (["login", "give", name], ["login", "give", name, "--unshadow"]):
        done = host.run(*words)
        assert done.returncode == 1
        assert "there is no terminal to ask: add --yes" in done.stderr and "import" not in done.stderr, done.stderr
    assert run.end()[0] == 0


def test_session_options_names_what_wins_over_its_login(host):
    clean(host)
    central_claude(host)
    run = start(host)
    name, home = run.record["name"], run.mounts["/root"]
    quiet = host.run("session", "options", name)
    assert quiet.returncode == 0 and quiet.stderr == "", "quiet when nothing wins"
    (home / ".claude").mkdir(exist_ok=True)
    (home / ".claude/settings.json").write_text(json.dumps({"env": {"CLAUDE_CODE_OAUTH_TOKEN": OAT}}))
    done = host.run("session", "options", name)
    assert done.returncode == 0, done.stderr
    assert done.stdout == quiet.stdout, "its options as they were (the app reads --json)"
    assert "CLAUDE_CODE_OAUTH_TOKEN from ~/.claude/settings.json wins over its login" in said(done)
    assert f"sandbox-ai login give {name} --unshadow" in done.stderr
    machine = host.run("session", "options", name, "--json")
    assert json.loads(machine.stdout)["options"] == ["--no-tmux", "--no-checkpoint"] and machine.stderr == ""
    assert run.end()[0] == 0


def test_the_table_fits_an_80_column_terminal(host):
    clean(host)
    central_claude(host)
    run = start(host)
    home = run.mounts["/root"]
    (home / ".claude").mkdir(exist_ok=True)
    (home / ".claude/settings.json").write_text(json.dumps({"env": {"CLAUDE_CODE_OAUTH_TOKEN": OAT}}))
    for columns in (80, 100):
        done = host.run("login", "--status", env={"COLUMNS": str(columns)})
        assert done.returncode == 0, done.stderr
        lines = said(done).splitlines()
        assert max(len(ESC.sub("", line)) for line in lines) <= columns, "\n".join(lines)
        text = " ".join(" ".join(lines).split())
        assert re.search(r"\b[0-9a-f]{8}\b", text), "the fingerprints are there"
        for word in ("AGENT", "WHERE", "ACCOUNT", "KIND", "VALID", "FINGERPRINT", "USE",
                     "CLAUDE_CODE_OAUTH_TOKEN from ~/.claude/settings.json wins"):
            assert word in text, (word, lines)
    wide = host.run("login", "--status", env={"COLUMNS": "220"})
    assert all(len(cells) == 7 for cells in rows(wide.stdout)), "a wide terminal: one line per login, as before"
    assert run.end()[0] == 0


# --- a Mac: Claude Code keeps its own login in the Keychain ------------------------------------------------------------

def overview(monkeypatch, keychain):
    spec = importlib.util.spec_from_file_location("login_overview_r5", ROOT / "sandbox/login_overview.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    monkeypatch.setattr(loaded.launcher(), "claude_keychain_login", lambda runner=None: keychain)
    return loaded


def test_a_macs_keychain_login_is_named_with_the_way_that_works(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    lo = overview(monkeypatch, keychain=True)
    host_row = next(r for r in lo.file_rows("claude") if r["where"] == "host")
    assert host_row["problem"] == "keychain" and host_row["how"] == "sandbox-ai login claude", host_row
    lines = []
    lo.lines([{"host": "local", "logins": [host_row]}], out=lines.append, colour=False)
    text = " ".join(" ".join(lines).split())
    assert "this computer" in text and "in the Keychain" in text
    assert "sandboxes cannot use it: sandbox-ai login claude" in text, lines
    plain = next(r for r in overview(monkeypatch, keychain=False).file_rows("claude") if r["where"] == "host")
    assert plain["problem"] == "missing", "no Keychain login: no login, as before"
